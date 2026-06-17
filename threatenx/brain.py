"""AgentBrain — the reusable, SDK-agnostic reasoning core for every agent.

The same brain runs in both modes:
  * LIVE: wrapped by ``ThreatenxAdapter`` (live.py) and driven by Band's WebSocket.
  * MOCK: driven by ``MockMesh`` (mock_mesh.py) entirely in-process.

It never imports the Band SDK. It receives an incoming message + room history and
a ``send`` callback, decides what to publish, and grounds the LLM on the seeded
forensic facts so output stays faithful. If the LLM is unavailable it falls back
to the canned narrative, so the cascade always completes.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Awaitable, Callable

from . import scenario
from .config import SECURITY_OFFICER, AgentProfile
from .llm import LLMUnavailable, complete
from .models import (
    AgentMessage,
    Communications,
    ComplianceFlags,
    IncidentDossierRecommendation,
    ProposedAction,
    TimelineEntry,
)
from .prompts import system_prompt

logger = logging.getLogger("threatenx.brain")

COMMANDER_HANDLE = "incident-commander"


@dataclass
class Turn:
    """One message in the room transcript."""

    sender: str
    content: str


# send(content, mentions, *, message_type, payload, is_dossier)
SendFn = Callable[..., Awaitable[None]]


class AgentBrain:
    """Specialized reasoning for one agent, selected by its profile/handle."""

    def __init__(self, profile: AgentProfile):
        self.profile = profile
        self.handle = profile.handle
        self.name = profile.name

    # ── public entrypoint ────────────────────────────────────────────────
    async def process(self, incoming: Turn, history: list[Turn], send: SendFn) -> bool:
        """Process one inbound message. Returns True if the agent published.

        Agents with unmet dependencies (e.g. Risk waiting on Malware, Commander
        waiting on Compliance+PR) hold and return False until their prerequisites
        have reported — this keeps the emergent cascade in the PRD order even
        though several agents are mentioned in parallel.
        """
        if not self._dependencies_met(incoming, history):
            missing = self._missing_dependencies(incoming, history)
            logger.info("[%s] waiting for %s", self.name, ", ".join(sorted(missing)))
            return False
        if self.handle == COMMANDER_HANDLE:
            return await self._handle_commander(incoming, history, send)
        return await self._handle_worker(incoming, history, send)

    def _missing_dependencies(self, incoming: Turn, history: list[Turn]) -> set[str]:
        senders = {t.sender for t in history} | {incoming.sender}
        return set(self.profile.requires) - senders

    def _dependencies_met(self, incoming: Turn, history: list[Turn]) -> bool:
        return not self._missing_dependencies(incoming, history)

    # ── worker agents (Gemini) ───────────────────────────────────────────
    async def _handle_worker(self, incoming: Turn, history: list[Turn], send: SendFn) -> bool:
        finding = scenario.FINDINGS[self.handle]
        payload = finding["payload"]
        narrative = self._narrate(incoming, history, payload)

        envelope = AgentMessage(
            from_agent=self.name,
            to_agent=", ".join(self.profile.mentions) or "all",
            incident_id=scenario.INCIDENT_ID,
            message_type=finding["message_type"],
            content=payload,
        )
        await send(
            narrative,
            self.profile.mentions,
            message_type=finding["message_type"],
            payload=envelope.model_dump(mode="json"),
        )
        return True

    # ── Incident Commander (Groq) ────────────────────────────────────────
    async def _handle_commander(self, incoming: Turn, history: list[Turn], send: SendFn) -> bool:
        dossier = self.build_dossier()
        narrative = self._narrate(incoming, history, dossier.model_dump(mode="json"))
        await send(
            narrative,
            [SECURITY_OFFICER],
            message_type="recommendation",
            payload=dossier.model_dump(mode="json"),
            is_dossier=True,
        )
        return True

    @staticmethod
    def build_dossier() -> IncidentDossierRecommendation:
        """Assemble the final SRS §6.4 dossier from the seeded scenario."""
        return IncidentDossierRecommendation(
            incident_id=scenario.INCIDENT_ID,
            severity=scenario.DOSSIER_SEVERITY,
            timeline=[TimelineEntry(**t) for t in scenario.TIMELINE],
            compliance_flags=ComplianceFlags(**scenario.COMPLIANCE_FLAGS),
            communications=Communications(**scenario.COMMUNICATIONS),
            proposed_actions=[ProposedAction(**a) for a in scenario.PROPOSED_ACTIONS],
        )

    # ── LLM helpers ──────────────────────────────────────────────────────
    def _narrate(self, incoming: Turn, history: list[Turn], facts: dict) -> str:
        """Generate the public message body, falling back to the canned line."""
        user_prompt = self._build_user_prompt(incoming, history, facts)
        try:
            text = complete(self.profile, system_prompt(self.handle), user_prompt)
            logger.info("[%s] LLM (%s) generated narrative", self.name, self.profile.llm)
            return text
        except LLMUnavailable as exc:
            logger.warning("[%s] LLM fallback (%s)", self.name, exc)
            return scenario.FALLBACK_NARRATIVE[self.handle]

    @staticmethod
    def _build_user_prompt(incoming: Turn, history: list[Turn], facts: dict) -> str:
        transcript = "\n".join(f"[{t.sender}]: {t.content}" for t in history) or "(none yet)"
        facts_block = json.dumps(facts, indent=2)
        return (
            f"INCIDENT ROOM TRANSCRIPT SO FAR:\n{transcript}\n\n"
            f"MESSAGE THAT ACTIVATED YOU (from {incoming.sender}):\n{incoming.content}\n\n"
            f"YOUR GROUNDED FINDINGS (report these; do not contradict them):\n{facts_block}\n\n"
            "Write your incident-room message now."
        )

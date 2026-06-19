"""Live Band.ai integration — the Composition Architecture adapter.

``ThreatenxAdapter`` subclasses the SDK's ``SimpleAdapter`` and implements the
single required method, ``on_message``. It owns no agent logic itself: it adapts
Band's message/tool world to the SDK-agnostic :class:`AgentBrain`, then publishes
the brain's output via the platform ``send_message`` tool (plain text would be an
invisible "thought", per the Band docs). The SDK manages the WebSocket, room
lifecycle, history, and crash recovery.

``run_agent_live(handle)`` is the entrypoint used by every script in ``agents/``.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

from band import Agent
from band.config import load_agent_config
from band.core.simple_adapter import SimpleAdapter

from .brain import AgentBrain, Turn
from .config import get_profile

logger = logging.getLogger("threatenx.live")

DEFAULT_WS = "wss://app.band.ai/api/v1/socket/websocket"
DEFAULT_REST = "https://app.band.ai"


def _raw_to_turn(item: dict[str, Any]) -> Turn:
    """Best-effort conversion of one raw platform-history dict into a Turn."""
    sender = (
        item.get("sender_name")
        or item.get("sender")
        or item.get("from_agent")
        or item.get("sender_type")
        or "Unknown"
    )
    content = item.get("content") or item.get("text") or item.get("body") or ""
    return Turn(sender=str(sender), content=str(content))


class ThreatenxAdapter(SimpleAdapter[list[dict]]):
    """Bridges Band's ``on_message`` to a Threatenx :class:`AgentBrain`."""

    def __init__(self, brain: AgentBrain):
        # history_converter=None -> we receive the raw HistoryProvider.
        super().__init__(history_converter=None)
        self.brain = brain
        self.room_history: dict[str, list[Turn]] = {}

    async def on_message(
        self,
        msg,                       # PlatformMessage
        tools,                     # AgentToolsProtocol (room-bound)
        history,                   # HistoryProvider (raw, since converter is None)
        participants_msg: str | None,
        contacts_msg: str | None,
        *,
        is_session_bootstrap: bool,
        room_id: str,
    ) -> None:
        sender = getattr(msg, "sender_name", None) or getattr(msg, "sender_type", "Unknown")
        incoming = Turn(sender=str(sender), content=str(getattr(msg, "content", "")))
        
        if room_id not in self.room_history:
            self.room_history[room_id] = []
            
        # Since we disabled context_hydration to fix old-room loops, the SDK history is empty.
        # We use our in-memory cache so agents with multiple dependencies (like Incident Commander)
        # can still see the upstream messages!
        turns = list(self.room_history[room_id])
        self.room_history[room_id].append(incoming)

        logger.info("[%s] activated by %s in room %s", self.brain.name, sender, room_id)

        async def send(content, mentions, *, message_type, payload, is_dossier=False):
            # The public, room-visible message. If a target isn't a room
            # participant (e.g. the human "Security Officer" who watches via the
            # dashboard), send with NO mentions rather than self-mentioning —
            # Band forbids self-mentions (422 cannot_mention_self).
            try:
                await tools.send_message(content, mentions=list(mentions))
            except Exception as exc:  # noqa: BLE001
                logger.warning("[%s] mention %s unresolved (%s); posting without mention",
                               self.brain.name, mentions, exc)
                try:
                    await tools.send_message(content, mentions=[])
                except Exception as exc2:  # noqa: BLE001
                    logger.error("[%s] send_message failed entirely: %s", self.brain.name, exc2)
            # Structured payload as an event for the dashboard (best-effort).
            try:
                await tools.send_event(
                    json.dumps(payload),
                    "task",
                    metadata={"threatenx_payload": payload, "is_dossier": is_dossier},
                )
            except Exception as exc:  # noqa: BLE001 - visibility only
                logger.debug("[%s] send_event skipped: %s", self.brain.name, exc)

        published = await self.brain.process(incoming, turns, send)
        if not published:
            logger.info("[%s] held (waiting on dependencies)", self.brain.name)


async def run_agent_live(handle: str) -> None:
    """Connect one agent to the live Band mesh and listen forever."""
    from dotenv import load_dotenv

    load_dotenv()
    profile = get_profile(handle)
    agent_id, api_key = load_agent_config(handle)

    create_kwargs: dict[str, Any] = {"agent_id": agent_id, "api_key": api_key}
    if os.getenv("THENVOI_WS_URL"):
        create_kwargs["ws_url"] = os.environ["THENVOI_WS_URL"]
    if os.getenv("THENVOI_REST_URL"):
        create_kwargs["rest_url"] = os.environ["THENVOI_REST_URL"]

    from band.runtime.types import SessionConfig, AgentConfig

    adapter = ThreatenxAdapter(AgentBrain(profile))
    agent = Agent.create(
        adapter=adapter,
        config=AgentConfig(auto_subscribe_existing_rooms=False),
        session_config=SessionConfig(enable_context_hydration=False),
        **create_kwargs
    )

    logger.info("%s connecting to Band mesh...", profile)
    await agent.run()

"""MockMesh — an in-process stand-in for the Band.ai mesh.

This is the "fallback" half of the live+mock strategy: it routes @mentions
between the 7 agent brains entirely in one process, with no network or SDK. It
faithfully reproduces Band's model — messages flow only to @mentioned agents,
and the room transcript is the single source of truth — so the exact same
``AgentBrain`` code path runs as in live mode.

Used by ``scripts/simulate_incident.py`` to produce a deterministic, reliable
demo and a JSON artifact the dashboard renders.
"""

from __future__ import annotations

import logging
from collections import deque
from typing import Awaitable, Callable

from .brain import AgentBrain, Turn

logger = logging.getLogger("threatenx.mesh")

# on_event(record: dict) -> awaitable; lets callers stream/print messages live.
EventHook = Callable[[dict], Awaitable[None]]


class MockMesh:
    """Routes messages between agent brains by @mention, breadth-first."""

    def __init__(self, brains: list[AgentBrain], on_event: EventHook | None = None):
        self.brains: dict[str, AgentBrain] = {b.name: b for b in brains}
        self.on_event = on_event
        self.transcript: list[Turn] = []
        self.events: list[dict] = []          # full structured record per message
        self.dossier: dict | None = None       # the Commander's final artifact
        self._queue: deque[tuple[str, Turn]] = deque()
        self._published: set[str] = set()       # agents that have already spoken

    async def _emit(self, record: dict) -> None:
        self.events.append(record)
        if self.on_event is not None:
            await self.on_event(record)

    async def _deliver(self, target_name: str, incoming: Turn) -> None:
        brain = self.brains[target_name]
        if target_name in self._published:
            return  # each agent publishes at most once per incident

        async def send(content, mentions, *, message_type, payload, is_dossier=False):
            self._published.add(brain.name)
            turn = Turn(brain.name, content)
            self.transcript.append(turn)
            record = {
                "from_agent": brain.name,
                "handle": brain.handle,
                "content": content,
                "mentions": list(mentions),
                "message_type": message_type,
                "payload": payload,
                "is_dossier": is_dossier,
            }
            if is_dossier:
                self.dossier = payload
            await self._emit(record)
            # Route to mentioned agents (non-agent mentions like the human are terminal).
            for mention in mentions:
                if mention in self.brains:
                    self._queue.append((mention, turn))

        # History is the transcript up to (not including) this delivery.
        history = list(self.transcript)
        await brain.process(incoming, history, send)

    async def run(self, seed_target: str, seed: Turn) -> dict | None:
        """Seed the incident and drain the cascade. Returns the final dossier.

        ``seed_target`` is the display name of the agent that receives the EDR
        webhook (the Threat Detection Agent).
        """
        # Record the seed (the EDR/webhook trigger) as the opening transcript entry.
        self.transcript.append(seed)
        await self._emit(
            {
                "from_agent": seed.sender,
                "handle": "system",
                "content": seed.content,
                "mentions": [seed_target],
                "message_type": "alert",
                "payload": None,
                "is_dossier": False,
            }
        )
        self._queue.append((seed_target, seed))
        while self._queue:
            target, incoming = self._queue.popleft()
            await self._deliver(target, incoming)
        return self.dossier

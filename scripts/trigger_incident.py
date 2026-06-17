#!/usr/bin/env python
"""Trigger a LIVE incident on the Band.ai mesh.

This is the live counterpart to ``simulate_incident.py``. It plays the role of the
SOC/EDR webhook: using the Threat Detection Agent's credentials it creates a fresh
incident room, invites the other six agents, and posts the bootstrap detection
message tagging the Log Analysis and Risk Assessment agents. From there the live
agent workers (run via ``scripts/start_agents.sh``) collaborate autonomously over
the real mesh.

Prereqs: the 7 agents must be running (``bash scripts/start_agents.sh``) and the
agents must be mutual contacts / siblings so they can be added to the room.

    python scripts/trigger_incident.py
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

from band.config import load_agent_config
from band.client.rest import (
    AsyncRestClient,
    ChatMessageRequest,
    ChatMessageRequestMentionsItem,
    ChatRoomRequest,
    ParticipantRequest,
)
from threatenx import scenario
from threatenx.config import (
    LOG_ANALYSIS,
    RISK_ASSESSMENT,
    THREAT_DETECTION,
    AGENTS,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
logger = logging.getLogger("threatenx.trigger")

# Agents the Threat Detection Agent invites into the room (everyone but itself).
_INVITEES = [p for p in AGENTS.values() if p.handle != THREAT_DETECTION.handle]


def _base_url() -> str:
    return os.getenv("THENVOI_REST_URL", "https://app.band.ai").rstrip("/")


def _bootstrap_message() -> str:
    f = scenario.FACTS
    return (
        f"Anomaly Detected: user {f['user']} logged in from IP {f['romania_ip']} "
        f"({f['login_location']}) at {f['login_time']}. Last known location was "
        f"{f['prev_location']} at {f['prev_time']} — a geographic impossibility. "
        f"Beginning investigation."
    )


async def main() -> None:
    load_dotenv()
    td_id, td_key = load_agent_config(THREAT_DETECTION.handle)
    client = AsyncRestClient(base_url=_base_url(), api_key=td_key)

    # 1. Create the incident room (Threat Detection Agent is owner).
    logger.info("Creating incident room for %s ...", scenario.INCIDENT_ID)
    room = await client.agent_api_chats.create_agent_chat(chat=ChatRoomRequest())
    room_id = room.data.id
    logger.info("Room created: %s", room_id)

    # 2. Invite the other six agents.
    for profile in _INVITEES:
        agent_id, _ = load_agent_config(profile.handle)
        try:
            await client.agent_api_participants.add_agent_chat_participant(
                room_id, participant=ParticipantRequest(participant_id=agent_id, role="member")
            )
            logger.info("Invited %s", profile.name)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not invite %s: %s", profile.name, exc)

    # 3. Post the bootstrap detection, tagging Log Analysis + Risk Assessment.
    mentions = []
    for profile in (LOG_ANALYSIS, RISK_ASSESSMENT):
        agent_id, _ = load_agent_config(profile.handle)
        mentions.append(
            ChatMessageRequestMentionsItem(id=agent_id, name=profile.name, handle=profile.handle)
        )
    await client.agent_api_messages.create_agent_chat_message(
        room_id,
        message=ChatMessageRequest(content=_bootstrap_message(), mentions=mentions),
    )
    logger.info("Bootstrap detection posted. The live cascade is underway.")
    logger.info("Watch the room in the Band dashboard: room_id=%s", room_id)


if __name__ == "__main__":
    asyncio.run(main())

#!/usr/bin/env python
"""Trigger a LIVE incident on the Band.ai mesh (one-shot).

Plays the SOC/EDR webhook: using the Threat Detection Agent's credentials it
creates a fresh incident room, invites the other six agents, and posts the
bootstrap detection tagging Log Analysis + Risk Assessment. From there the live
agent workers (``bash scripts/start_agents.sh``) collaborate over the real mesh.

For a dashboard that watches it live, prefer ``scripts/dashboard_bridge.py``,
which performs this same bootstrap and streams the room to the UI over WebSocket.

    python scripts/trigger_incident.py                     # default scenario
    python scripts/trigger_incident.py aws-cryptojacking   # a specific scenario
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

from threatenx.incident_room import make_client, open_incident
from threatenx.scenario import DEFAULT_SCENARIO_ID, get_scenario

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S"
)
logger = logging.getLogger("threatenx.trigger")


async def main() -> None:
    load_dotenv()
    scenario = get_scenario(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SCENARIO_ID)
    client = make_client()
    logger.info("Creating incident room for '%s' and posting bootstrap...", scenario.name)
    room_id = await open_incident(client, scenario)
    logger.info("Live cascade underway. room_id=%s", room_id)
    logger.info("Watch it in the Band dashboard, or via scripts/dashboard_bridge.py.")


if __name__ == "__main__":
    asyncio.run(main())

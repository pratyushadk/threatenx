#!/usr/bin/env python
"""Verify Band.ai connectivity for all 7 agents.

Loads each agent's credentials from ``agent_config.yaml``, opens a real WebSocket
connection to Band (``agent.start()``), confirms the platform reports the agent's
name, then disconnects. Use this to confirm the keys + network are good before
launching the live workers or triggering an incident.

    python scripts/verify_setup.py
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

from band import Agent
from band.config import load_agent_config
from band.core.simple_adapter import SimpleAdapter
from threatenx.config import AGENTS

logging.basicConfig(level=logging.WARNING, format="%(message)s")


class _NoopAdapter(SimpleAdapter[list[dict]]):
    """Minimal adapter — we only validate the connection, not message handling."""

    def __init__(self):
        super().__init__(history_converter=None)

    async def on_message(self, msg, tools, history, participants_msg, contacts_msg,
                         *, is_session_bootstrap, room_id):  # pragma: no cover
        return None


def _create_kwargs(agent_id: str, api_key: str) -> dict:
    kwargs = {"agent_id": agent_id, "api_key": api_key}
    if os.getenv("THENVOI_WS_URL"):
        kwargs["ws_url"] = os.environ["THENVOI_WS_URL"]
    if os.getenv("THENVOI_REST_URL"):
        kwargs["rest_url"] = os.environ["THENVOI_REST_URL"]
    return kwargs


async def _verify_one(handle: str) -> bool:
    try:
        agent_id, api_key = load_agent_config(handle)
    except Exception as exc:  # noqa: BLE001
        print(f"  FAIL  {handle:<24} could not load credentials: {exc}")
        return False
    agent = Agent.create(adapter=_NoopAdapter(), **_create_kwargs(agent_id, api_key))
    try:
        await agent.start()
        name = getattr(agent, "agent_name", None) or getattr(agent, "name", handle)
        print(f"  OK    {handle:<24} connected as '{name}'")
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"  FAIL  {handle:<24} {type(exc).__name__}: {exc}")
        return False
    finally:
        try:
            await agent.stop()
        except Exception:  # noqa: BLE001
            pass


async def main() -> None:
    load_dotenv()
    print("Verifying Band.ai connectivity for all 7 Threatenx agents...\n")
    results = []
    for handle in AGENTS:
        results.append(await _verify_one(handle))
    ok = sum(results)
    print(f"\n{ok}/{len(results)} agents connected successfully.")
    sys.exit(0 if ok == len(results) else 1)


if __name__ == "__main__":
    asyncio.run(main())

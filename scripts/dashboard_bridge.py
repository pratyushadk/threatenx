#!/usr/bin/env python
"""Threatenx dashboard bridge — streams the live Band room to the UI over WebSocket.

Architecture:  Browser  ⇄ (WebSocket)  ⇄  this bridge  ⇄ (Band SDK/REST) ⇄  Band.ai

The bridge keeps all Band API keys server-side. The dashboard connects to it over
a WebSocket and receives an initial snapshot plus a live stream of each agent
message as the cascade unfolds.

Two modes (THREATENX_BRIDGE_MODE):
  * live   — create the incident room, post the bootstrap, then poll the live room
             transcript and broadcast new messages as they arrive. Requires the 7
             agent workers to be running (scripts/start_agents.sh).
  * replay — re-stream the seeded data/incident.json feed with realistic timing.
             No network/mesh needed — perfect for testing the dashboard's live path.

Endpoints (aiohttp, CORS-open):
  GET  /health           -> {"ok": true, "mode": ...}
  GET  /incident         -> current snapshot {mode, room_id, feed, dossier}
  POST /trigger          -> (live) (re)open the incident room; returns {room_id}
  POST /message {content} -> post an operator message into the room
  WS   /ws               -> snapshot then live {type: message|dossier} events

    THREATENX_BRIDGE_MODE=live  python scripts/dashboard_bridge.py
    THREATENX_BRIDGE_MODE=replay python scripts/dashboard_bridge.py   # default
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from aiohttp import WSMsgType, web
from dotenv import load_dotenv

from threatenx import scenario
from threatenx.brain import AgentBrain
from threatenx.incident_room import (
    fetch_transcript,
    make_client,
    message_to_entry,
    open_incident,
    post_message,
)

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s", datefmt="%H:%M:%S"
)
logger = logging.getLogger("threatenx.bridge")

MODE = os.getenv("THREATENX_BRIDGE_MODE", "replay").lower()
PORT = int(os.getenv("THREATENX_BRIDGE_PORT", "8787"))
POLL_SECONDS = float(os.getenv("THREATENX_POLL_SECONDS", "1.5"))


class Bridge:
    """Holds the shared incident state and fans messages out to WS clients."""

    def __init__(self) -> None:
        self.mode = MODE
        self.room_id: str | None = None
        self.feed: list[dict] = []
        self.dossier: dict | None = None
        self.clients: set[web.WebSocketResponse] = set()
        self._seen: set[str] = set()
        self._client = None  # lazily-created Band REST client (live mode)

    # ── fan-out ───────────────────────────────────────────────────────────
    async def broadcast(self, payload: dict) -> None:
        dead = []
        for ws in self.clients:
            try:
                await ws.send_json(payload)
            except Exception:  # noqa: BLE001
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)

    async def add_entry(self, entry: dict) -> None:
        self.feed.append(entry)
        await self.broadcast({"type": "message", "entry": entry})
        if entry.get("is_dossier") and self.dossier is None:
            self.dossier = AgentBrain.build_dossier().model_dump(mode="json")
            await self.broadcast({"type": "dossier", "dossier": self.dossier})

    def snapshot(self) -> dict:
        return {
            "type": "snapshot",
            "mode": self.mode,
            "room_id": self.room_id,
            "incident_id": scenario.INCIDENT_ID,
            "room_title": scenario.ROOM_TITLE,
            "feed": self.feed,
            "dossier": self.dossier,
        }

    # ── live mode ─────────────────────────────────────────────────────────
    async def trigger_live(self) -> str:
        if self._client is None:
            self._client = make_client()
        logger.info("Opening live incident room on the Band mesh...")
        self.room_id = await open_incident(self._client)
        logger.info("Room created: %s", self.room_id)
        return self.room_id

    async def poll_live(self) -> None:
        while True:
            try:
                if self.room_id and self._client is not None:
                    msgs = await fetch_transcript(self._client, self.room_id)
                    for msg in msgs:
                        if msg.id in self._seen:
                            continue
                        self._seen.add(msg.id)
                        await self.add_entry(message_to_entry(msg, len(self.feed)))
            except Exception as exc:  # noqa: BLE001 - keep polling through errors
                logger.warning("poll error: %s", exc)
            await asyncio.sleep(POLL_SECONDS)

    async def post_human(self, content: str) -> None:
        if self.mode == "live" and self.room_id and self._client is not None:
            await post_message(self._client, self.room_id, content)
        else:  # replay: just echo into the local feed
            entry = {
                "seq": len(self.feed), "id": f"local-{len(self.feed)}", "clock": "live",
                "from_agent": "Security Officer", "handle": "officer", "llm": None,
                "content": content, "mentions": [], "message_type": "query",
                "is_dossier": False, "payload": None,
            }
            await self.add_entry(entry)

    # ── replay mode ───────────────────────────────────────────────────────
    async def run_replay(self) -> None:
        path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "incident.json"
        )
        try:
            data = json.load(open(path, encoding="utf-8"))
        except FileNotFoundError:
            logger.error("No data/incident.json — run scripts/simulate_incident.py first.")
            return
        self.room_id = data.get("incident_id")
        await asyncio.sleep(0.6)
        for entry in data.get("feed", []):
            await self.add_entry(entry)
            await asyncio.sleep(1.2)
        logger.info("Replay complete (%d messages).", len(self.feed))


bridge = Bridge()


# ── HTTP / WS handlers ────────────────────────────────────────────────────
@web.middleware
async def cors_mw(request, handler):
    if request.method == "OPTIONS":
        resp = web.Response()
    else:
        resp = await handler(request)
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return resp


async def health(_req):
    return web.json_response({"ok": True, "mode": bridge.mode, "room_id": bridge.room_id})


async def incident(_req):
    return web.json_response(bridge.snapshot())


async def trigger(_req):
    if bridge.mode != "live":
        return web.json_response({"ok": False, "error": "bridge not in live mode"}, status=400)
    room_id = await bridge.trigger_live()
    return web.json_response({"ok": True, "room_id": room_id})


async def message(req):
    body = await req.json()
    content = (body or {}).get("content", "").strip()
    if not content:
        return web.json_response({"ok": False, "error": "empty content"}, status=400)
    await bridge.post_human(content)
    return web.json_response({"ok": True})


async def ws_handler(req):
    ws = web.WebSocketResponse(heartbeat=30)
    await ws.prepare(req)
    bridge.clients.add(ws)
    await ws.send_json(bridge.snapshot())
    logger.info("dashboard connected (%d client(s))", len(bridge.clients))
    try:
        async for msg in ws:
            if msg.type == WSMsgType.TEXT:
                try:
                    data = json.loads(msg.data)
                    if data.get("type") == "message" and data.get("content"):
                        await bridge.post_human(data["content"])
                except Exception:  # noqa: BLE001
                    pass
            elif msg.type == WSMsgType.ERROR:
                break
    finally:
        bridge.clients.discard(ws)
        logger.info("dashboard disconnected (%d client(s))", len(bridge.clients))
    return ws


async def on_startup(app: web.Application) -> None:
    load_dotenv()
    if bridge.mode == "live":
        try:
            await bridge.trigger_live()
        except Exception as exc:  # noqa: BLE001
            logger.error("Could not open live incident (are the workers running?): %s", exc)
        app["poller"] = asyncio.create_task(bridge.poll_live())
    else:
        app["replay"] = asyncio.create_task(bridge.run_replay())


async def on_cleanup(app: web.Application) -> None:
    for key in ("poller", "replay"):
        task = app.get(key)
        if task:
            task.cancel()


def build_app() -> web.Application:
    app = web.Application(middlewares=[cors_mw])
    app.add_routes(
        [
            web.get("/health", health),
            web.get("/incident", incident),
            web.post("/trigger", trigger),
            web.post("/message", message),
            web.get("/ws", ws_handler),
            web.options("/{tail:.*}", lambda r: web.Response()),
        ]
    )
    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    return app


if __name__ == "__main__":
    logger.info("Threatenx bridge starting in %s mode on port %d", bridge.mode, PORT)
    web.run_app(build_app(), host="0.0.0.0", port=PORT, print=None)

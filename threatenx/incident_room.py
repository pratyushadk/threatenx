"""Shared helpers for driving a LIVE incident on the Band.ai mesh.

Used by both ``scripts/trigger_incident.py`` (one-shot bootstrap) and
``scripts/dashboard_bridge.py`` (live mirror → dashboard WebSocket). Keeps all
Band REST plumbing in one place: create the room, invite the agents, post the
bootstrap detection, read the live transcript, and map Band messages into the
dashboard's feed-entry shape.
"""

from __future__ import annotations

import os

from band.client.rest import (
    AsyncRestClient,
    ChatMessageRequest,
    ChatMessageRequestMentionsItem,
    ChatRoomRequest,
    ParticipantRequest,
)
from band.config import load_agent_config

from .config import (
    AGENTS,
    AGENTS_BY_NAME,
    LOG_ANALYSIS,
    RISK_ASSESSMENT,
    THREAT_DETECTION,
)
from .scenario import Scenario, get_scenario, make_marker, strip_marker

# Case-insensitive name -> profile (Band may register e.g. "Threat detection agent").
_NAME_LOOKUP = {name.lower(): p for name, p in AGENTS_BY_NAME.items()}


def base_url() -> str:
    return os.getenv("THENVOI_REST_URL", "https://app.band.ai").rstrip("/")


def make_client(handle: str = THREAT_DETECTION.handle) -> AsyncRestClient:
    """REST client authenticated as one agent (default: the room owner / detector)."""
    _, api_key = load_agent_config(handle)
    return AsyncRestClient(base_url=base_url(), api_key=api_key)


def bootstrap_message(scenario: Scenario) -> str:
    """The Threat Detection Agent's opening message, with a hidden scenario marker
    so the generic live workers know which incident this room represents."""
    detection = scenario.fallback_narrative["threat-detection-agent"]
    return f"{detection} {make_marker(scenario.id)}"


async def open_incident(client: AsyncRestClient, scenario: Scenario | None = None) -> str:
    """Create the room, invite the other 6 agents, post the bootstrap. Returns room_id."""
    scenario = scenario or get_scenario(None)
    room = await client.agent_api_chats.create_agent_chat(chat=ChatRoomRequest())
    room_id = room.data.id

    for profile in AGENTS.values():
        if profile.handle == THREAT_DETECTION.handle:
            continue  # detector is the room owner already
        agent_id, _ = load_agent_config(profile.handle)
        try:
            await client.agent_api_participants.add_agent_chat_participant(
                room_id,
                participant=ParticipantRequest(participant_id=agent_id, role="member"),
            )
        except Exception:  # noqa: BLE001 - sibling/contact rules may vary; keep going
            pass

    mentions = []
    for profile in (LOG_ANALYSIS, RISK_ASSESSMENT):
        agent_id, _ = load_agent_config(profile.handle)
        mentions.append(
            ChatMessageRequestMentionsItem(id=agent_id, name=profile.name, handle=profile.handle)
        )
    await client.agent_api_messages.create_agent_chat_message(
        room_id, message=ChatMessageRequest(content=bootstrap_message(scenario), mentions=mentions)
    )
    return room_id


async def post_message(client: AsyncRestClient, room_id: str, content: str) -> None:
    """Post a free-text message into the room (used for the operator's manual input)."""
    mentions = []
    for name, profile in AGENTS_BY_NAME.items():
        if f"@{name}" in content or f"@{name.replace(' ', '')}" in content:
            agent_id, _ = load_agent_config(profile.handle)
            mentions.append(
                ChatMessageRequestMentionsItem(id=agent_id, name=profile.name, handle=profile.handle)
            )
    await client.agent_api_messages.create_agent_chat_message(
        room_id, message=ChatMessageRequest(content=content, mentions=mentions or None)
    )


async def fetch_transcript(client: AsyncRestClient, room_id: str):
    """Return the room's text messages, oldest-first."""
    resp = await client.agent_api_context.get_agent_chat_context(room_id, page=1, page_size=100)
    msgs = [m for m in resp.data if m.message_type == "text"]
    msgs.sort(key=lambda m: (m.inserted_at is None, m.inserted_at))
    return msgs


def message_to_entry(msg, seq: int) -> dict:
    """Map a Band ChatMessage into the dashboard feed-entry shape."""
    sender = msg.sender_name or msg.sender_type or "Unknown"
    profile = _NAME_LOOKUP.get(sender.lower())
    if profile:
        handle, llm = profile.handle, profile.llm
    elif msg.sender_type == "User":
        handle, llm = "officer", None
    else:
        handle, llm = "system", None
    clock = msg.inserted_at.strftime("%H:%M:%S") if msg.inserted_at else ""
    meta = msg.metadata or {}
    return {
        "seq": seq,
        "id": msg.id,
        "clock": clock,
        "from_agent": sender,
        "handle": handle,
        "llm": llm,
        "content": strip_marker(msg.content),
        "mentions": [],  # Band ChatMessage doesn't expose resolved mentions here
        "message_type": msg.message_type,
        "is_dossier": bool(meta.get("is_dossier")) or handle == "incident-commander",
        "payload": meta.get("threatenx_payload"),
    }

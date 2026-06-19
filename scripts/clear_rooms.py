#!/usr/bin/env python
"""Clear all old Threatenx Band.ai chat rooms so agents start fresh.

Run this whenever agents are stuck re-processing old messages.
Uses the Incident Commander's API key to list and delete all rooms.
"""
import httpx
import yaml
import sys

BASE_URL = "https://app.band.ai/api/v1"

# Load all agent API keys from agent_config.yaml
with open("agent_config.yaml") as f:
    config = yaml.safe_load(f)

total_deleted = 0

for agent_handle, agent_cfg in config.items():
    api_key = agent_cfg["api_key"]
    headers = {"Authorization": f"Bearer {api_key}"}

    print(f"\n[{agent_handle}] Fetching rooms...")
    try:
        resp = httpx.get(
            f"{BASE_URL}/agent/chats",
            headers=headers,
            params={"page": 1, "page_size": 100},
            timeout=15,
        )
        resp.raise_for_status()
        rooms = resp.json()

        # Handle both list response and dict with 'data' key
        if isinstance(rooms, dict):
            rooms = rooms.get("data", [])

        if not rooms:
            print(f"  No rooms found.")
            continue

        print(f"  Found {len(rooms)} room(s). Deleting...")
        for room in rooms:
            room_id = room.get("id") or room.get("chat_id")
            if not room_id:
                continue
            try:
                del_resp = httpx.delete(
                    f"{BASE_URL}/agent/chats/{room_id}",
                    headers=headers,
                    timeout=10,
                )
                if del_resp.status_code in (200, 204, 404):
                    print(f"  ✓ Deleted room {room_id}")
                    total_deleted += 1
                else:
                    print(f"  ✗ Room {room_id}: {del_resp.status_code} {del_resp.text[:80]}")
            except Exception as e:
                print(f"  ✗ Room {room_id} error: {e}")

    except Exception as e:
        print(f"  Error fetching rooms: {e}")

print(f"\n✅ Done. Deleted {total_deleted} room(s) across all agents.")
print("You can now restart agents fresh — no old messages will haunt them!")

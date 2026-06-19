#!/usr/bin/env python
"""Mark all pending Band.ai messages as failed so agents start fresh.

The Band API does not expose room deletion, but we can drain every agent's
message queue by marking all pending messages as 'failed'. The Band SDK will
then skip them on the next run.
"""
import sys
import yaml
import asyncio

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from thenvoi_rest import AsyncRestClient

BASE_URL = "https://app.band.ai"

with open("agent_config.yaml") as f:
    config = yaml.safe_load(f)


async def drain_agent(handle: str, api_key: str):
    client = AsyncRestClient(base_url=BASE_URL, api_key=api_key)
    print(f"\n[{handle}] Fetching rooms...")
    failed_count = 0
    try:
        rooms_resp = await client.agent_api_chats.list_agent_chats(page=1, page_size=100)
        rooms = getattr(rooms_resp, "data", rooms_resp) or []
        if not rooms:
            print(f"  No rooms found.")
            return 0

        print(f"  Found {len(rooms)} room(s). Draining pending messages...")
        for room in rooms:
            room_id = getattr(room, "id", None) or getattr(room, "chat_id", None)
            if not room_id:
                continue
            # Pull all pending messages and mark them failed
            try:
                msgs_resp = await client.agent_api_messages.list_agent_messages(
                    chat_id=room_id, status="processing", page=1, page_size=100
                )
                msgs = getattr(msgs_resp, "data", msgs_resp) or []
                for msg in msgs:
                    msg_id = getattr(msg, "id", None)
                    if not msg_id:
                        continue
                    try:
                        await client.agent_api_messages.mark_agent_message_failed(
                            chat_id=room_id, message_id=msg_id
                        )
                        print(f"  [FAILED] room={room_id[:8]}... msg={msg_id[:8]}...")
                        failed_count += 1
                    except Exception as e:
                        print(f"  [SKIP] msg {msg_id[:8]}: {str(e)[:60]}")
            except Exception as e:
                print(f"  [SKIP] room {room_id[:8]}: {str(e)[:60]}")
    except Exception as e:
        print(f"  Error: {e}")
    return failed_count


async def main():
    total = 0
    for handle, cfg in config.items():
        total += await drain_agent(handle, cfg["api_key"])
    print(f"\n[DONE] Marked {total} pending message(s) as failed across all agents.")
    print("Agents will now start fresh with no old stuck messages!")


asyncio.run(main())

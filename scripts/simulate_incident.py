#!/usr/bin/env python
"""Run the Threatenx demo incident end-to-end in MOCK mode.

This is the reliable, self-contained demo (the README's "seeded mock data
pipeline"). It instantiates all 7 agent brains, seeds the Romanian geo-anomaly
EDR alert, and lets them collaborate via the in-process :class:`MockMesh` —
exercising the exact same agent logic as live mode, but with no network/SDK.

It prints the live collaboration feed to the console and writes the full
incident (feed + timeline + dossier) to ``data/incident.json`` (and
``dashboard/public/incident.json`` if the dashboard exists) for the UI to render.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

from threatenx import scenario
from threatenx.brain import AgentBrain, Turn
from threatenx.config import AGENTS
from threatenx.mock_mesh import MockMesh

logging.basicConfig(level=logging.WARNING, format="%(message)s")

# Presentation-only scenario clock (maps a sender to its timeline moment).
CLOCK = {
    "EDR Telemetry": "10:15:00",
    "Threat Detection Agent": "10:15:10",
    "Log Analysis Agent": "10:15:30",
    "Malware Analysis Agent": "10:16:00",
    "Risk Assessment Agent": "10:16:30",
    "Compliance Agent": "10:17:00",
    "PR Agent": "10:17:30",
    "Incident Commander": "10:18:00",
}

# ── ANSI colors for a SOC-style console feed ──────────────────────────────────
RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
COLORS = {
    "EDR Telemetry": "\033[90m",
    "Threat Detection Agent": "\033[93m",
    "Log Analysis Agent": "\033[96m",
    "Malware Analysis Agent": "\033[95m",
    "Risk Assessment Agent": "\033[91m",
    "Compliance Agent": "\033[94m",
    "PR Agent": "\033[92m",
    "Incident Commander": "\033[1;97m",
}


def _color(name: str) -> str:
    return COLORS.get(name, "\033[97m")


def _seed_turn() -> Turn:
    event_json = json.dumps(scenario.SEED_LOG_EVENT, indent=2)
    f = scenario.FACTS
    content = (
        f"EDR ALERT {scenario.SEED_LOG_EVENT['log_id']}: successful login for "
        f"{f['user']} from {f['romania_ip']} ({f['login_location']}) at "
        f"{f['login_time']} via {f['auth_method']}. Prior login {f['prev_location']} "
        f"at {f['prev_time']}.\nRaw event:\n{event_json}"
    )
    return Turn(sender="EDR Telemetry", content=content)


async def _print_event(record: dict) -> None:
    name = record["from_agent"]
    clock = CLOCK.get(name, "")
    color = _color(name)
    mentions = record.get("mentions") or []
    arrow = f"{DIM} -> @{', @'.join(mentions)}{RESET}" if mentions else ""
    badge = ""
    profile = next((p for p in AGENTS.values() if p.name == name), None)
    if profile:
        badge = f"{DIM}[{profile.llm}]{RESET} "
    print(f"\n{DIM}{clock}{RESET} {color}{BOLD}{name}{RESET} {badge}{arrow}")
    # First line of the seed (the rest is raw JSON) vs. full agent narratives.
    body = record["content"]
    if record["handle"] == "system":
        body = body.split("\n")[0]
    print(f"  {body}")
    if record.get("is_dossier"):
        print(f"  {BOLD}*** INCIDENT DOSSIER STAGED FOR HUMAN APPROVAL ***{RESET}")


def _build_artifact(mesh: MockMesh) -> dict:
    feed = []
    for i, rec in enumerate(mesh.events):
        feed.append(
            {
                "seq": i,
                "clock": CLOCK.get(rec["from_agent"], ""),
                "from_agent": rec["from_agent"],
                "handle": rec["handle"],
                "llm": next((p.llm for p in AGENTS.values() if p.name == rec["from_agent"]), None),
                "content": rec["content"],
                "mentions": rec["mentions"],
                "message_type": rec["message_type"],
                "is_dossier": rec["is_dossier"],
                "payload": rec["payload"],
            }
        )
    dossier = mesh.dossier or {}
    return {
        "incident_id": scenario.INCIDENT_ID,
        "room_title": scenario.ROOM_TITLE,
        "severity": dossier.get("severity", scenario.DOSSIER_SEVERITY),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "seed_event": scenario.SEED_LOG_EVENT,
        "feed": feed,
        "timeline": dossier.get("timeline", scenario.TIMELINE),
        "compliance_flags": dossier.get("compliance_flags", scenario.COMPLIANCE_FLAGS),
        "communications": dossier.get("communications", scenario.COMMUNICATIONS),
        "proposed_actions": dossier.get("proposed_actions", scenario.PROPOSED_ACTIONS),
        "dossier": dossier,
    }


def _write_artifact(artifact: dict) -> list[str]:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    targets = [os.path.join(root, "data", "incident.json")]
    dashboard_public = os.path.join(root, "dashboard", "public")
    if os.path.isdir(dashboard_public):
        targets.append(os.path.join(dashboard_public, "incident.json"))
    written = []
    for path in targets:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(artifact, fh, indent=2)
        written.append(os.path.relpath(path, root))
    return written


async def main() -> None:
    load_dotenv()
    print(f"\n{BOLD}Threatenx // Incident Simulation — {scenario.ROOM_TITLE}{RESET}")
    print(f"{DIM}Detect. Decide. Defend.  (mock mesh — agent logic identical to live){RESET}")
    print("=" * 74)

    brains = [AgentBrain(profile) for profile in AGENTS.values()]
    mesh = MockMesh(brains, on_event=_print_event)
    await mesh.run(seed_target="Threat Detection Agent", seed=_seed_turn())

    print("\n" + "=" * 74)
    dossier = mesh.dossier
    if dossier:
        cf = dossier["compliance_flags"]
        print(f"{BOLD}DOSSIER{RESET}  severity={dossier['severity'].upper()}  "
              f"regulation={','.join(cf['regulation_active'])}  "
              f"deadline={cf['reporting_deadline_hours']}h")
        print(f"{BOLD}Proposed containment actions (require Human Officer approval):{RESET}")
        for a in dossier["proposed_actions"]:
            print(f"  [ ] {a['action_type']:<14} {a['target']:<26} ({a['risk_level']} risk)")
    else:
        print(f"{BOLD}No dossier produced — check agent cascade.{RESET}")

    written = _write_artifact(_build_artifact(mesh))
    print(f"\n{DIM}Artifact written to: {', '.join(written)}{RESET}\n")


if __name__ == "__main__":
    asyncio.run(main())

#!/usr/bin/env python
"""Run a Threatenx demo incident end-to-end in MOCK mode.

Reliable, self-contained demo (the "seeded mock data pipeline"). Instantiates all
7 agent brains for the chosen scenario, seeds the EDR alert, and lets them
collaborate via the in-process MockMesh — the exact agent logic used live, with
no network/SDK.

    python scripts/simulate_incident.py                     # default scenario
    python scripts/simulate_incident.py ransomware-lateral  # a specific scenario
    python scripts/simulate_incident.py all                 # every scenario

Writes data/incident_<id>.json per run (and data/incident.json +
dashboard/public/incident.json for the most recent), used by the dashboard.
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

from threatenx.brain import AgentBrain, Turn
from threatenx.config import AGENTS
from threatenx.mock_mesh import MockMesh
from threatenx.scenario import DEFAULT_SCENARIO_ID, Scenario, get_scenario, list_scenarios

logging.basicConfig(level=logging.WARNING, format="%(message)s")

# Presentation-only scenario clock (maps a sender to a timeline moment).
CLOCK = {
    "EDR Telemetry": "T+00:00",
    "Threat Detection Agent": "T+00:10",
    "Log Analysis Agent": "T+00:30",
    "Malware Analysis Agent": "T+01:00",
    "Risk Assessment Agent": "T+01:30",
    "Compliance Agent": "T+02:00",
    "PR Agent": "T+02:30",
    "Incident Commander": "T+03:00",
}

RESET, BOLD, DIM = "\033[0m", "\033[1m", "\033[2m"
COLORS = {
    "EDR Telemetry": "\033[90m", "Threat Detection Agent": "\033[93m",
    "Log Analysis Agent": "\033[96m", "Malware Analysis Agent": "\033[95m",
    "Risk Assessment Agent": "\033[91m", "Compliance Agent": "\033[94m",
    "PR Agent": "\033[92m", "Incident Commander": "\033[1;97m",
}


def _color(name: str) -> str:
    return COLORS.get(name, "\033[97m")


def _seed_turn(scenario: Scenario) -> Turn:
    return Turn(sender="EDR Telemetry", content=scenario.seed_message())


async def _print_event(record: dict) -> None:
    name = record["from_agent"]
    color, clock = _color(name), CLOCK.get(record["from_agent"], "")
    mentions = record.get("mentions") or []
    arrow = f"{DIM} -> @{', @'.join(mentions)}{RESET}" if mentions else ""
    profile = next((p for p in AGENTS.values() if p.name == name), None)
    badge = f"{DIM}[{profile.llm}]{RESET} " if profile else ""
    print(f"\n{DIM}{clock}{RESET} {color}{BOLD}{name}{RESET} {badge}{arrow}")
    body = record["content"].split("\n")[0] if record["handle"] == "system" else record["content"]
    print(f"  {body}")
    if record.get("is_dossier"):
        print(f"  {BOLD}*** INCIDENT DOSSIER STAGED FOR HUMAN APPROVAL ***{RESET}")


def _build_artifact(mesh: MockMesh, scenario: Scenario) -> dict:
    feed = [
        {
            "seq": i, "clock": CLOCK.get(rec["from_agent"], ""),
            "from_agent": rec["from_agent"], "handle": rec["handle"],
            "llm": next((p.llm for p in AGENTS.values() if p.name == rec["from_agent"]), None),
            "content": rec["content"], "mentions": rec["mentions"],
            "message_type": rec["message_type"], "is_dossier": rec["is_dossier"],
            "payload": rec["payload"],
        }
        for i, rec in enumerate(mesh.events)
    ]
    dossier = mesh.dossier or scenario.build_dossier().model_dump(mode="json")
    return {
        "incident_id": scenario.incident_id,
        "scenario_id": scenario.id,
        "name": scenario.name,
        "room_title": scenario.room_title,
        "severity": dossier.get("severity", scenario.dossier_severity),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "context": scenario.context,
        "seed_event": scenario.seed_log_event,
        "feed": feed,
        "timeline": dossier.get("timeline", scenario.timeline),
        "compliance_flags": dossier.get("compliance_flags", scenario.compliance_flags),
        "communications": dossier.get("communications", scenario.communications),
        "proposed_actions": dossier.get("proposed_actions", scenario.proposed_actions),
        "dossier": dossier,
    }


def _write_artifact(artifact: dict, scenario: Scenario) -> list[str]:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    paths = [
        os.path.join(root, "data", f"incident_{scenario.id}.json"),
        os.path.join(root, "data", "incident.json"),
    ]
    dash = os.path.join(root, "dashboard", "public")
    if os.path.isdir(dash):
        paths.append(os.path.join(dash, "incident.json"))
    written = []
    for path in paths:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(artifact, fh, indent=2)
        written.append(os.path.relpath(path, root))
    return written


async def run_scenario(scenario: Scenario) -> None:
    print(f"\n{BOLD}Threatenx // {scenario.name} — {scenario.room_title}{RESET}")
    print(f"{DIM}{scenario.description}{RESET}")
    print("=" * 78)
    brains = [AgentBrain(profile, scenario) for profile in AGENTS.values()]
    mesh = MockMesh(brains, on_event=_print_event)
    await mesh.run(seed_target="Threat Detection Agent", seed=_seed_turn(scenario))

    print("\n" + "=" * 78)
    dossier = mesh.dossier
    if dossier:
        cf = dossier["compliance_flags"]
        reg = ", ".join(cf["regulation_active"]) or "none (financial/operational)"
        print(f"{BOLD}DOSSIER{RESET}  severity={dossier['severity'].upper()}  "
              f"regulation={reg}  deadline={cf['reporting_deadline_hours']}h")
        print(f"{BOLD}Proposed containment (requires Human Officer approval):{RESET}")
        for a in dossier["proposed_actions"]:
            print(f"  [ ] {a['action_type']:<20} {a['target']:<32} ({a['risk_level']} risk)")
    written = _write_artifact(_build_artifact(mesh, scenario), scenario)
    print(f"\n{DIM}Artifact written to: {', '.join(written)}{RESET}")


async def main() -> None:
    load_dotenv()
    arg = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SCENARIO_ID
    if arg == "all":
        for scenario in list_scenarios():
            await run_scenario(scenario)
    else:
        await run_scenario(get_scenario(arg))
    print()


if __name__ == "__main__":
    asyncio.run(main())

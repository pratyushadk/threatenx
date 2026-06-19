#!/usr/bin/env python
"""Export all scenarios to JSON for the dashboard.

Writes ``dashboard/public/scenarios.json`` (and ``data/scenarios.json``): each
scenario's public bundle (context, seed EDR alert, timeline, dossier, proposed
actions) plus a deterministic ``feed`` built from the canned fallback narratives.

The dashboard uses this for the scenario selector and pre-incident context, and
to animate an offline replay when the live bridge isn't running. The bridge
streams the *real* agent feed when present.

    python scripts/export_scenarios.py
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from threatenx.config import AGENTS, INCIDENT_COMMANDER, SECURITY_OFFICER
from threatenx.scenario import Scenario, list_scenarios

# Cascade order for the offline feed (matches the live choreography).
_ORDER = [
    "threat-detection-agent", "log-analysis-agent", "malware-analysis-agent",
    "risk-assessment-agent", "compliance-agent", "pr-agent", "incident-commander",
]


def _offline_feed(scenario: Scenario) -> list[dict]:
    feed = [{
        "seq": 0, "id": "seed", "clock": "T+00:00", "from_agent": "EDR Telemetry",
        "handle": "system", "llm": None, "content": scenario.seed_summary,
        "mentions": ["Threat Detection Agent"], "message_type": "alert",
        "is_dossier": False, "payload": scenario.seed_log_event,
    }]
    for i, handle in enumerate(_ORDER, start=1):
        profile = AGENTS[handle]
        is_dossier = handle == INCIDENT_COMMANDER.handle
        mentions = [SECURITY_OFFICER] if is_dossier else profile.mentions
        payload = (scenario.build_dossier().model_dump(mode="json")
                   if is_dossier else scenario.findings[handle]["payload"])
        feed.append({
            "seq": i, "id": f"{scenario.id}-{handle}", "clock": "",
            "from_agent": profile.name, "handle": handle, "llm": profile.llm,
            "content": scenario.fallback_narrative[handle], "mentions": mentions,
            "message_type": "recommendation" if is_dossier else scenario.findings.get(handle, {}).get("message_type", "finding"),
            "is_dossier": is_dossier, "payload": payload,
        })
    return feed


def main() -> None:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    bundle = []
    for scenario in list_scenarios():
        pub = scenario.to_public()
        pub["feed"] = _offline_feed(scenario)
        bundle.append(pub)

    targets = [os.path.join(root, "data", "scenarios.json")]
    dash = os.path.join(root, "dashboard", "public")
    if os.path.isdir(dash):
        targets.append(os.path.join(dash, "scenarios.json"))
    for path in targets:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(bundle, fh, indent=2)
        print("wrote", os.path.relpath(path, root))


if __name__ == "__main__":
    main()

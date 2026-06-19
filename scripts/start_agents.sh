#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────
# Threatenx — launch all 7 specialized agents as live Band workers.
# Used by Railway/Render (see Procfile & DEPLOYMENT.md). Each agent is an
# independent process connected to the Band.ai WebSocket mesh; `wait` keeps
# the container alive as long as any agent is running.
# ─────────────────────────────────────────────────────────────
set -uo pipefail
cd "$(dirname "$0")/.."

# Prefer the project venv's python if present, else fall back to py launcher.
PY="py"
if   [ -f "venv/Scripts/python.exe" ]; then PY="venv/Scripts/python.exe"
elif [ -x "venv/bin/python" ];         then PY="venv/bin/python"
fi

echo "[start_agents] launching 7 Threatenx agents..."
$PY agents/threat_detection_agent.py &
$PY agents/log_analysis_agent.py &
$PY agents/malware_analysis_agent.py &
$PY agents/risk_assessment_agent.py &
$PY agents/compliance_agent.py &
$PY agents/pr_agent.py &
$PY agents/incident_commander.py &

# If any agent exits, keep the rest alive; container stays up until all stop.
wait

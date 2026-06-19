# Threatenx - Detect. Decide. Defend.

Threatenx is a collaborative multi-agent cybersecurity incident response platform designed to automate the triage, analysis, risk scoring, compliance drafting, and mitigation of security incidents. 

Rather than relying on a single monolithic AI, Threatenx coordinates a squad of specialized, autonomous agents (e.g., Log Analysis, Malware, Risk, Compliance, PR) communicating in real-time over the **Band (Thenvoi)** universal interaction mesh, keeping a **Human Security Officer** in the loop for final approval.

---

## 🚀 How It Works

1. **Detect:** The **Threat Detection Agent** identifies a security anomaly (such as a geographic login conflict) and spins up an incident-specific room in Band.ai.
2. **Decide:** Analysis agents join the room and coordinate dynamically in parallel. They query EDR/SIEM records, scan suspicious files, calculate business risk, and prepare legal/PR filings. The **Incident Commander Agent** synthesizes these findings into a unified incident dossier and action plan.
3. **Defend:** The **Human Security Officer** reviews the staged findings and communication materials on the dashboard, clicking approval to trigger automated containment scripts.

```
       +---------------------------------------------+
       |                  Band.ai                    |
       |               (Agent Mesh)                  |
       |                                             |
       |  +------------+             +------------+  |
       |  |  Log Agent | <=========> | Risk Agent |  |
       |  +------------+             +------------+  |
       |        ^                          ^         |
       |        |                          |         |
       |  +------------+             +------------+  |
       |  | Malw Agent | <=========> | Comp Agent |  |
       |  +------------+             +------------+  |
       +--------+--------------------------+---------+
                |                          |
                +------------+-------------+
                             |
                   +---------v---------+
                   |  Cmd Agent (Dossier)
                   +---------+---------+
                             |
                             v
                   +---------v---------+
                   |  Human Dashboard  | ===> [Approve Containment]
                   +-------------------+
```

---

## 🛠️ Tech Stack & Key Integrations

- **Orchestration Mesh:** [Band (Thenvoi)](https://band.ai) for communication, shared state rooms, and discovery.
- **Python SDK:** Connects custom LLM/tool agent pipelines using the `thenvoi-sdk-python` library. We use a **Composition Architecture** (via `SimpleAdapter`) rather than heavy frameworks.
- **LLM Models:** We use a "Mix and Match" strategy. **Google Gemini (1.5 Flash)** for rapid structured output (Worker agents) and **Llama 3 (via Groq)** for high-level reasoning (Commander agent).
- **Reference Web Dashboard:** Built using **Next.js (React)** with TailwindCSS, deployed to **Vercel**, streaming real-time room communication via WebSockets.
- **Agent Hosting:** Designed to run continuously in the background on platforms like **Railway** or **Render** for rapid MVP deployment.

---

## 🔒 Enterprise Privacy & Hybrid Deployment

Threatenx is built with absolute data privacy in mind, addressing the core objections CISOs have against cloud LLMs:
- **Hybrid Edge Agents:** "Worker" agents (like Log Analysis) deploy locally inside the customer's secure VPC or on-premise network as Docker containers.
- **Data Sanitization:** These edge agents query existing EDR/SIEM databases securely via local APIs. They analyze raw, sensitive logs and extract only sanitized metadata.
- **Zero-Trust Orchestration:** Only the anonymized metadata payloads are sent to the Band.ai cloud mesh for agent-to-agent coordination. Raw PII never leaves the customer's firewall.
- **Bring Your Own Model (BYOM):** Support for routing sensitive analysis to local, privacy-focused open-source LLMs (e.g., Llama 3) running on private infrastructure.

---

## 📁 Repository Documentation Layout

This repository contains the complete initial planning, product specification, and software requirements documentation for the Threatenx platform:

- 📄 **[PRD_Part1.md](PRD_Part1.md)**: Product goals, agent profiles (capabilities, missions, inputs/outputs), and a detailed chronological walkthrough of the Romanian login incident scenario.
- 📄 **[PRD_Part2.md](PRD_Part2.md)**: Non-functional requirements (performance, context scaling), dashboard UI layouts, Band integration details, metrics, and future roadmaps.
- 📄 **[SRS_Part1.md](SRS_Part1.md)**: Software Requirements Specification Part 1, establishing product scope, conventions, operating environment, design constraints, and core system features.
- 📄 **[SRS_Part2.md](SRS_Part2.md)**: Software Requirements Specification Part 2, defining external interfaces, database/API details, system architecture sequence diagrams, and formal **JSON schemas** for security events, detections, and agent messages.

---

## 📦 Getting Started

### Prerequisites
- Python 3.11+
- A [Band.ai](https://band.ai) account to obtain agent API credentials.

### Installation
Clone the repository and install the Thenvoi SDK:

```bash
# Clone the project
git clone https://github.com/tabrejansary/Threatenx.git
cd Threatenx

# Create a virtual environment and install the backend dependencies
python -m venv venv
source venv/bin/activate  # On Windows use: venv\Scripts\activate
pip install -r requirements.txt
```

> The Band SDK ships as the `band-sdk` package (it imports as `band`) and provides
> `Agent`, `SimpleAdapter`, `load_agent_config`, and the `band_*` platform tools.

### Environment Configuration
You need two configuration files to run Threatenx:

1. **`.env`** (For your LLM API Keys):
```bash
GEMINI_API_KEY="your-gemini-key"
GROQ_API_KEY="your-groq-key"
```

2. **`agent_config.yaml`** (For your Band Agent API Credentials):
```yaml
threat_detector:
  agent_id: "uuid-from-band"
  api_key: "api-key-from-band"
log_analyzer:
  agent_id: "uuid-from-band"
  api_key: "api-key-from-band"
# ... (repeat for all 7 agents)
```

### Running the Demo Simulation
*(Note: For rapid prototyping, hackathons, and product demonstrations, this uses a seeded, mock data pipeline to ensure perfect, reliable execution without needing live enterprise SIEM credentials.)*

To run the mock incident scenario simulating the geographic anomaly detection and subsequent agent collaboration loops:

```bash
python scripts/simulate_incident.py
```
*(This runs all 7 agent brains through the in-process `MockMesh` — identical agent
logic to live mode — seeding the Romanian geo-anomaly and printing the live
collaboration feed. It writes the full incident to `data/incident.json` and
`dashboard/public/incident.json` for the dashboard to render.)*

### Watch the LIVE multi-agent cascade in the dashboard

The dashboard streams the real Band room over a WebSocket **bridge**
(`scripts/dashboard_bridge.py`). The browser talks to the bridge; the bridge
holds the Band keys and mirrors the live room — keys never reach the browser.

```
 Browser ⇄ (WebSocket) ⇄ dashboard_bridge.py ⇄ (Band SDK/REST) ⇄ Band.ai mesh
```

Use **three terminals** (all from the repo root, venv activated):

```bash
# 0. one-time: confirm all 7 agents authenticate to Band
python scripts/verify_setup.py

# Terminal 1 — start the 7 live agent workers (they connect + wait for @mentions)
bash scripts/start_agents.sh

# Terminal 2 — start the bridge in LIVE mode. On startup it creates the incident
# room, invites the agents, posts the bootstrap detection, then polls the live
# room and streams every message to the dashboard. (Wait ~5s after Terminal 1.)
THREATENX_BRIDGE_MODE=live  python scripts/dashboard_bridge.py

# Terminal 3 — start the dashboard
cd dashboard && npm install && npm run dev    # http://localhost:3000
```

Open **http://localhost:3000** — the header shows **● LIVE · Band mesh** and the
collaboration feed fills in as the agents talk over the real mesh. The system
timeline, dossier/communications viewer, and the HITL **Action Center**
(approve → POSTs `/api/approve`) update alongside. Type in the message box to
post into the live room as the operator.

> One-shot alternative (no dashboard streaming): `python scripts/trigger_incident.py`
> just creates the room and bootstraps the cascade; watch it in the Band web app.

### Test the live UI path without the mesh (replay mode)

The bridge's **replay** mode re-streams `data/incident.json` over the exact same
WebSocket, so you can demo/develop the real-time UI with zero network:

```bash
python scripts/simulate_incident.py                 # produce data/incident.json
python scripts/dashboard_bridge.py                  # replay is the default mode
cd dashboard && npm run dev                          # badge shows "REPLAY (bridge)"
```

If the bridge isn't running at all, the dashboard still works: it falls back to
animating the static `public/incident.json` (badge: "offline (static)").

> The dashboard points at `ws://localhost:8787/ws` by default. Override with
> `NEXT_PUBLIC_BRIDGE_URL` (e.g. for a deployed bridge).

### LLM "Mix and Match" notes
- The **Incident Commander** reasons with **Llama 3 (70B) via Groq**.
- The six **worker agents** parse with **Gemini Flash**. Every LLM call has a
  graceful fallback to the seeded narrative, so the demo always completes even if
  a key is rate-limited or offline.

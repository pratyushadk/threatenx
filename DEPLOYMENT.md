# Threatenx Deployment Guide

This guide details the deployment strategy for the Threatenx platform. It covers the rapid, cloud-based deployment model used for the **Hackathon / MVP Demo**, as well as the narrative for the **Enterprise Production Pitch**.

---

## 1. Frontend Deployment (Vercel)

The Threatenx Dashboard is a Next.js application designed to be deployed seamlessly on Vercel.

### Prerequisites
*   A Vercel account linked to your GitHub repository.
*   Your Band.ai API configuration (if required for the frontend client).

### Deployment Steps
1.  **Push to GitHub:** Ensure your Next.js frontend code is pushed to the `main` branch of your repository.
2.  **Import to Vercel:** Go to the Vercel dashboard and click "Add New Project". Select your Threatenx repository.
3.  **Framework Preset:** Vercel will automatically detect `Next.js`.
4.  **Environment Variables:** Add any necessary environment variables (e.g., `NEXT_PUBLIC_BAND_API_URL`) in the Vercel UI.
5.  **Deploy:** Click Deploy. Vercel will build the React application and provide a live production URL (e.g., `threatenx.vercel.app`).
6.  **Continuous Integration:** Every subsequent push to the `main` branch will automatically trigger a new build and deployment.

---

## 2. Agent Backend Deployment (Railway or Render)

The "backend" of Threatenx consists of 7 standalone Python scripts (the agents) that run continuously, listening to the Band.ai WebSockets. For the MVP, we will host these on **Railway** (or **Render**) using a worker-style deployment.

### Prerequisites
*   A `requirements.txt` file containing `thenvoi-sdk`, `google-generativeai`, `groq`, and `pydantic`.
*   A start script (e.g., `start_agents.sh` or a `Procfile`) to launch all 7 Python agents simultaneously in the background.

### Deployment Steps (Railway)
1.  **Create Project:** Go to Railway.app and click "New Project" -> "Deploy from GitHub repo".
2.  **Select Repository:** Choose your Threatenx backend repository.
3.  **Environment Variables:** Navigate to the "Variables" tab in Railway and add the secrets from your `.env` file:
    *   `GEMINI_API_KEY`
    *   `GROQ_API_KEY`
    *   *Note:* The individual `ACP_AGENT_ID` and `ACP_API_KEY` credentials for the 7 agents should either be committed in `agent_config.yaml` (if safe/mock) or added as environment variables.
4.  **Custom Start Command:** By default, Railway looks for a web server. We need to tell it to run our background workers. Go to Settings -> Deploy -> Custom Start Command and enter:
    ```bash
    bash scripts/start_agents.sh
    ```
    *(This bash script will simply contain `python agents/log_analyzer.py & python agents/incident_commander.py & wait` to keep all agents alive in one container).*
5.  **Deploy:** Railway will build the Python environment and spin up the container. The agents will immediately connect to the Band.ai cloud and wait for webhooks.

---

## 3. The Enterprise Pitch (How to present this to Judges)

During your hackathon presentation, it is critical to distinguish between *how you built the MVP* and *how the product is designed for production*.

**What you will say:**
> "For this MVP, our Next.js dashboard is hosted on Vercel, and our Python agents are running in a secure container on Railway. However, the true architecture of Threatenx is designed for **Hybrid Edge Deployment**."

**The Production Architecture (To explain to judges):**
1.  **Cloud Dashboard:** The Vercel frontend remains in the cloud.
2.  **Edge Agents:** In a real-world enterprise scenario, the Python agents are packaged into **Docker containers** and handed to the customer. 
3.  **On-Premise Execution:** The customer runs those Docker containers *inside their own secure VPC/On-Premise servers*.
4.  **Absolute Privacy:** Because the agents run locally, they can query sensitive Splunk/Active Directory databases directly. They process the PII locally, and only send sanitized, safe summaries over the WebSockets to the Band.ai cloud for the Dashboard to display.

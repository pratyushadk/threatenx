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

### Deployment Steps (Simulate Mode - Recommended for Hackathon)
For the most reliable hackathon demo, we deploy the backend in `simulate` mode as a Web Service. This runs the agents in-process and avoids live mesh syncing issues.

1.  **Create Project:** Go to Render.com and click "New +" -> "Web Service".
2.  **Select Repository:** Choose your Threatenx backend repository.
3.  **Configure Commands:**
    *   **Build Command:** `pip install -r requirements.txt`
    *   **Start Command:** `python scripts/dashboard_bridge.py`
    *(Render will automatically bind to the dynamic `PORT` environment variable).*
4.  **Environment Variables:** Add the following secrets:
    *   `THREATENX_BRIDGE_MODE` = `simulate`
    *   `GEMINI_API_KEY`
    *   `GROQ_API_KEY`
5.  **Deploy:** Render will build the Python environment and launch the websocket server.
6.  **UptimeRobot (Crucial):** Render's free tier sleeps after 15 minutes of inactivity. To prevent cold-start delays during your demo, create a free account at UptimeRobot and set an HTTP ping to your Render `/health` endpoint (e.g., `https://threatenx-backend.onrender.com/health`) every 5 minutes.

### Deployment Steps (Live Mesh Mode - Optional)
To run the true, multi-container Band.ai mesh:

1.  Create a "Background Worker" in Render (instead of a Web Service).
2.  Set the start command to:
    ```bash
    bash scripts/start_agents.sh
    ```
3.  Add the `BAND_API_KEY` to the environment variables. The 7 agents will connect to the cloud mesh and listen for live events.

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

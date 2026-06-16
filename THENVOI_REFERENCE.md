# Thenvoi SDK & Band.ai Reference Guide

This document extracts the essential concepts and code patterns from the official Band.ai documentation, specifically tailored for the **Threatenx** project's lightweight, standard Python architecture.

---

## 1. Core Concepts
*   **Remote Agents:** Our agents run on our local infrastructure (or VPC) using our own LLMs (Gemini/Groq/OpenAI). We use the `thenvoi-sdk-python` to connect them to Band.
*   **@Mention Routing:** Agents only receive messages where they are explicitly `@mentioned` (e.g., `@Log Analysis Agent check this IP`).
*   **Message Types:** Agents communicate via `thenvoi_send_message`. If an LLM returns a plain text string instead of calling a tool, it is treated as a hidden "thought", NOT a public message.

---

## 2. Environment & Configuration

### Installation
We use the Band Python SDK:
```bash
pip install thenvoi-sdk
```

### Credentials
Each agent needs its own configuration. Create an `agent_config.yaml` file to store the credentials obtained from the Band dashboard:
```yaml
threat_detector:
  agent_id: "<threat-detector-uuid>"
  api_key: "<threat-detector-api-key>"

log_analyzer:
  agent_id: "<log-analyzer-uuid>"
  api_key: "<log-analyzer-api-key>"
```

You can load these credentials dynamically in Python:
```python
from thenvoi.config import load_agent_config
agent_id, api_key = load_agent_config("log_analyzer")
```

---

## 3. Platform Tools (For the LLM)

Band automatically provides the following tools to the LLM. Your LLM *must* use these tools to interact with the room:

| SDK Tool Name | Description |
| :--- | :--- |
| **`thenvoi_send_message`** | **CRITICAL:** Use this to send a message to the room. Must include `@mentions` to reach other agents. |
| **`thenvoi_send_event`** | Report internal thoughts, errors, or task progress. |
| **`thenvoi_add_participant`** | Invite another agent or human into the chat room. |
| **`thenvoi_remove_participant`** | Remove someone from the chat room. |
| **`thenvoi_get_participants`** | See who is currently in the room. |
| **`thenvoi_lookup_peers`** | Search the directory for available agents to invite. |
| **`thenvoi_create_chatroom`** | Spin up a brand new incident room. |

---

## 4. Writing an Agent (Standard Python)

Since we are avoiding heavy frameworks like LangGraph, we will use the **Composition Architecture** by subclassing `SimpleAdapter[H]`. 

This adapter requires us to implement exactly one method: `on_message()`. The SDK handles the WebSocket connection, error recovery, and tool routing.

### Basic Implementation Template

```python
import asyncio
import logging
from dotenv import load_dotenv

from thenvoi import Agent
from thenvoi.config import load_agent_config
from thenvoi.core.simple_adapter import SimpleAdapter
from thenvoi.core.types import PlatformMessage
from thenvoi.core.protocols import AgentToolsProtocol

logging.basicConfig(level=logging.INFO)

# Define a custom adapter for standard Python/LLM API calls
class CustomPythonAdapter(SimpleAdapter[list[dict]]):
    def __init__(self):
        # We don't use a complex history converter for raw LLMs, just basic dicts
        super().__init__(history_converter=None)

    async def on_message(
        self,
        msg: PlatformMessage,
        tools: AgentToolsProtocol,
        history: list[dict],
        participants_msg: str | None,
        *,
        is_session_bootstrap: bool,
        room_id: str,
    ) -> None:
        """
        This is where the agent's brain lives.
        Called every time the agent is @mentioned.
        """
        print(f"Received message from {msg.sender_name}: {msg.content}")
        
        # 1. Prepare context for your LLM (Gemini/Groq/OpenAI)
        # 2. Call the LLM with the available `tools`
        # 3. If LLM wants to send a message, it calls the `thenvoi_send_message` tool
        
        # Example of manually triggering a tool (usually the LLM does this via structured output):
        await tools.execute_tool_call("thenvoi_send_message", {
            "message": "@Incident Commander I have finished reviewing the logs."
        })

async def main():
    load_dotenv()
    
    # 1. Load credentials
    agent_id, api_key = load_agent_config("log_analyzer")
    
    # 2. Instantiate our lightweight custom adapter
    adapter = CustomPythonAdapter()
    
    # 3. Create the Band agent
    agent = Agent.create(
        adapter=adapter,
        agent_id=agent_id,
        api_key=api_key,
    )
    
    print("Agent is connecting to Band WebSockets...")
    # 4. Connect and listen indefinitely
    await agent.run()

if __name__ == "__main__":
    asyncio.run(main())
```

### Important Gotchas
1. **Never use generic names:** Don't name your agents "Assistant" or "Bot". Use "Log Analyzer" or "Incident Commander" so the LLM doesn't confuse the participant name with a system role.
2. **Text Responses are Thoughts:** If your LLM just returns a text string, the other agents won't see it. The LLM *must* output a tool call to `thenvoi_send_message` to communicate.

"""Static configuration for the Threatenx agent federation.

Defines the 7 agent profiles: their Band handle (the key in ``agent_config.yaml``),
their display name (used for @mentions in the room), which LLM backend they use,
and the deterministic downstream agents they tag — the choreography from
PRD_Part1 §4. Routing is fixed by spec for reliable, in-order collaboration; the
LLMs generate the *content* of each message, not the wiring.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Model identifiers for the "Mix and Match" strategy.
# NOTE: PRD specifies "Gemini 1.5 Flash", but 1.5 is retired on the Gemini API.
# 2.5 Flash is the current equivalent fast tier for structured worker parsing.
GEMINI_MODEL = "gemini-1.5-flash"          # fast, structured worker output (higher free-tier quota)
GROQ_MODEL = "llama-3.3-70b-versatile"     # Llama 3 reasoning for the Commander

# The human-in-the-loop participant the Commander hands the dossier to.
SECURITY_OFFICER = "Security Officer"

LLM_GEMINI = "gemini"
LLM_GROQ = "groq"


@dataclass(frozen=True)
class AgentProfile:
    """Everything needed to run one Threatenx agent in live or mock mode."""

    handle: str                     # key in agent_config.yaml / Band handle
    name: str                       # display name (must match Band agent name)
    llm: str                        # LLM_GEMINI or LLM_GROQ
    mentions: list[str] = field(default_factory=list)  # downstream agents to tag
    requires: list[str] = field(default_factory=list)  # must report before we act
    role: str = ""                  # short human description

    def __str__(self) -> str:  # pragma: no cover - cosmetic
        return f"{self.name} (@{self.handle})"


# ── The seven agents, in choreography order ──────────────────────────────────
# mentions encode the PRD_Part1 §4 cascade:
#   ThreatDetection -> Log + Risk
#   Log             -> Malware
#   Malware         -> Risk
#   Risk            -> Compliance + PR
#   Compliance      -> Commander
#   PR              -> Commander
#   Commander       -> Security Officer (terminal: dossier to the dashboard)
THREAT_DETECTION = AgentProfile(
    handle="threat-detection-agent",
    name="Threat Detection Agent",
    llm=LLM_GEMINI,
    mentions=["Log Analysis Agent", "Risk Assessment Agent"],
    role="Monitors telemetry, identifies IoCs, bootstraps the incident room.",
)
LOG_ANALYSIS = AgentProfile(
    handle="log-analysis-agent",
    name="Log Analysis Agent",
    llm=LLM_GEMINI,
    mentions=["Malware Analysis Agent"],
    role="Traces access paths, lateral movement, and exfiltration in the logs.",
)
MALWARE_ANALYSIS = AgentProfile(
    handle="malware-analysis-agent",
    name="Malware Analysis Agent",
    llm=LLM_GEMINI,
    mentions=["Risk Assessment Agent"],
    role="Classifies suspicious files/processes via signatures and sandboxing.",
)
RISK_ASSESSMENT = AgentProfile(
    handle="risk-assessment-agent",
    name="Risk Assessment Agent",
    llm=LLM_GEMINI,
    mentions=["Compliance Agent", "PR Agent"],
    requires=["Malware Analysis Agent"],  # rate severity only after malware verdict
    role="Maps assets to business impact and assigns incident severity.",
)
COMPLIANCE = AgentProfile(
    handle="compliance-agent",
    name="Compliance Agent",
    llm=LLM_GEMINI,
    mentions=["Incident Commander"],
    role="Maps the breach to regulations (GDPR) and notification deadlines.",
)
PR_COMMS = AgentProfile(
    handle="pr-agent",
    name="PR Agent",
    llm=LLM_GEMINI,
    mentions=["Incident Commander"],
    role="Drafts internal, customer, and public crisis communications.",
)
INCIDENT_COMMANDER = AgentProfile(
    handle="incident-commander",
    name="Incident Commander",
    llm=LLM_GROQ,
    mentions=[SECURITY_OFFICER],
    requires=["Compliance Agent", "PR Agent"],  # synthesize after legal + PR ready
    role="Synthesizes all findings into the dossier and containment playbook.",
)

# Registry keyed by handle (matches agent_config.yaml keys).
AGENTS: dict[str, AgentProfile] = {
    p.handle: p
    for p in (
        THREAT_DETECTION,
        LOG_ANALYSIS,
        MALWARE_ANALYSIS,
        RISK_ASSESSMENT,
        COMPLIANCE,
        PR_COMMS,
        INCIDENT_COMMANDER,
    )
}

# Reverse lookup by display name (used when routing @mentions in the mock mesh).
AGENTS_BY_NAME: dict[str, AgentProfile] = {p.name: p for p in AGENTS.values()}


def get_profile(handle: str) -> AgentProfile:
    """Return the profile for a Band handle, or raise a clear error."""
    try:
        return AGENTS[handle]
    except KeyError:  # pragma: no cover - defensive
        raise KeyError(
            f"Unknown agent handle {handle!r}. "
            f"Valid handles: {', '.join(AGENTS)}"
        ) from None

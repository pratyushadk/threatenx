"""Pydantic data contracts for Threatenx.

These mirror the formal JSON schemas in SRS_Part2 §6 exactly. They are the
"common interaction language" serialized into agent messages so downstream
agents (and the dashboard) can read findings programmatically rather than
parsing prose.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


def _now_iso() -> str:
    """ISO-8601 timestamp in UTC (schema uses date-time strings)."""
    return datetime.now(timezone.utc).isoformat()


# ── Enums (constrained vocabularies from the schemas) ────────────────────────
class Severity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class EventType(str, Enum):
    LOGIN = "login"
    FILE_ACCESS = "file_access"
    NETWORK_REQUEST = "network_request"
    PROCESS_CREATION = "process_creation"


class Status(str, Enum):
    SUCCESS = "success"
    FAILED = "failed"


class ThreatType(str, Enum):
    BRUTE_FORCE = "brute_force"
    RANSOMWARE = "ransomware"
    DATA_EXFILTRATION = "data_exfiltration"
    GEOGRAPHIC_ANOMALY = "geographic_anomaly"
    CRYPTOJACKING = "cryptojacking"
    LATERAL_MOVEMENT = "lateral_movement"


class MessageType(str, Enum):
    FINDING = "finding"
    ALERT = "alert"
    RECOMMENDATION = "recommendation"
    QUERY = "query"


class ActionType(str, Enum):
    BLOCK_IP = "block_ip"
    LOCK_USER = "lock_user"
    ISOLATE_HOST = "isolate_host"
    PASSWORD_RESET = "password_reset"
    REVOKE_KEY = "revoke_key"                 # revoke a leaked cloud/IAM credential
    TERMINATE_INSTANCES = "terminate_instances"  # tear down rogue cloud compute
    QUARANTINE_FILE = "quarantine_file"       # isolate a malicious binary/file


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


# ── SRS §6.1 — Security Log Event ────────────────────────────────────────────
class SecurityLogEvent(BaseModel):
    """A telemetry alert ingested into the Triage Engine (the EDR webhook)."""

    timestamp: str = Field(default_factory=_now_iso)
    log_id: str
    source_ip: str
    destination_ip: str
    event_type: EventType
    severity: Severity
    user_id: str
    location: str
    status: Status
    metadata: dict[str, Any] = Field(default_factory=dict)


# ── SRS §6.2 — Threat Detection Output ───────────────────────────────────────
class ThreatDetectionOutput(BaseModel):
    """Emitted by the Threat Detection Agent to bootstrap an investigation."""

    detection_id: str
    linked_logs: list[str] = Field(default_factory=list)
    threat_type: ThreatType
    confidence_score: float = Field(ge=0.0, le=1.0)
    severity: Severity
    agent: str = "ThreatDetectionAgent"
    summary: str


# ── SRS §6.3 — Agent Message ─────────────────────────────────────────────────
class AgentMessage(BaseModel):
    """The structured envelope for every message exchanged in the Band room."""

    from_agent: str
    to_agent: str  # target agent name or "all"
    incident_id: str
    message_type: MessageType
    content: dict[str, Any] = Field(default_factory=dict)
    timestamp: str = Field(default_factory=_now_iso)


# ── SRS §6.4 — Incident Dossier Recommendation ───────────────────────────────
class TimelineEntry(BaseModel):
    time: str
    event: str
    source: str


class ComplianceFlags(BaseModel):
    regulation_active: list[str] = Field(default_factory=list)
    reporting_deadline_hours: int = 0


class Communications(BaseModel):
    customer_alert_draft: str
    press_release_draft: str


class ProposedAction(BaseModel):
    action_id: str
    action_type: ActionType
    target: str
    description: str
    risk_level: RiskLevel


class IncidentDossierRecommendation(BaseModel):
    """The Incident Commander's final output, staged for the Human Officer."""

    incident_id: str
    severity: Severity
    timeline: list[TimelineEntry] = Field(default_factory=list)
    compliance_flags: ComplianceFlags
    communications: Communications
    proposed_actions: list[ProposedAction] = Field(default_factory=list)

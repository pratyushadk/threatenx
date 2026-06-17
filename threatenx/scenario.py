"""Seeded incident scenario — the Romanian geographic anomaly & PII breach.

This is the "seeded, mock data pipeline" referenced in the README: a fixed set
of forensic facts so the demo runs reliably without live SIEM/EDR credentials.

Two roles:
  * Each agent's structured *payload* (its AgentMessage.content) is built from
    these facts deterministically — the forensics are ground truth, not invented.
  * Each agent's *narrative* is normally written live by its LLM (grounded on
    these facts), but ``FALLBACK_NARRATIVE`` provides a canned line so the
    cascade never breaks if an LLM is unavailable.

Mirrors PRD_Part1 §4 (chronological walkthrough) and the SRS_Part2 §6 examples.
"""

from __future__ import annotations

INCIDENT_ID = "incident-2026-06-14-geo"
ROOM_TITLE = "#incident-2026-06-14-geo"

# ── Ground-truth forensic facts shared across agents ─────────────────────────
FACTS = {
    "user": "jsmith@company.com",
    "romania_ip": "185.112.144.12",
    "internal_ip": "192.168.12.9",
    "prev_location": "Chicago, USA",
    "prev_time": "06:12 UTC",
    "login_location": "Romania",
    "login_time": "10:15 UTC",
    "auth_method": "MFA_Token",
    "db_server": "DB-Prod-09",
    "query": "SELECT * FROM Customers",
    "exfil_volume": "4.2 GB",
    "exfil_url": "https://exfil-server-romania.com/incoming",
    "c2_domain": "exfil-server-romania.com",
    "file_name": "dump_pii.py",
    "file_path": r"C:\Users\jsmith\AppData\Local\Temp\dump_pii.py",
    "md5": "e99a18c428cb38d5f260853678922e03",
    "sha256": "3b7c9f1e2a4d6b8c0e1f2a3b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d",
    "affected_count": 150_000,
    "data_types": ["Names", "Emails", "Hashed Passwords"],
    "regulation": "GDPR",
    "article": "Article 33",
    "deadline_hours": 72,
}

# ── SRS §6.1 — the raw EDR alert that triggers everything ─────────────────────
SEED_LOG_EVENT = {
    "timestamp": "2026-06-14T10:15:00Z",
    "log_id": "log-ad-99812",
    "source_ip": FACTS["romania_ip"],
    "destination_ip": FACTS["internal_ip"],
    "event_type": "login",
    "severity": "medium",
    "user_id": FACTS["user"],
    "location": "Romania",
    "status": "success",
    "metadata": {
        "auth_method": "MFA_Token",
        "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    },
}

# ── SRS §6.2 — Threat Detection Agent's bootstrap detection ──────────────────
DETECTION = {
    "detection_id": "det-2026-614-01",
    "linked_logs": ["log-ad-99812"],
    "threat_type": "geographic_anomaly",
    "confidence_score": 0.95,
    "severity": "high",
    "agent": "ThreatDetectionAgent",
    "summary": (
        "Successful login for user jsmith@company.com originating from Romanian "
        "IP while previous login from Chicago was active 4 hours prior."
    ),
}

# ── Per-agent structured findings (AgentMessage.content payloads) ─────────────
# Keyed by agent handle. Built from FACTS; agents serialize these into the room.
FINDINGS: dict[str, dict] = {
    "threat-detection-agent": {
        "message_type": "alert",
        "payload": DETECTION,
    },
    "log-analysis-agent": {
        "message_type": "finding",
        "payload": {
            "compromised_user": FACTS["user"],
            "accessed_server": FACTS["db_server"],
            "query_executed": FACTS["query"],
            "exfiltration_volume": FACTS["exfil_volume"],
            "exfiltration_destination": FACTS["romania_ip"],
            "exfiltration_url": FACTS["exfil_url"],
            "suspicious_file": FACTS["file_name"],
            "file_path": FACTS["file_path"],
            "md5_hash": FACTS["md5"],
        },
    },
    "malware-analysis-agent": {
        "message_type": "finding",
        "payload": {
            "file_name": FACTS["file_name"],
            "sha256": FACTS["sha256"],
            "classification": "Trojan (data-exfiltration framework)",
            "confidence": 0.97,
            "behaviors": [
                "Embedded obfuscated exfiltration routines",
                f"Hardcoded C2 domain: {FACTS['c2_domain']}",
                "Disables local audit logging (EventLog-Security)",
                "Modifies registry keys to evade detection",
            ],
            "c2_indicators": [FACTS["c2_domain"], FACTS["romania_ip"]],
        },
    },
    "risk-assessment-agent": {
        "message_type": "alert",
        "payload": {
            "severity": "critical",
            "risk_score": 9.6,
            "compromised_asset": FACTS["db_server"],
            "asset_classification": "Active Customer Database (Tier-1)",
            "data_exposed": FACTS["data_types"],
            "affected_records": FACTS["affected_count"],
            "regulatory_scope": ["GDPR"],
            "business_impact": (
                "Confirmed exfiltration of PII for ~150,000 EU residents from the "
                "primary customer database. Reputational and regulatory exposure."
            ),
        },
    },
    "compliance-agent": {
        "message_type": "recommendation",
        "payload": {
            "regulation": FACTS["regulation"],
            "article": FACTS["article"],
            "breach_confirmed": True,
            "reporting_deadline_hours": FACTS["deadline_hours"],
            "notification_targets": [
                "Lead Supervisory Authority (DPA)",
                "Affected data subjects (EU residents)",
            ],
            "document": "GDPR_Breach_Report_Incident_2026.pdf",
        },
    },
    "pr-agent": {
        "message_type": "recommendation",
        "payload": {
            "customer_alert_draft": (
                "Subject: Important Security Notice — Please Reset Your Password\n\n"
                "We recently detected unauthorized access affecting some customer "
                "account data. As a precaution, we are requiring a password reset. "
                "Your security is our priority and we are taking immediate action."
            ),
            "press_release_draft": (
                "FOR IMMEDIATE RELEASE: We identified and contained a security "
                "incident involving unauthorized access to a customer database. We "
                "have engaged regulators, notified affected users, and implemented "
                "additional safeguards. We remain committed to transparency."
            ),
            "internal_memo_draft": (
                "EXECUTIVE BRIEFING: Confirmed PII breach (DB-Prod-09). GDPR 72-hour "
                "clock active. Containment staged for Security Officer approval."
            ),
            "recommended_tone": "transparent, reassuring, safety-first",
        },
    },
}

# ── Dossier components (SRS §6.4) assembled by the Incident Commander ─────────
TIMELINE = [
    {"time": "10:15:00", "event": "Anomaly detected: Login from Romania", "source": "Threat Detection Agent"},
    {"time": "10:15:30", "event": "DB-Prod-09 accessed; 4.2 GB exfiltrated", "source": "Log Analysis Agent"},
    {"time": "10:16:00", "event": "dump_pii.py confirmed as Trojan script", "source": "Malware Analysis Agent"},
    {"time": "10:16:30", "event": "Severity rated CRITICAL; GDPR scope (PII of 150k EU residents)", "source": "Risk Assessment Agent"},
    {"time": "10:17:00", "event": "GDPR 72-hour reporting clock started", "source": "Compliance Agent"},
    {"time": "10:17:30", "event": "Customer/press/internal communications drafted", "source": "PR Agent"},
]

COMPLIANCE_FLAGS = {
    "regulation_active": ["GDPR"],
    "reporting_deadline_hours": 72,
}

COMMUNICATIONS = {
    "customer_alert_draft": FINDINGS["pr-agent"]["payload"]["customer_alert_draft"],
    "press_release_draft": FINDINGS["pr-agent"]["payload"]["press_release_draft"],
}

PROPOSED_ACTIONS = [
    {
        "action_id": "act-01",
        "action_type": "block_ip",
        "target": FACTS["romania_ip"],
        "description": "Block Romanian exfiltration destination IP at the firewall.",
        "risk_level": "low",
    },
    {
        "action_id": "act-02",
        "action_type": "lock_user",
        "target": FACTS["user"],
        "description": "Revoke active AD sessions and disable logins for jsmith.",
        "risk_level": "medium",
    },
    {
        "action_id": "act-03",
        "action_type": "isolate_host",
        "target": FACTS["db_server"],
        "description": "Restrict inbound queries to DB-Prod-09 pending forensics.",
        "risk_level": "medium",
    },
    {
        "action_id": "act-04",
        "action_type": "password_reset",
        "target": "all-affected-customers",
        "description": "Trigger a system-wide password reset for affected accounts.",
        "risk_level": "low",
    },
]

DOSSIER_SEVERITY = "critical"

# ── Canned narratives (fallback if an LLM is unavailable) ─────────────────────
# These match the public Band messages in PRD_Part1 §4.
FALLBACK_NARRATIVE: dict[str, str] = {
    "threat-detection-agent": (
        "Anomaly Detected: User jsmith@company.com logged in from IP "
        "185.112.144.12 (Romania) at 10:15 UTC. Last known location was Chicago, "
        "USA at 06:12 UTC. Please investigate."
    ),
    "log-analysis-agent": (
        "Investigation results: session executed `SELECT * FROM Customers` on "
        "DB-Prod-09. 4.2 GB transferred to external host 185.112.144.12. "
        "Suspicious file dump_pii.py left in C:\\Users\\jsmith\\AppData\\Local\\Temp. "
        "Please analyze this file."
    ),
    "malware-analysis-agent": (
        "Analysis of dump_pii.py: an exfiltration script disguised as a backup "
        "tool. Modifies registry keys to disable local audit logs and beacons to "
        "exfil-server-romania.com. Signature matches a Trojan framework. Please "
        "update incident severity."
    ),
    "risk-assessment-agent": (
        "Risk Profile Updated: Severity CRITICAL. Compromised asset DB-Prod-09 "
        "(active customer database) holding PII (Names, Emails, Hashed Passwords) "
        "for ~150,000 EU residents. GDPR scope confirmed. Action required immediately."
    ),
    "compliance-agent": (
        "Regulatory alert: confirmed PII breach under GDPR Article 33. 72-hour "
        "reporting clock started. Draft notification prepared: "
        "GDPR_Breach_Report_Incident_2026.pdf."
    ),
    "pr-agent": (
        "Draft communications completed: customer password-reset alert, internal "
        "executive briefing, and public press release. Recommended tone: "
        "transparent, reassuring, safety-first."
    ),
    "incident-commander": (
        "Synthesis complete. Dossier finalized. Recommendation: immediate account "
        "lockdown, IP blacklist, host isolation, and credential reset. Submitting "
        "to the Security Officer on the dashboard for approval."
    ),
}

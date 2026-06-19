// Types mirroring the incident artifact produced by scripts/simulate_incident.py
// (which in turn mirrors the SRS_Part2 §6 schemas).

export type Severity = "low" | "medium" | "high" | "critical";
export type ActionType = "block_ip" | "lock_user" | "isolate_host" | "password_reset";
export type RiskLevel = "low" | "medium" | "high";

export interface FeedEntry {
  seq: number;
  id?: string; // present on live (bridge) entries; used for dedupe/keys
  clock: string;
  from_agent: string;
  handle: string;
  llm: string | null;
  content: string;
  mentions: string[];
  message_type: string;
  is_dossier: boolean;
  payload: Record<string, unknown> | null;
}

export interface TimelineEntry {
  time: string;
  event: string;
  source: string;
}

export interface ComplianceFlags {
  regulation_active: string[];
  reporting_deadline_hours: number;
}

export interface Communications {
  customer_alert_draft: string;
  press_release_draft: string;
}

export interface ProposedAction {
  action_id: string;
  action_type: ActionType;
  target: string;
  description: string;
  risk_level: RiskLevel;
}

export interface Dossier {
  incident_id: string;
  severity: Severity;
  timeline: TimelineEntry[];
  compliance_flags: ComplianceFlags;
  communications: Communications;
  proposed_actions: ProposedAction[];
}

export interface ContextItem {
  label: string;
  value: string;
}

// One scenario's public bundle (from the bridge /scenarios or public/scenarios.json).
export interface ScenarioPublic {
  id: string;
  name: string;
  category: string;
  description: string;
  incident_id: string;
  room_title: string;
  threat_type: string;
  severity: Severity;
  context: ContextItem[];
  seed_summary: string;
  seed_event: Record<string, unknown>;
  detection: Record<string, unknown>;
  timeline: TimelineEntry[];
  compliance_flags: ComplianceFlags;
  communications: Communications;
  proposed_actions: ProposedAction[];
  dossier: Dossier;
  feed: FeedEntry[]; // deterministic offline feed (present in scenarios.json)
}

export interface Incident {
  incident_id: string;
  room_title: string;
  severity: Severity;
  generated_at: string;
  seed_event: Record<string, unknown>;
  feed: FeedEntry[];
  timeline: TimelineEntry[];
  compliance_flags: ComplianceFlags;
  communications: Communications;
  proposed_actions: ProposedAction[];
  dossier: Dossier | Record<string, never>;
}

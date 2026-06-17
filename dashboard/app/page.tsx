"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { FeedEntry, Incident } from "@/lib/types";

const AGENT_COLOR: Record<string, string> = {
  "threat-detection-agent": "var(--c-threat)",
  "log-analysis-agent": "var(--c-log)",
  "malware-analysis-agent": "var(--c-malware)",
  "risk-assessment-agent": "var(--c-risk)",
  "compliance-agent": "var(--c-compliance)",
  "pr-agent": "var(--c-pr)",
  "incident-commander": "var(--c-commander)",
  system: "var(--c-system)",
  officer: "var(--accent)",
};

type Tab = "timeline" | "customer" | "press" | "compliance" | "raw";

export default function Home() {
  const [incident, setIncident] = useState<Incident | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [revealed, setRevealed] = useState(0);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [approved, setApproved] = useState(false);
  const [tab, setTab] = useState<Tab>("customer");
  const [manual, setManual] = useState<FeedEntry[]>([]);
  const [draft, setDraft] = useState("");
  const feedEndRef = useRef<HTMLDivElement>(null);

  // Load the incident artifact produced by the agent backend.
  useEffect(() => {
    fetch("/incident.json", { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((data: Incident) => {
        setIncident(data);
        setSelected(new Set(data.proposed_actions.map((a) => a.action_id)));
      })
      .catch((e) => setError(String(e)));
  }, []);

  // Animate the collaboration feed to mirror real-time Band streaming.
  useEffect(() => {
    if (!incident) return;
    if (revealed >= incident.feed.length) return;
    const t = setTimeout(() => setRevealed((n) => n + 1), revealed === 0 ? 400 : 1100);
    return () => clearTimeout(t);
  }, [incident, revealed]);

  useEffect(() => {
    feedEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [revealed, manual]);

  const visibleFeed = useMemo(
    () => (incident ? incident.feed.slice(0, revealed) : []),
    [incident, revealed]
  );
  const streaming = incident ? revealed < incident.feed.length : false;

  async function approve() {
    if (!incident) return;
    const ids = [...selected];
    try {
      await fetch("/api/approve", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ incident_id: incident.incident_id, action_ids: ids }),
      });
    } catch {
      /* best-effort; demo still proceeds */
    }
    setApproved(true);
  }

  function sendManual() {
    if (!draft.trim() || !incident) return;
    setManual((m) => [
      ...m,
      {
        seq: 1000 + m.length,
        clock: "live",
        from_agent: "Security Officer",
        handle: "officer",
        llm: null,
        content: draft.trim(),
        mentions: [],
        message_type: "query",
        is_dossier: false,
        payload: null,
      },
    ]);
    setDraft("");
  }

  if (error)
    return (
      <div className="empty">
        Could not load incident data ({error}).<br />
        Run <code>./venv/bin/python scripts/simulate_incident.py</code> first, then refresh.
      </div>
    );
  if (!incident) return <div className="empty">Loading incident…</div>;

  const dossier = incident.dossier as Incident["dossier"] & {
    compliance_flags?: Incident["compliance_flags"];
  };
  const cf = incident.compliance_flags;
  const comms = incident.communications;
  const allFeed = [...visibleFeed, ...manual];

  return (
    <>
      <header className="topbar">
        <div className="brand">
          <h1>
            Threaten<span className="accent">x</span> // Active Incident Portal
          </h1>
          <span className="tagline">Detect. Decide. Defend.</span>
        </div>
        <div className="meta">
          <span>User: <b>admin</b></span>
          <span>Mesh: <b>Band.ai</b></span>
          <span>{new Date(incident.generated_at).toUTCString().slice(17, 25)} UTC</span>
        </div>
      </header>

      <div className="layout">
        {/* ── Incident sidebar ── */}
        <aside className="col sidebar">
          <h2>Incidents</h2>
          <div className="incident-item active">
            <div className="id">{incident.incident_id}</div>
            <div className="sub">
              <span className={`pill ${incident.severity}`}>{incident.severity}</span> PII breach
            </div>
          </div>
          <div className="incident-item">
            <div className="id">#2026-06-11-dns</div>
            <div className="sub"><span className="pill medium">medium</span> DNS tunneling</div>
          </div>
          <div className="incident-item">
            <div className="id">#2026-06-08-brute</div>
            <div className="sub"><span className="pill low">low</span> Brute force (blocked)</div>
          </div>
        </aside>

        {/* ── Main column ── */}
        <section className="col col-main">
          <div className="incident-header">
            <span className={`pill ${incident.severity}`}>{incident.severity}</span>
            <div>
              <div className="title">{incident.room_title}</div>
              <div className="desc">
                Geographic anomaly → PII data exfiltration ·{" "}
                {cf.regulation_active.join(", ")}{" "}
                <span className="deadline">{cf.reporting_deadline_hours}h reporting clock</span>
              </div>
            </div>
          </div>

          {/* System timeline */}
          <div className="panel">
            <h2>System Timeline</h2>
            <div className="timeline">
              {incident.timeline.map((t, i) => (
                <div className="tl-row" key={i}>
                  <span className="t">{t.time}</span> <span className="e">{t.event}</span>{" "}
                  <span className="s">— {t.source}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Live Band collaboration feed */}
          <div className="panel" style={{ flex: 1 }}>
            <h2>Band Real-Time Collaboration Feed {streaming && "· live"}</h2>
            <div className="feed">
              {allFeed.map((m) => (
                <Message key={`${m.handle}-${m.seq}`} m={m} />
              ))}
              {streaming && (
                <div className="typing">
                  agents collaborating<span className="dot">.</span>
                  <span className="dot">.</span><span className="dot">.</span>
                </div>
              )}
              <div ref={feedEndRef} />
            </div>
          </div>

          {/* Manual operator input (HITL) */}
          <div className="input-row">
            <input
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && sendManual()}
              placeholder="Message the room  (e.g. @LogAnalysisAgent any other accounts touched by this IP?)"
            />
            <button onClick={sendManual}>Send</button>
          </div>
        </section>

        {/* ── Right column: actions + dossier ── */}
        <aside className="col">
          <div className="panel">
            <h2>Proposed Actions · Requires Approval</h2>
            {incident.proposed_actions.map((a) => (
              <label className="action" key={a.action_id}>
                <input
                  type="checkbox"
                  checked={selected.has(a.action_id)}
                  disabled={approved}
                  onChange={(e) => {
                    setSelected((s) => {
                      const n = new Set(s);
                      e.target.checked ? n.add(a.action_id) : n.delete(a.action_id);
                      return n;
                    });
                  }}
                />
                <div className="meta">
                  <div className="name">
                    {labelFor(a.action_type)} <code>{a.target}</code>
                  </div>
                  <div className="d">{a.description}</div>
                </div>
                <span className={`risk ${a.risk_level}`}>{a.risk_level}</span>
              </label>
            ))}
            <button
              className={`btn ${approved ? "approved" : ""}`}
              disabled={approved || selected.size === 0}
              onClick={approve}
            >
              {approved ? "✓ Containment Executed" : "Approve Staged Actions"}
            </button>
            {approved && (
              <div className="banner ok">
                Executed {selected.size} containment action(s): firewall block, AD lockout,
                host isolation, and credential reset dispatched to local integrations.
              </div>
            )}
          </div>

          <div className="panel">
            <h2>Dossier &amp; Artifact Viewer</h2>
            <div className="tabs">
              <Tab id="customer" tab={tab} set={setTab}>Customer Email</Tab>
              <Tab id="press" tab={tab} set={setTab}>Press Release</Tab>
              <Tab id="compliance" tab={tab} set={setTab}>Compliance</Tab>
              <Tab id="raw" tab={tab} set={setTab}>Raw Dossier</Tab>
            </div>
            {tab === "customer" && <div className="doc">{comms.customer_alert_draft}</div>}
            {tab === "press" && <div className="doc">{comms.press_release_draft}</div>}
            {tab === "compliance" && (
              <div className="doc">
                <div className="kv"><span className="k">Regulation</span><span className="v">{cf.regulation_active.join(", ")}</span></div>
                <div className="kv"><span className="k">Reporting deadline</span><span className="v deadline">{cf.reporting_deadline_hours} hours</span></div>
                <div className="kv"><span className="k">Severity</span><span className="v">{incident.severity.toUpperCase()}</span></div>
                <div className="kv"><span className="k">Incident</span><span className="v">{incident.incident_id}</span></div>
              </div>
            )}
            {tab === "raw" && (
              <div className="doc">{JSON.stringify(incident.dossier, null, 2)}</div>
            )}
          </div>
        </aside>
      </div>
    </>
  );
}

function Message({ m }: { m: FeedEntry }) {
  const color = AGENT_COLOR[m.handle] ?? "var(--text)";
  const body = m.handle === "system" ? m.content.split("\n")[0] : m.content;
  return (
    <div className={`msg ${m.is_dossier ? "dossier" : ""}`} style={{ borderLeftColor: color }}>
      <div className="head">
        <span className="who" style={{ color }}>{m.from_agent}</span>
        {m.llm && <span className="llm">{m.llm}</span>}
        {m.clock && <span className="clock">{m.clock}</span>}
        {m.mentions.length > 0 && (
          <span className="arrow">→ @{m.mentions.join(", @")}</span>
        )}
      </div>
      <div className="body">{body}</div>
      {m.is_dossier && (
        <div className="body" style={{ marginTop: 6, fontWeight: 700, color: "var(--crit)" }}>
          *** Incident dossier staged for Human Officer approval ***
        </div>
      )}
    </div>
  );
}

function Tab({
  id, tab, set, children,
}: { id: Tab; tab: Tab; set: (t: Tab) => void; children: React.ReactNode }) {
  return (
    <span className={`tab ${tab === id ? "active" : ""}`} onClick={() => set(id)}>
      {children}
    </span>
  );
}

function labelFor(t: string): string {
  return (
    { block_ip: "Block IP", lock_user: "Revoke credentials", isolate_host: "Isolate host", password_reset: "Password reset" } as Record<string, string>
  )[t] ?? t;
}

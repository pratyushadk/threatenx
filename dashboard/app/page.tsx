"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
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

const BRIDGE_WS =
  process.env.NEXT_PUBLIC_BRIDGE_URL || "ws://localhost:8787/ws";

type Tab = "customer" | "press" | "compliance" | "raw";
type LiveStatus = "connecting" | "live" | "offline";

export default function Home() {
  const [incident, setIncident] = useState<Incident | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Static replay (fallback) reveal counter
  const [revealed, setRevealed] = useState(0);
  // Live feed streamed from the bridge WebSocket
  const [liveFeed, setLiveFeed] = useState<FeedEntry[]>([]);
  const [liveStatus, setLiveStatus] = useState<LiveStatus>("connecting");
  const [bridgeMode, setBridgeMode] = useState<string | null>(null);

  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [approved, setApproved] = useState(false);
  const [tab, setTab] = useState<Tab>("customer");
  const [manual, setManual] = useState<FeedEntry[]>([]);
  const [draft, setDraft] = useState("");
  const feedEndRef = useRef<HTMLDivElement>(null);
  const wsRef = useRef<WebSocket | null>(null);

  const live = liveStatus === "live";

  // Always load the static artifact (structured dossier/actions are deterministic).
  useEffect(() => {
    fetch("/incident.json", { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((data: Incident) => {
        setIncident(data);
        setSelected(new Set(data.proposed_actions.map((a) => a.action_id)));
      })
      .catch((e) => setError(String(e)));
  }, []);

  // Connect to the bridge WebSocket for the live mesh feed.
  useEffect(() => {
    let cancelled = false;
    let ws: WebSocket;
    try {
      ws = new WebSocket(BRIDGE_WS);
    } catch {
      setLiveStatus("offline");
      return;
    }
    wsRef.current = ws;
    ws.onopen = () => !cancelled && setLiveStatus("live");
    ws.onerror = () => !cancelled && setLiveStatus((s) => (s === "live" ? s : "offline"));
    ws.onclose = () => !cancelled && setLiveStatus((s) => (s === "live" ? "offline" : s));
    ws.onmessage = (ev) => {
      if (cancelled) return;
      let m: { type: string; feed?: FeedEntry[]; entry?: FeedEntry; mode?: string };
      try {
        m = JSON.parse(ev.data);
      } catch {
        return;
      }
      if (m.type === "snapshot") {
        setBridgeMode(m.mode ?? null);
        setLiveFeed(m.feed ?? []);
        setLiveStatus("live");
      } else if (m.type === "message" && m.entry) {
        setLiveFeed((prev) =>
          prev.some((e) => e.id === m.entry!.id) ? prev : [...prev, m.entry!]
        );
      }
    };
    return () => {
      cancelled = true;
      ws.close();
    };
  }, []);

  // Animate the static feed only when the live bridge is unavailable.
  useEffect(() => {
    if (!incident || live) return;
    if (revealed >= incident.feed.length) return;
    const t = setTimeout(() => setRevealed((n) => n + 1), revealed === 0 ? 400 : 1100);
    return () => clearTimeout(t);
  }, [incident, revealed, live]);

  useEffect(() => {
    feedEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [revealed, liveFeed, manual]);

  const staticFeed = useMemo(
    () => (incident ? incident.feed.slice(0, revealed) : []),
    [incident, revealed]
  );

  const baseFeed = live ? liveFeed : staticFeed;
  const streaming = live
    ? true
    : incident
    ? revealed < incident.feed.length
    : false;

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
      /* best-effort */
    }
    setApproved(true);
  }

  const sendManual = useCallback(() => {
    const text = draft.trim();
    if (!text) return;
    const ws = wsRef.current;
    if (live && ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "message", content: text }));
    } else {
      setManual((m) => [
        ...m,
        {
          seq: 1000 + m.length, id: `local-${m.length}`, clock: "live",
          from_agent: "Security Officer", handle: "officer", llm: null,
          content: text, mentions: [], message_type: "query",
          is_dossier: false, payload: null,
        },
      ]);
    }
    setDraft("");
  }, [draft, live]);

  if (error)
    return (
      <div className="empty">
        Could not load incident data ({error}).<br />
        Run <code>./venv/bin/python scripts/simulate_incident.py</code> first, then refresh.
      </div>
    );
  if (!incident) return <div className="empty">Loading incident…</div>;

  const cf = incident.compliance_flags;
  const comms = incident.communications;
  // In live mode, show streamed messages + local manual; in fallback, static + manual.
  const allFeed = live ? [...liveFeed, ...manual] : [...staticFeed, ...manual];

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
          <ConnBadge status={liveStatus} mode={bridgeMode} />
          <span>User: <b>admin</b></span>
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
            <h2>
              Band Real-Time Collaboration Feed{" "}
              {live ? "· streaming from Band mesh" : streaming ? "· replay" : ""}
            </h2>
            <div className="feed">
              {allFeed.length === 0 && live && (
                <div className="typing">
                  waiting for agents to join the room
                  <span className="dot">.</span><span className="dot">.</span><span className="dot">.</span>
                </div>
              )}
              {allFeed.map((m) => (
                <Message key={`${m.handle}-${m.id ?? m.seq}`} m={m} />
              ))}
              {streaming && allFeed.length > 0 && (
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
              placeholder="Message the room  (e.g. @Log Analysis Agent any other accounts touched by this IP?)"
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
              <TabBtn id="customer" tab={tab} set={setTab}>Customer Email</TabBtn>
              <TabBtn id="press" tab={tab} set={setTab}>Press Release</TabBtn>
              <TabBtn id="compliance" tab={tab} set={setTab}>Compliance</TabBtn>
              <TabBtn id="raw" tab={tab} set={setTab}>Raw Dossier</TabBtn>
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

function ConnBadge({ status, mode }: { status: LiveStatus; mode: string | null }) {
  const label =
    status === "live"
      ? mode === "replay"
        ? "REPLAY (bridge)"
        : "LIVE · Band mesh"
      : status === "connecting"
      ? "connecting…"
      : "offline (static)";
  return <span className={`conn ${status}`}>● {label}</span>;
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

function TabBtn({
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

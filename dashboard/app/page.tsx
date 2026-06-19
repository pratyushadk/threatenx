"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Dossier, FeedEntry, ScenarioPublic } from "@/lib/types";

// ── Per-agent presentation metadata (color + avatar initials) ──────────────
const AGENT_META: Record<string, { color: string; label: string }> = {
  "threat-detection-agent": { color: "var(--c-threat)", label: "TD" },
  "log-analysis-agent": { color: "var(--c-log)", label: "LA" },
  "malware-analysis-agent": { color: "var(--c-malware)", label: "MW" },
  "risk-assessment-agent": { color: "var(--c-risk)", label: "RA" },
  "compliance-agent": { color: "var(--c-compliance)", label: "CO" },
  "pr-agent": { color: "var(--c-pr)", label: "PR" },
  "incident-commander": { color: "var(--c-commander)", label: "IC" },
  system: { color: "var(--c-system)", label: "EDR" },
  officer: { color: "var(--accent)", label: "SO" },
};

const ACTION_ICON: Record<string, string> = {
  block_ip: "⛔", lock_user: "🔒", isolate_host: "🧯", password_reset: "🔑",
  revoke_key: "🗝️", terminate_instances: "💥", quarantine_file: "🦠",
};
const ACTION_LABEL: Record<string, string> = {
  block_ip: "Block IP", lock_user: "Revoke credentials", isolate_host: "Isolate host",
  password_reset: "Password reset", revoke_key: "Revoke IAM key",
  terminate_instances: "Terminate instances", quarantine_file: "Quarantine file",
};

const BRIDGE_WS = process.env.NEXT_PUBLIC_BRIDGE_URL || "ws://localhost:8787/ws";
const httpBase = BRIDGE_WS.replace(/^ws/, "http").replace(/\/ws$/, "");

type Phase = "idle" | "running" | "done";
type Conn = "connecting" | "live" | "offline";
type Tab = "customer" | "press" | "compliance" | "raw";

export default function Home() {
  const [scenarios, setScenarios] = useState<ScenarioPublic[]>([]);
  const [activeId, setActiveId] = useState<string>("");
  const [phase, setPhase] = useState<Phase>("idle");
  const [feed, setFeed] = useState<FeedEntry[]>([]);
  const [dossier, setDossier] = useState<Dossier | null>(null);
  const [conn, setConn] = useState<Conn>("connecting");
  const [bridgeMode, setBridgeMode] = useState<string | null>(null);

  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [approved, setApproved] = useState(false);
  const [tab, setTab] = useState<Tab>("customer");
  const [draft, setDraft] = useState("");

  const wsRef = useRef<WebSocket | null>(null);
  const feedEndRef = useRef<HTMLDivElement>(null);
  const timersRef = useRef<ReturnType<typeof setTimeout>[]>([]);

  const active = useMemo(
    () => scenarios.find((s) => s.id === activeId) ?? null,
    [scenarios, activeId]
  );
  const connected = conn === "live";

  // Load scenarios (prefer the live bridge, fall back to the bundled file).
  useEffect(() => {
    const apply = (data: ScenarioPublic[]) => {
      setScenarios(data);
      setActiveId((cur) => cur || data[0]?.id || "");
    };
    fetch(`${httpBase}/scenarios`, { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then(apply)
      .catch(() =>
        fetch("/scenarios.json", { cache: "no-store" })
          .then((r) => r.json())
          .then(apply)
          .catch(() => undefined)
      );
  }, []);

  // Live WebSocket to the bridge.
  useEffect(() => {
    let cancelled = false;
    let ws: WebSocket;
    try {
      ws = new WebSocket(BRIDGE_WS);
    } catch {
      setConn("offline");
      return;
    }
    wsRef.current = ws;
    ws.onopen = () => !cancelled && setConn("live");
    ws.onerror = () => !cancelled && setConn((c) => (c === "live" ? c : "offline"));
    ws.onclose = () => !cancelled && setConn("offline");
    ws.onmessage = (ev) => {
      if (cancelled) return;
      let m: any;
      try { m = JSON.parse(ev.data); } catch { return; }
      if (m.type === "snapshot") {
        setBridgeMode(m.mode ?? null);
        setConn("live");
        if (m.active_scenario) setActiveId((cur) => cur || m.active_scenario);
        if (m.feed?.length) {
          setFeed(m.feed);
          setPhase(m.dossier ? "done" : "running");
          if (m.dossier) setDossier(m.dossier);
        }
      } else if (m.type === "reset") {
        clearTimers();
        setActiveId(m.scenario_id);
        setFeed([]); setDossier(null); setApproved(false); setPhase("running");
      } else if (m.type === "message" && m.entry) {
        setFeed((prev) => (prev.some((e) => e.id === m.entry.id) ? prev : [...prev, m.entry]));
      } else if (m.type === "dossier" && m.dossier) {
        setDossier(m.dossier);
        setSelected(new Set(m.dossier.proposed_actions.map((a: any) => a.action_id)));
        setPhase("done");
      }
    };
    return () => { cancelled = true; ws.close(); };
  }, []);

  useEffect(() => {
    feedEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [feed]);

  function clearTimers() {
    timersRef.current.forEach(clearTimeout);
    timersRef.current = [];
  }

  function selectScenario(id: string) {
    clearTimers();
    setActiveId(id);
    setPhase("idle"); setFeed([]); setDossier(null); setApproved(false);
    const s = scenarios.find((x) => x.id === id);
    if (s) setSelected(new Set(s.proposed_actions.map((a) => a.action_id)));
  }

  function offlineReplay(scenario: ScenarioPublic) {
    clearTimers();
    scenario.feed.forEach((entry, i) => {
      const t = setTimeout(() => {
        setFeed((prev) => [...prev, entry]);
        if (entry.is_dossier) {
          setDossier(scenario.dossier);
          setSelected(new Set(scenario.dossier.proposed_actions.map((a) => a.action_id)));
          setPhase("done");
        }
      }, 500 + i * 1100);
      timersRef.current.push(t);
    });
  }

  async function triggerIncident() {
    if (!active) return;
    clearTimers();
    setFeed([]); setDossier(null); setApproved(false); setPhase("running");
    if (connected) {
      try {
        await fetch(`${httpBase}/api/trigger`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ scenario_id: active.id }),
        });
        return; // WS will stream reset + messages + dossier
      } catch { /* fall through to offline */ }
    }
    offlineReplay(active);
  }

  async function approve() {
    if (!active) return;
    try {
      await fetch("/api/approve", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ incident_id: active.incident_id, action_ids: [...selected] }),
      });
    } catch { /* best-effort */ }
    setApproved(true);
  }

  const sendManual = useCallback(() => {
    const text = draft.trim();
    if (!text) return;
    const ws = wsRef.current;
    if (connected && ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "message", content: text }));
    } else {
      setFeed((prev) => [...prev, {
        seq: 9000 + prev.length, id: `op-${prev.length}`, clock: "now",
        from_agent: "Security Officer", handle: "officer", llm: null,
        content: text, mentions: [], message_type: "query", is_dossier: false, payload: null,
      }]);
    }
    setDraft("");
  }, [draft, connected]);

  if (!active) return <div className="empty">Loading scenarios…</div>;

  const cf = dossier?.compliance_flags ?? active.compliance_flags;
  const comms = dossier?.communications ?? active.communications;
  const actions = dossier?.proposed_actions ?? [];
  const timeline = dossier?.timeline ?? active.timeline;
  const regulation = cf.regulation_active.join(", ") || "None";

  return (
    <>
      <header className="topbar">
        <div className="brand">
          <h1>Threaten<span className="accent">x</span> // Active Incident Portal</h1>
          <span className="tagline">Detect. Decide. Defend.</span>
        </div>
        <div className="meta">
          <span className={`conn ${conn}`}>● {connBadge(conn, bridgeMode)}</span>
          <span>User: <b>admin</b></span>
        </div>
      </header>

      <div className="layout">
        {/* ── Scenario selector ── */}
        <aside className="col sidebar">
          <h2>Incident Scenarios</h2>
          {scenarios.map((s) => {
            const isActive = s.id === activeId;
            const ran = isActive && phase === "done";
            return (
              <div key={s.id} className={`scn-card ${isActive ? "active" : ""}`}
                   onClick={() => selectScenario(s.id)}>
                <div className="cat">{s.category}</div>
                <div className="nm">{s.name}</div>
                <div className="row">
                  <span className={`pill ${s.severity}`}>{s.severity}</span>
                  <span className={`status ${ran ? "done" : ""}`}>
                    {ran ? "✓ resolved" : isActive && phase === "running" ? "running…" : "ready"}
                  </span>
                </div>
              </div>
            );
          })}
        </aside>

        {/* ── Main column ── */}
        <section className="col col-main">
          <div className="incident-header">
            <span className={`pill ${active.severity}`}>{active.severity}</span>
            <div>
              <div className="title">{active.name}</div>
              <div className="desc">{active.room_title} · {active.category}</div>
            </div>
          </div>

          {phase === "idle" ? (
            <div className="context">
              <div className="lead">{active.description}</div>

              <h3>Seeded Facts</h3>
              <div className="facts-grid">
                {active.context.map((c, i) => (
                  <div className="fact" key={i}>
                    <div className="l">{c.label}</div>
                    <div className="v">{c.value}</div>
                  </div>
                ))}
              </div>

              <h3>Initial EDR Alert (raw telemetry)</h3>
              <div className="json-block">{JSON.stringify(active.seed_event, null, 2)}</div>

              <div className="trigger-bar">
                <button className="btn-trigger" onClick={triggerIncident}>
                  ▶ Trigger Incident Response
                </button>
                <span className="trigger-hint">
                  {connected
                    ? `Spins up 7 agents over the ${bridgeMode === "live" ? "live Band mesh" : "agent mesh"} and streams the response live.`
                    : "Bridge offline — will replay the seeded response. Start dashboard_bridge.py for the live run."}
                </span>
              </div>
            </div>
          ) : (
            <>
              <div className="panel">
                <h2>System Timeline</h2>
                <div className="timeline">
                  {timeline.map((t, i) => (
                    <div className="tl-row" key={i}>
                      <span className="t">{t.time}</span> <span className="e">{t.event}</span>{" "}
                      <span className="s">— {t.source}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="panel" style={{ flex: 1 }}>
                <h2>
                  Band Real-Time Collaboration Feed{" "}
                  {phase === "running" ? "· streaming" : "· complete"}
                </h2>
                <div className="feed">
                  {feed.map((m) => <Message key={`${m.handle}-${m.id ?? m.seq}`} m={m} />)}
                  {phase === "running" && (
                    <div className="typing">
                      agents collaborating<span className="dot">.</span>
                      <span className="dot">.</span><span className="dot">.</span>
                    </div>
                  )}
                  <div ref={feedEndRef} />
                </div>
              </div>

              <div className="input-row">
                <input value={draft} onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && sendManual()}
                  placeholder="Message the room  (e.g. @Log Analysis Agent any other accounts touched?)" />
                <button onClick={sendManual}>Send</button>
              </div>
            </>
          )}
        </section>

        {/* ── Right column: summary + action center + dossier ── */}
        <aside className="col">
          <div className="panel">
            <h2>Incident Summary</h2>
            <div className="summary-row">
              <div className="stat">
                <div className="l">Severity</div>
                <div className="v" style={{ color: sevColor(active.severity) }}>
                  {active.severity.toUpperCase()}
                </div>
              </div>
              <div className="stat">
                <div className="l">Regulation</div>
                <div className="v" style={{ fontSize: 13 }}>{regulation}</div>
              </div>
              <div className="stat">
                <div className="l">Deadline</div>
                <div className="v deadline" style={{ fontSize: 13 }}>
                  {cf.reporting_deadline_hours > 0 ? `${cf.reporting_deadline_hours}h` : "—"}
                </div>
              </div>
            </div>
          </div>

          <div className="panel">
            <h2>Proposed Actions · Requires Approval</h2>
            {!dossier ? (
              <div className="placeholder">
                {phase === "running"
                  ? "Incident Commander is synthesizing the containment playbook…"
                  : "Trigger the incident response to generate the containment playbook."}
              </div>
            ) : (
              <>
                {actions.map((a) => (
                  <label className="action" key={a.action_id}>
                    <input type="checkbox" checked={selected.has(a.action_id)} disabled={approved}
                      onChange={(e) => setSelected((s) => {
                        const n = new Set(s);
                        e.target.checked ? n.add(a.action_id) : n.delete(a.action_id);
                        return n;
                      })} />
                    <div className="meta">
                      <div className="actype">
                        <span className="ico">{ACTION_ICON[a.action_type] ?? "•"}</span>
                        {ACTION_LABEL[a.action_type] ?? a.action_type}
                      </div>
                      <div className="name" style={{ marginTop: 3 }}><code>{a.target}</code></div>
                      <div className="d">{a.description}</div>
                    </div>
                    <span className={`risk ${a.risk_level}`}>{a.risk_level}</span>
                  </label>
                ))}
                <button className={`btn ${approved ? "approved" : ""}`}
                  disabled={approved || selected.size === 0} onClick={approve}>
                  {approved ? "✓ Containment Executed" : `Approve ${selected.size} Action${selected.size === 1 ? "" : "s"}`}
                </button>
                {approved && (
                  <div className="banner ok">
                    Executed {selected.size} containment action(s) — dispatched to local integrations.
                  </div>
                )}
              </>
            )}
          </div>

          {dossier && (
            <div className="panel">
              <h2>Dossier &amp; Artifact Viewer</h2>
              <div className="tabs">
                <TabBtn id="customer" tab={tab} set={setTab}>Customer</TabBtn>
                <TabBtn id="press" tab={tab} set={setTab}>Press</TabBtn>
                <TabBtn id="compliance" tab={tab} set={setTab}>Compliance</TabBtn>
                <TabBtn id="raw" tab={tab} set={setTab}>Raw</TabBtn>
              </div>
              {tab === "customer" && <div className="doc">{comms.customer_alert_draft}</div>}
              {tab === "press" && <div className="doc">{comms.press_release_draft}</div>}
              {tab === "compliance" && (
                <div className="doc">
                  <div className="kv"><span className="k">Regulation</span><span className="v">{regulation}</span></div>
                  <div className="kv"><span className="k">Reporting deadline</span><span className="v deadline">{cf.reporting_deadline_hours > 0 ? `${cf.reporting_deadline_hours} hours` : "Not reportable"}</span></div>
                  <div className="kv"><span className="k">Severity</span><span className="v">{active.severity.toUpperCase()}</span></div>
                  <div className="kv"><span className="k">Incident</span><span className="v">{active.incident_id}</span></div>
                </div>
              )}
              {tab === "raw" && <div className="doc">{JSON.stringify(dossier, null, 2)}</div>}
            </div>
          )}
        </aside>
      </div>
    </>
  );
}

function Message({ m }: { m: FeedEntry }) {
  const meta = AGENT_META[m.handle] ?? { color: "var(--text)", label: "??" };
  return (
    <div className={`msg ${m.is_dossier ? "dossier" : ""}`} style={{ borderLeftColor: meta.color }}>
      <div className="head">
        <span className="avatar" style={{ background: meta.color }}>{meta.label}</span>
        <span className="who" style={{ color: meta.color }}>{m.from_agent}</span>
        {m.llm && <span className="llm">{m.llm}</span>}
        {m.clock && <span className="clock">{m.clock}</span>}
        {m.mentions.length > 0 && <span className="arrow">→ @{m.mentions.join(", @")}</span>}
      </div>
      <div className="body">{m.content}</div>
      {m.is_dossier && (
        <div className="body" style={{ marginTop: 6, fontWeight: 700, color: "var(--crit)" }}>
          *** Incident dossier staged for Human Officer approval ***
        </div>
      )}
    </div>
  );
}

function TabBtn({ id, tab, set, children }:
  { id: Tab; tab: Tab; set: (t: Tab) => void; children: React.ReactNode }) {
  return (
    <span className={`tab ${tab === id ? "active" : ""}`} onClick={() => set(id)}>{children}</span>
  );
}

function connBadge(conn: Conn, mode: string | null): string {
  if (conn === "live") return mode === "live" ? "LIVE · Band mesh" : "LIVE · agent mesh";
  if (conn === "connecting") return "connecting…";
  return "offline (replay)";
}

function sevColor(sev: string): string {
  return { critical: "var(--crit)", high: "var(--warn)", medium: "var(--accent)", low: "var(--ok)" }[sev] ?? "var(--text)";
}

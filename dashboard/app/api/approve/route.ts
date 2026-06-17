import { NextResponse } from "next/server";

// HITL containment endpoint (PRD_Part2 §2.2 "Action Execution").
// In production this would call out to firewall/EDR/AD integrations to execute
// the approved containment actions. For the MVP demo it acknowledges the
// approval and echoes what would be dispatched.
export async function POST(req: Request) {
  let body: { incident_id?: string; action_ids?: string[] } = {};
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ ok: false, error: "invalid JSON" }, { status: 400 });
  }
  const actionIds = body.action_ids ?? [];
  return NextResponse.json({
    ok: true,
    incident_id: body.incident_id ?? null,
    executed: actionIds,
    message: `Dispatched ${actionIds.length} containment action(s) to local integrations.`,
    executed_at: new Date().toISOString(),
  });
}

/**
 * Pure selectors over the SSE event stream of one investigation.
 *
 * The backend streams: agent_start, agent_message, tool_call, tool_blocked,
 * tool_result, round_complete, report_ready and error. Everything the UI
 * shows while a run is in progress is derived from that list here, so the
 * components stay presentational.
 */
import { AGENT_ORDER } from "./agents";

/** AgentMessage payloads grouped by agent role, in arrival order. */
export function messagesByRole(events) {
  const out = Object.fromEntries(AGENT_ORDER.map((r) => [r, []]));
  for (const e of events) {
    if (e.type === "agent_message" && out[e.payload.role]) out[e.payload.role].push(e.payload);
  }
  return out;
}

/** "idle" | "thinking" | "done" per agent role. */
export function agentStates(events, running) {
  const state = Object.fromEntries(AGENT_ORDER.map((r) => [r, "idle"]));
  let activeRole = null;
  for (const e of events) {
    if (e.type === "agent_start") {
      activeRole = e.payload.role;
      if (state[activeRole] !== "done") state[activeRole] = "thinking";
    } else if (e.type === "agent_message" && e.payload.role) {
      state[e.payload.role] = "done";
      activeRole = null;
    }
  }
  if (running && activeRole) state[activeRole] = "thinking";
  return state;
}

/** Tool calls inspected by the gateway so far, and how many it blocked. */
export function gatewayCounts(events) {
  let total = 0;
  let blocked = 0;
  for (const e of events) {
    if (e.type === "tool_call") total += 1;
    if (e.type === "tool_blocked") {
      total += 1;
      blocked += 1;
    }
  }
  return { total, blocked };
}

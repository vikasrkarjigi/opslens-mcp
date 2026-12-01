import { Database, Activity, Lightbulb, ShieldAlert, FileText } from "lucide-react";

// Per-agent visual identity. `accent` is the icon foreground colour (used on
// the soft `iconBg`); `ring` is the focused-card ring; `bar` is the active
// confidence bar; `border` is the left-edge accent on gateway audit rows.
export const AGENT_META = {
  data_agent: {
    label: "Data Agent",
    blurb: "Reads sensors, specs and maintenance logs verbatim.",
    Icon: Database,
    accent: "text-sky-700",
    iconBg: "bg-sky-100",
    ring: "ring-sky-300/60",
    bar: "bg-sky-500",
    border: "before:bg-sky-500",
  },
  pattern_agent: {
    label: "Pattern Agent",
    blurb: "Compares anomalies against the fleet incident history.",
    Icon: Activity,
    accent: "text-emerald-700",
    iconBg: "bg-emerald-100",
    ring: "ring-emerald-300/60",
    bar: "bg-emerald-500",
    border: "before:bg-emerald-500",
  },
  hypothesis_agent: {
    label: "Hypothesis Agent",
    blurb: "Proposes 2 to 3 root causes with explicit likelihoods.",
    Icon: Lightbulb,
    accent: "text-amber-700",
    iconBg: "bg-amber-100",
    ring: "ring-amber-300/60",
    bar: "bg-amber-500",
    border: "before:bg-amber-500",
  },
  safety_critic: {
    label: "Safety Critic",
    blurb: "Veto authority. Cannot be overridden by other agents.",
    Icon: ShieldAlert,
    accent: "text-rose-700",
    iconBg: "bg-rose-100",
    ring: "ring-rose-300/60",
    bar: "bg-rose-500",
    border: "before:bg-rose-500",
  },
  synthesis_agent: {
    label: "Synthesis Agent",
    blurb: "Writes the final RCA report and lists known unknowns.",
    Icon: FileText,
    accent: "text-indigo-700",
    iconBg: "bg-indigo-100",
    ring: "ring-indigo-300/60",
    bar: "bg-indigo-500",
    border: "before:bg-indigo-500",
  },
};

export const AGENT_ORDER = [
  "data_agent",
  "pattern_agent",
  "hypothesis_agent",
  "safety_critic",
  "synthesis_agent",
];

// What each agent contributes to the investigation, shown on the Agents tab.
export const AGENT_ROLE_DETAIL = {
  data_agent: "Pulls 72 hours of sensor history, nameplate specs and the maintenance log, and reports deltas against baseline. It never speculates about causes.",
  pattern_agent: "Runs design-limit diagnostics and searches the fleet incident history for the closest analogues to the current symptom.",
  hypothesis_agent: "Turns the evidence into 2 to 3 ranked root causes, each with a likelihood and the evidence behind it. Re-runs in round 2 to challenge round 1.",
  safety_critic: "Applies the deterministic safety decision tree, cites the governing SOPs and sets the restart verdict. Its veto cannot be overridden.",
  synthesis_agent: "Writes the final report and known unknowns, and drafts the CAPA and parts requisition only when the Safety Critic permits.",
};

/** First meaningful line of an agent's latest message, for summary cards. */
export function agentHeadline(messages) {
  const last = messages?.[messages.length - 1];
  if (!last?.content) return null;
  const line = last.content
    .split("\n")
    .map((l) => l.replace(/^[\s\-*•]+/, "").trim())
    .find((l) => l && !l.endsWith(":"));
  return line || last.content.split("\n")[0];
}

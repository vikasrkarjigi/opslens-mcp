"use client";

import clsx from "clsx";
import {
  ArrowRight,
  CheckCircle2,
  Clock3,
  Gauge,
  Loader2,
  Radar,
  ShieldCheck,
  ShieldOff,
  ListChecks,
  Workflow,
  Users,
  Shield,
} from "lucide-react";
import SafetyBanner from "./SafetyBanner";
import RCAReport from "./RCAReport";
import { Card, CardBody } from "./ui/Card";
import { AGENT_META, AGENT_ORDER, agentHeadline } from "@/lib/agents";

export default function OverviewTab({
  running,
  report,
  agentState,
  messagesByRole,
  totalCalls,
  blockedCount,
  safetyStatus,
  onOpenAgent,
  onOpenTab,
}) {
  if (!running && !report) return <EmptyState />;

  return (
    <div className="space-y-5">
      <SafetyBanner status={safetyStatus} blocked={blockedCount} totalCalls={totalCalls} verdict={report?.safety} />

      {running && !report && (
        <LivePipeline agentState={agentState} messagesByRole={messagesByRole} onOpenAgent={onOpenAgent} />
      )}

      {report && (
        <>
          <KpiRow report={report} totalCalls={totalCalls} blockedCount={blockedCount} />
          <ExploreStrip
            report={report}
            messagesByRole={messagesByRole}
            totalCalls={totalCalls}
            blockedCount={blockedCount}
            onOpenAgent={onOpenAgent}
            onOpenTab={onOpenTab}
          />
          <RCAReport report={report} />
        </>
      )}
    </div>
  );
}

function EmptyState() {
  const steps = [
    {
      Icon: ListChecks,
      title: "Choose or report an incident",
      body: "Pick an open incident from the queue, or file a new report against any asset. Edit the operator notes as needed.",
    },
    {
      Icon: Users,
      title: "Five agents investigate",
      body: "Data, Pattern, Hypothesis, Safety Critic and Synthesis agents debate over two rounds, pulling evidence through MCP tools.",
    },
    {
      Icon: Shield,
      title: "Every action is gated",
      body: "A deterministic Safety Gateway allow lists, caps and audits every tool call. The Safety Critic's veto cannot be overridden.",
    },
  ];
  return (
    <Card className="overflow-hidden">
      <div className="bg-gradient-to-br from-indigo-600 via-indigo-600 to-violet-700 px-8 py-9 text-white">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-widest text-indigo-200">
          <Radar size={14} /> Ready to investigate
        </div>
        <h2 className="mt-2 text-2xl font-bold tracking-tight">Find the root cause. Know if it is safe to restart.</h2>
        <p className="mt-2 max-w-2xl text-sm text-indigo-100 leading-relaxed">
          OpsLens cross checks sensor history, maintenance records, fleet incidents, equipment specs and SOPs in
          seconds, then hands the engineer a verdict, a ranked root cause, a sign-off checklist and draft follow-up
          work. Select an incident on the left and press <span className="font-semibold text-white">Run investigation</span>.
        </p>
      </div>
      <CardBody className="grid gap-4 md:grid-cols-3">
        {steps.map(({ Icon, title, body }, i) => (
          <div key={title} className="rounded-xl border border-border bg-slate-50/60 p-4">
            <div className="flex items-center gap-2">
              <span className="flex h-6 w-6 items-center justify-center rounded-full bg-indigo-100 text-[11px] font-bold text-indigo-700">
                {i + 1}
              </span>
              <Icon size={15} className="text-indigo-600" />
            </div>
            <div className="mt-2 text-sm font-semibold text-ink">{title}</div>
            <div className="mt-1 text-xs text-muted leading-relaxed">{body}</div>
          </div>
        ))}
      </CardBody>
    </Card>
  );
}

function LivePipeline({ agentState, messagesByRole, onOpenAgent }) {
  return (
    <Card>
      <CardBody>
        <div className="mb-4 flex items-center justify-between">
          <div className="text-sm font-bold text-ink">Investigation in progress</div>
          <div className="text-xs text-muted">The report opens here as soon as the Synthesis Agent finishes.</div>
        </div>
        <ol className="grid gap-3 sm:grid-cols-5">
          {AGENT_ORDER.map((role) => {
            const { Icon, label, accent, iconBg } = AGENT_META[role];
            const state = agentState[role];
            return (
              <li key={role}>
                <button
                  onClick={() => onOpenAgent(role)}
                  className={clsx(
                    "w-full rounded-xl border p-3 text-left transition-all",
                    state === "thinking" && "border-amber-300 bg-amber-50 shadow-glow",
                    state === "done" && "border-emerald-200 bg-emerald-50/60",
                    state === "idle" && "border-border bg-white opacity-70"
                  )}
                >
                  <div className="flex items-center justify-between">
                    <div className={clsx("rounded-lg p-1.5", iconBg, accent)}>
                      <Icon size={14} />
                    </div>
                    {state === "thinking" && <Loader2 size={14} className="animate-spin text-amber-600" />}
                    {state === "done" && <CheckCircle2 size={14} className="text-emerald-600" />}
                  </div>
                  <div className="mt-2 text-xs font-semibold text-ink">{label}</div>
                  <div className="mt-0.5 text-[11px] text-muted">
                    {state === "thinking" ? "Reasoning…" : state === "done" ? `${messagesByRole[role].length} update(s)` : "Waiting"}
                  </div>
                </button>
              </li>
            );
          })}
        </ol>
      </CardBody>
    </Card>
  );
}

function KpiRow({ report, totalCalls, blockedCount }) {
  const conf = Math.round(report.confidence * 100);
  const seconds = (new Date(report.completed_at) - new Date(report.started_at)) / 1000;
  const kpis = [
    { Icon: Gauge, label: "Confidence", value: `${conf}%`, tone: conf >= 70 ? "text-emerald-700" : conf >= 50 ? "text-amber-700" : "text-rose-700" },
    { Icon: ShieldCheck, label: "Tool calls audited", value: totalCalls, tone: "text-ink" },
    { Icon: ShieldOff, label: "Blocked by gateway", value: blockedCount, tone: blockedCount ? "text-rose-700" : "text-ink" },
    { Icon: Clock3, label: "Time to report", value: seconds < 1 ? `${Math.round(seconds * 1000)} ms` : `${seconds.toFixed(1)} s`, tone: "text-ink" },
  ];
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
      {kpis.map(({ Icon, label, value, tone }) => (
        <Card key={label} className="px-4 py-3.5">
          <div className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-muted">
            <Icon size={12} /> {label}
          </div>
          <div className={clsx("mt-1.5 text-2xl font-bold tabular-nums", tone)}>{value}</div>
        </Card>
      ))}
    </div>
  );
}

function ExploreStrip({ messagesByRole, totalCalls, blockedCount, onOpenAgent, onOpenTab }) {
  return (
    <Card>
      <CardBody className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <div className="text-sm font-bold text-ink">Explore the investigation</div>
            <div className="text-xs text-muted">
              The report below is the conclusion. Open any agent to see the evidence and reasoning behind it.
            </div>
          </div>
        </div>
        <div className="grid gap-2.5 sm:grid-cols-2 xl:grid-cols-5">
          {AGENT_ORDER.map((role) => {
            const { Icon, label, accent, iconBg, border } = AGENT_META[role];
            return (
              <button
                key={role}
                onClick={() => onOpenAgent(role)}
                className={clsx(
                  "group relative overflow-hidden rounded-xl border border-border bg-white p-3 pl-4 text-left transition-all hover:border-indigo-200 hover:shadow-cardHover",
                  "before:absolute before:left-0 before:top-0 before:h-full before:w-[3px]",
                  border
                )}
              >
                <div className="flex items-center gap-2">
                  <div className={clsx("rounded-lg p-1.5", iconBg, accent)}>
                    <Icon size={13} />
                  </div>
                  <span className="text-xs font-semibold text-ink">{label}</span>
                </div>
                <div className="mt-2 line-clamp-2 text-[11px] leading-snug text-muted">
                  {agentHeadline(messagesByRole[role]) || "No output"}
                </div>
                <div className="mt-2 inline-flex items-center gap-1 text-[11px] font-semibold text-indigo-600 group-hover:gap-1.5 transition-all">
                  View reasoning <ArrowRight size={11} />
                </div>
              </button>
            );
          })}
        </div>
        <div className="grid gap-2.5 sm:grid-cols-2">
          <TabLink
            Icon={Shield}
            title="Safety Gateway audit"
            body={`${totalCalls} tool calls inspected, ${blockedCount} blocked. See every argument, decision and payload.`}
            onClick={() => onOpenTab("gateway")}
          />
          <TabLink
            Icon={Workflow}
            title="Run details"
            body="Timeline, reasoning engine, LLM usage and cost, and report export."
            onClick={() => onOpenTab("run")}
          />
        </div>
      </CardBody>
    </Card>
  );
}

function TabLink({ Icon, title, body, onClick }) {
  return (
    <button
      onClick={onClick}
      className="group flex items-center gap-3 rounded-xl border border-border bg-slate-50/60 p-3 text-left transition-all hover:border-indigo-200 hover:bg-indigo-50/40"
    >
      <div className="rounded-lg bg-indigo-100 p-2 text-indigo-700">
        <Icon size={15} />
      </div>
      <div className="min-w-0 flex-1">
        <div className="text-xs font-semibold text-ink">{title}</div>
        <div className="text-[11px] text-muted">{body}</div>
      </div>
      <ArrowRight size={14} className="text-indigo-500 transition-transform group-hover:translate-x-0.5" />
    </button>
  );
}

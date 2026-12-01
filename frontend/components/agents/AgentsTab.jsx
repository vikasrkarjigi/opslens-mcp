"use client";

import clsx from "clsx";
import { ArrowLeft, ArrowRight, CheckCircle2, Loader2, Shield } from "lucide-react";
import AgentPanel from "./AgentPanel";
import { Card, CardBody } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { AGENT_META, AGENT_ORDER, AGENT_ROLE_DETAIL } from "@/lib/agents";

/**
 * One agent at a time: a stepper on the left in pipeline order, the
 * selected agent's reasoning on the right, with previous / next navigation.
 */
export default function AgentsTab({ selected, onSelect, agentState, messagesByRole, onOpenGateway }) {
  const idx = AGENT_ORDER.indexOf(selected);
  const prev = AGENT_ORDER[idx - 1];
  const next = AGENT_ORDER[idx + 1];
  const meta = AGENT_META[selected];
  const calls = messagesByRole[selected].flatMap((m) => m.tool_calls || []);

  return (
    <div className="grid gap-5 lg:grid-cols-[260px_1fr]">
      <nav aria-label="Agents" className="space-y-1.5">
        <div className="px-1 pb-1 text-[10px] font-bold uppercase tracking-wider text-muted">Pipeline order</div>
        {AGENT_ORDER.map((role, i) => {
          const { Icon, label, accent, iconBg } = AGENT_META[role];
          const state = agentState[role];
          const active = role === selected;
          const conf = messagesByRole[role].at(-1)?.confidence;
          return (
            <button
              key={role}
              onClick={() => onSelect(role)}
              aria-current={active ? "step" : undefined}
              className={clsx(
                "flex w-full items-center gap-3 rounded-xl border px-3 py-2.5 text-left transition-all",
                active ? "border-indigo-300 bg-white shadow-glow" : "border-transparent hover:border-border hover:bg-white"
              )}
            >
              <span className="w-4 text-center font-mono text-[11px] text-muted">{i + 1}</span>
              <div className={clsx("rounded-lg p-1.5", iconBg, accent)}>
                <Icon size={14} />
              </div>
              <div className="min-w-0 flex-1">
                <div className="truncate text-sm font-semibold text-ink">{label}</div>
                <div className="text-[11px] text-muted">
                  {state === "done" && conf != null ? `${Math.round(conf * 100)}% confidence` : state === "thinking" ? "Reasoning…" : "Waiting"}
                </div>
              </div>
              {state === "thinking" && <Loader2 size={14} className="animate-spin text-amber-600" />}
              {state === "done" && <CheckCircle2 size={14} className="text-emerald-600" />}
            </button>
          );
        })}
      </nav>

      <div className="space-y-4 min-w-0">
        <Card>
          <CardBody className="flex flex-wrap items-start justify-between gap-3">
            <div className="max-w-2xl">
              <div className="text-[10px] font-bold uppercase tracking-wider text-muted">
                Step {idx + 1} of {AGENT_ORDER.length}
              </div>
              <div className="mt-0.5 text-lg font-bold text-ink">{meta.label}</div>
              <p className="mt-1 text-sm text-muted leading-relaxed">{AGENT_ROLE_DETAIL[selected]}</p>
            </div>
            {calls.length > 0 && (
              <Button variant="ghost" onClick={() => onOpenGateway(selected)}>
                <Shield size={14} /> {calls.length} audited tool call{calls.length === 1 ? "" : "s"}
              </Button>
            )}
          </CardBody>
        </Card>

        <AgentPanel role={selected} state={agentState[selected]} messages={messagesByRole[selected]} />

        <div className="flex items-center justify-between gap-3">
          <Button variant="ghost" disabled={!prev} onClick={() => prev && onSelect(prev)}>
            <ArrowLeft size={14} /> {prev ? AGENT_META[prev].label : "Previous"}
          </Button>
          <Button variant="ghost" disabled={!next} onClick={() => next && onSelect(next)}>
            {next ? AGENT_META[next].label : "Next"} <ArrowRight size={14} />
          </Button>
        </div>
      </div>
    </div>
  );
}

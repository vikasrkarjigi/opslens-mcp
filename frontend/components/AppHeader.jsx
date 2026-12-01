"use client";

import { Cpu, Radar, Wrench } from "lucide-react";
import { Badge } from "./ui/Badge";

/** Human-readable name of the reasoning engine behind the agents. */
export function engineLabel(health) {
  if (!health) return null;
  if (health.mock_llm) return "Rules engine";
  const model = health.llm_model || "LLM";
  // claude-sonnet-5-5 -> Claude Sonnet 5.5
  return model.replace(
    /^claude-([a-z]+)-(\d+)-(\d+)$/,
    (_, family, major, minor) => `Claude ${family[0].toUpperCase()}${family.slice(1)} ${major}.${minor}`
  );
}

export default function AppHeader({ health }) {
  return (
    <header className="flex items-center justify-between gap-4 flex-wrap">
      <div className="flex items-center gap-3">
        <div className="rounded-2xl bg-gradient-to-br from-indigo-500 via-indigo-600 to-violet-700 p-3 text-white shadow-lg shadow-indigo-500/30">
          <Radar size={22} />
        </div>
        <div>
          <h1 className="text-2xl font-bold text-ink tracking-tight">
            OpsLens
            <span className="ml-2 align-middle text-[11px] font-semibold uppercase tracking-widest text-indigo-600">
              RCA Console
            </span>
          </h1>
          <p className="text-xs text-muted">
            Multi-agent root cause analysis for industrial equipment, with a deterministic safety gateway
          </p>
        </div>
      </div>
      <div className="flex items-center gap-2 text-xs flex-wrap">
        {health ? (
          <>
            <Badge tone={health.mock_llm ? "info" : "ok"} className="py-1">
              <Cpu size={12} /> Reasoning: {engineLabel(health)}
            </Badge>
            <Badge tone="accent" className="py-1">
              <Wrench size={12} /> <span className="font-mono">{health.tool_count}</span> MCP tools
            </Badge>
            <Badge tone="ok" className="py-1">
              <span className="inline-block h-1.5 w-1.5 rounded-full bg-emerald-500 pulse-dot" />
              API online
            </Badge>
          </>
        ) : (
          <Badge tone="danger" className="py-1">API unreachable</Badge>
        )}
      </div>
    </header>
  );
}

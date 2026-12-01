"use client";

import { Braces, Cpu, Download, FileText, Timer } from "lucide-react";
import { Card, CardBody, CardHeader } from "./ui/Card";
import { Badge } from "./ui/Badge";
import { Button } from "./ui/Button";
import { engineLabel } from "./AppHeader";
import { AGENT_META } from "@/lib/agents";
import { downloadReportJson, downloadReportMarkdown } from "@/lib/report";

export default function RunDetailsTab({ report, events, health }) {
  if (!report) {
    return (
      <Card>
        <CardBody className="py-12 text-center text-sm text-muted">
          Run details appear here once an investigation completes.
        </CardBody>
      </Card>
    );
  }

  const started = new Date(report.started_at);
  const seconds = (new Date(report.completed_at) - started) / 1000;
  const llm = report.llm_summary || {};
  const toolLog = report.tool_log || [];
  const byAccess = toolLog.reduce((acc, t) => ({ ...acc, [t.access]: (acc[t.access] || 0) + 1 }), {});
  const timeline = events.filter((e) => e.type === "agent_start");

  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2 text-sm font-bold text-ink">
            <Timer size={16} className="text-indigo-600" /> Run summary
          </div>
          <div className="flex gap-2">
            <Button variant="ghost" onClick={() => downloadReportMarkdown(report)}>
              <FileText size={14} /> Export .md
            </Button>
            <Button variant="ghost" onClick={() => downloadReportJson(report)}>
              <Braces size={14} /> JSON
            </Button>
          </div>
        </CardHeader>
        <CardBody>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-3 text-sm">
            <Item label="Incident" value={<span className="font-mono">{report.incident_id}</span>} />
            <Item label="Asset" value={<span className="font-mono">{report.asset_id}</span>} />
            {report.run_id && <Item label="Run ID" value={<span className="font-mono">{report.run_id}</span>} />}
            <Item label="Started" value={started.toLocaleString()} />
            <Item label="Time to report" value={seconds < 1 ? `${Math.round(seconds * 1000)} ms` : `${seconds.toFixed(2)} s`} />
            <Item label="Debate rounds" value="2 + final synthesis" />
            <Item label="Tool calls" value={`${toolLog.length} (${Object.entries(byAccess).map(([k, v]) => `${v} ${k}`).join(", ")})`} />
            <Item label="Blocked" value={toolLog.filter((t) => !t.approved).length} />
          </dl>
        </CardBody>
      </Card>

      <Card>
        <CardHeader>
          <div className="flex items-center gap-2 text-sm font-bold text-ink">
            <Cpu size={16} className="text-indigo-600" /> Reasoning engine
          </div>
          <Badge tone={health?.mock_llm ? "info" : "ok"}>{engineLabel(health) || "Unknown"}</Badge>
        </CardHeader>
        <CardBody>
          {llm.llm_calls ? (
            <dl className="grid grid-cols-2 gap-x-6 gap-y-3 text-sm">
              <Item label="Model calls" value={llm.llm_calls} />
              <Item label="Errors" value={llm.errors} />
              <Item label="Input tokens" value={llm.input_tokens?.toLocaleString()} />
              <Item label="Output tokens" value={llm.output_tokens?.toLocaleString()} />
              <Item label="Model latency" value={`${Math.round(llm.llm_latency_ms)} ms`} />
              <Item label="Cost" value={llm.cost_usd != null ? `$${llm.cost_usd.toFixed(4)}` : "n/a"} />
            </dl>
          ) : (
            <p className="text-sm text-muted leading-relaxed">
              This run used the deterministic rules engine, so no model calls were made. Verdicts, the gateway and
              drafts behave identically with a language model connected; only the agents&apos; narrative changes.
            </p>
          )}
        </CardBody>
      </Card>

      <Card className="lg:col-span-2">
        <CardHeader>
          <div className="text-sm font-bold text-ink">Timeline</div>
          <div className="text-xs text-muted">Agent turns in execution order</div>
        </CardHeader>
        <CardBody>
          <ol className="relative ml-2 border-l border-border">
            {timeline.map((e, i) => {
              const meta = AGENT_META[e.payload.role];
              return (
                <li key={i} className="mb-3 ml-4 last:mb-0">
                  <span className="absolute -left-[5px] mt-1.5 h-2.5 w-2.5 rounded-full border-2 border-white bg-indigo-500" />
                  <div className="text-sm text-ink">
                    <span className="font-semibold">{meta?.label || e.payload.role}</span>
                    <span className="ml-2 text-xs text-muted">
                      {e.payload.round === 99 ? "final synthesis" : `round ${e.payload.round}`}
                    </span>
                  </div>
                </li>
              );
            })}
          </ol>
        </CardBody>
      </Card>

      {report.llm_trace?.length > 0 && (
        <Card className="lg:col-span-2">
          <CardHeader>
            <div className="text-sm font-bold text-ink">LLM trace</div>
            <div className="text-xs text-muted">One span per model call</div>
          </CardHeader>
          <CardBody className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-muted">
                <tr>
                  {["Agent", "Model", "Status", "Latency", "Tokens in / out", "Cost"].map((h) => (
                    <th key={h} className="pb-2 pr-4 font-semibold">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="font-mono text-ink">
                {report.llm_trace.map((s, i) => (
                  <tr key={i} className="border-t border-border">
                    <td className="py-1.5 pr-4">{AGENT_META[s.agent]?.label || s.agent}</td>
                    <td className="py-1.5 pr-4">{s.model}</td>
                    <td className="py-1.5 pr-4">{s.status}</td>
                    <td className="py-1.5 pr-4">{Math.round(s.latency_ms)} ms</td>
                    <td className="py-1.5 pr-4">{s.input_tokens} / {s.output_tokens}</td>
                    <td className="py-1.5 pr-4">{s.cost_usd != null ? `$${s.cost_usd.toFixed(4)}` : "n/a"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardBody>
        </Card>
      )}

      <p className="lg:col-span-2 text-center text-xs text-muted">
        <Download size={11} className="mr-1 inline" />
        Exports include the full gateway audit trail for your CMMS or quality system.
      </p>
    </div>
  );
}

function Item({ label, value }) {
  return (
    <div>
      <dt className="text-[10px] font-bold uppercase tracking-wider text-muted">{label}</dt>
      <dd className="mt-0.5 text-ink">{value}</dd>
    </div>
  );
}

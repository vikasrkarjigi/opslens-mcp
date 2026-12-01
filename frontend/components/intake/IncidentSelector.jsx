"use client";

import clsx from "clsx";
import { User, Clock, Layers, Inbox, FilePlus2 } from "lucide-react";
import { Card, CardBody } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";

// severity_hint -> visual config. Coloured left border conveys severity
// without the noisy triangle icon.
const SEVERITY = {
  critical: { tone: "danger", label: "ESCALATED", border: "before:bg-rose-500" },
  caution: { tone: "warn", label: "OPEN", border: "before:bg-amber-500" },
  info: { tone: "info", label: "MONITOR", border: "before:bg-sky-500" },
};

/**
 * Left-hand intake panel. Two modes:
 *   queue  pick an open incident reported by operators
 *   new    file a new report against any asset in the fleet
 */
export default function IncidentSelector({
  mode,
  onModeChange,
  incidents,
  selected,
  onSelect,
  assets,
  newAssetId,
  onNewAssetChange,
  onDescriptionChange,
  description,
  disabled,
}) {
  return (
    <Card>
      <div className="flex gap-1 border-b border-border p-1.5">
        <ModeButton active={mode === "queue"} disabled={disabled} onClick={() => onModeChange("queue")}>
          <Inbox size={14} /> Incident queue
          <span className="rounded-md bg-slate-100 px-1.5 font-mono text-[11px] text-slate-600">{incidents.length}</span>
        </ModeButton>
        <ModeButton active={mode === "new"} disabled={disabled} onClick={() => onModeChange("new")}>
          <FilePlus2 size={14} /> New report
        </ModeButton>
      </div>

      <CardBody className="space-y-2">
        {mode === "queue" ? (
          <>
            <p className="text-xs text-muted">Open incidents reported by operators and quality engineers.</p>
            {incidents.map((inc) => (
              <IncidentCard
                key={inc.incident_id}
                inc={inc}
                active={selected?.incident_id === inc.incident_id}
                disabled={disabled}
                onClick={() => {
                  onSelect(inc);
                  onDescriptionChange(inc.description);
                }}
              />
            ))}
          </>
        ) : (
          <>
            <p className="text-xs text-muted">
              Describe what you are seeing on any asset. The agents will pull its sensor history, specs and records.
            </p>
            <label className="block text-xs font-medium text-muted" htmlFor="asset-select">
              Asset
            </label>
            <select
              id="asset-select"
              value={newAssetId}
              disabled={disabled}
              onChange={(e) => onNewAssetChange(e.target.value)}
              className="focus-ring w-full rounded-lg border border-border bg-white px-3 py-2 text-sm text-ink disabled:opacity-60"
            >
              {assets.map((a) => (
                <option key={a.asset_id} value={a.asset_id}>
                  {a.asset_id} · {a.class.replace(/_/g, " ")} · {a.site}
                </option>
              ))}
            </select>
          </>
        )}

        <div className="pt-2">
          <label className="text-xs font-medium text-muted" htmlFor="operator-notes">
            Operator notes
          </label>
          <textarea
            id="operator-notes"
            value={description}
            disabled={disabled}
            onChange={(e) => onDescriptionChange(e.target.value)}
            rows={5}
            className="focus-ring mt-1 w-full rounded-lg border border-border bg-white p-3 text-sm text-ink placeholder:text-muted disabled:opacity-60 disabled:bg-slate-50"
            placeholder="e.g. Vibration on the drive end has climbed since the night shift and the bearing housing feels hot."
          />
        </div>
      </CardBody>
    </Card>
  );
}

function ModeButton({ active, disabled, onClick, children }) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      aria-pressed={active}
      className={clsx(
        "flex flex-1 items-center justify-center gap-1.5 rounded-lg px-2 py-2 text-xs font-semibold transition-colors disabled:opacity-50",
        active ? "bg-indigo-50 text-indigo-700 ring-1 ring-indigo-200" : "text-slate-600 hover:bg-slate-50"
      )}
    >
      {children}
    </button>
  );
}

function IncidentCard({ inc, active, disabled, onClick }) {
  const sev = SEVERITY[inc.severity_hint] || SEVERITY.caution;
  return (
    <button
      disabled={disabled}
      onClick={onClick}
      className={clsx(
        // The `before:` pseudo provides a 4px coloured severity bar pinned to the left edge.
        "relative w-full text-left rounded-xl border px-4 py-3 transition-all overflow-hidden",
        "before:absolute before:left-0 before:top-0 before:h-full before:w-1",
        sev.border,
        active
          ? "border-indigo-300 bg-indigo-50/60 shadow-glow"
          : "border-border bg-white hover:border-indigo-200 hover:bg-indigo-50/30"
      )}
    >
      <div className="pl-2">
        <div className="flex items-center gap-2">
          <span className="font-mono text-[11px] text-muted">{inc.incident_id}</span>
          <Badge tone={sev.tone}>{sev.label}</Badge>
        </div>
        <div className="text-sm font-semibold text-ink mt-1 leading-snug">{inc.title}</div>
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-muted">
          <span className="inline-flex items-center gap-1">
            <Layers size={10} /> <span className="font-mono">{inc.asset_id}</span>
          </span>
          <span className="inline-flex items-center gap-1">
            <Clock size={10} /> {inc.shift}
          </span>
          <span className="inline-flex items-center gap-1">
            <User size={10} /> {inc.reporter}
          </span>
          {inc.affected_batch && <span className="font-mono">batch {inc.affected_batch}</span>}
        </div>
      </div>
    </button>
  );
}

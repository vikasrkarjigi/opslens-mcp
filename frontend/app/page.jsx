"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Play, RotateCcw, Activity, LayoutDashboard, Users, Shield, Workflow } from "lucide-react";

import AppHeader from "@/components/AppHeader";
import IncidentSelector from "@/components/IncidentSelector";
import Tabs from "@/components/Tabs";
import OverviewTab from "@/components/OverviewTab";
import AgentsTab from "@/components/AgentsTab";
import MCPGateway from "@/components/MCPGateway";
import RunDetailsTab from "@/components/RunDetailsTab";
import { Button } from "@/components/ui/Button";

import { getAssets, getHealth, getIncidents, streamRCA } from "@/lib/api";
import { AGENT_ORDER } from "@/lib/agents";

export default function Page() {
  const [incidents, setIncidents] = useState([]);
  const [assets, setAssets] = useState([]);
  const [mode, setMode] = useState("queue"); // queue | new
  const [selected, setSelected] = useState(null);
  const [newAssetId, setNewAssetId] = useState("");
  const [description, setDescription] = useState("");
  const [health, setHealth] = useState(null);

  const [running, setRunning] = useState(false);
  const [events, setEvents] = useState([]);
  const [report, setReport] = useState(null);
  const [error, setError] = useState(null);

  const [tab, setTab] = useState("overview");
  const [selectedAgent, setSelectedAgent] = useState(AGENT_ORDER[0]);
  const [gatewayAgent, setGatewayAgent] = useState("all");
  const abortRef = useRef(null);

  useEffect(() => {
    getIncidents()
      .then((list) => {
        setIncidents(list);
        if (list[0]) {
          setSelected(list[0]);
          setDescription(list[0].description);
        }
      })
      .catch((e) => setError(e.message));
    getAssets()
      .then((list) => {
        setAssets(list);
        if (list[0]) setNewAssetId(list[0].asset_id);
      })
      .catch(() => {});
    getHealth().then(setHealth).catch(() => {});
  }, []);

  // Group transcript messages by agent role.
  const messagesByRole = useMemo(() => {
    const out = Object.fromEntries(AGENT_ORDER.map((r) => [r, []]));
    for (const e of events) {
      if (e.type === "agent_message" && out[e.payload.role]) out[e.payload.role].push(e.payload);
    }
    return out;
  }, [events]);

  const agentState = useMemo(() => {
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
  }, [events, running]);

  const blockedCount = useMemo(() => events.filter((e) => e.type === "tool_blocked").length, [events]);
  const totalCalls = useMemo(
    () => events.filter((e) => e.type === "tool_call" || e.type === "tool_blocked").length,
    [events]
  );
  const safetyStatus = blockedCount > 0 ? "blocked" : running ? "active" : "idle";

  function buildRequest() {
    if (mode === "new") {
      const asset = assets.find((a) => a.asset_id === newAssetId);
      return {
        incident_id: `INC-${Date.now().toString().slice(-6)}`,
        asset_id: newAssetId,
        description,
        site: asset?.site || "PLANT-1",
      };
    }
    return {
      incident_id: selected.incident_id,
      asset_id: selected.asset_id,
      description,
      site: selected.site,
    };
  }

  const canRun = !running && description.trim() && (mode === "new" ? newAssetId : selected);

  async function start() {
    if (!canRun) return;
    setRunning(true);
    setEvents([]);
    setReport(null);
    setError(null);
    setTab("overview");
    setGatewayAgent("all");
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      await streamRCA(
        buildRequest(),
        (evt) => {
          setEvents((prev) => [...prev, evt]);
          if (evt.type === "report_ready") setReport(evt.payload);
          if (evt.type === "error") setError(evt.payload?.message || "The investigation stopped unexpectedly.");
        },
        controller.signal
      );
    } catch (e) {
      if (e.name !== "AbortError") setError(e.message);
    } finally {
      setRunning(false);
    }
  }

  function reset() {
    abortRef.current?.abort();
    abortRef.current = null;
    setRunning(false);
    setEvents([]);
    setReport(null);
    setError(null);
    setTab("overview");
    if (mode === "queue" && selected) setDescription(selected.description);
  }

  function changeMode(next) {
    setMode(next);
    if (next === "new") setDescription("");
    else if (selected) setDescription(selected.description);
  }

  function openAgent(role) {
    setSelectedAgent(role);
    setTab("agents");
  }

  function openGateway(agent = "all") {
    setGatewayAgent(agent);
    setTab("gateway");
  }

  const started = running || report;
  const tabs = [
    { id: "overview", label: "Overview", Icon: LayoutDashboard, live: running && !report },
    { id: "agents", label: "Agents", Icon: Users, count: started ? AGENT_ORDER.length : null, disabled: !started },
    { id: "gateway", label: "Safety Gateway", Icon: Shield, count: started ? totalCalls : null, disabled: !started },
    { id: "run", label: "Run details", Icon: Workflow, disabled: !report },
  ];

  return (
    <div className="grid-bg min-h-screen">
      <div className="mx-auto max-w-[1500px] px-4 py-6 sm:px-6 sm:py-8">
        <AppHeader health={health} />

        <main className="mt-6 grid grid-cols-12 gap-6">
          <aside className="col-span-12 lg:col-span-3 space-y-4">
            <div className="lg:sticky lg:top-6 space-y-4">
              <IncidentSelector
                mode={mode}
                onModeChange={changeMode}
                incidents={incidents}
                selected={selected}
                onSelect={setSelected}
                assets={assets}
                newAssetId={newAssetId}
                onNewAssetChange={setNewAssetId}
                description={description}
                onDescriptionChange={setDescription}
                disabled={running}
              />
              <div className="flex gap-2">
                <Button onClick={start} disabled={!canRun} className="flex-1 justify-center">
                  {running ? (
                    <>
                      <Activity size={14} className="animate-pulse" /> Investigating…
                    </>
                  ) : (
                    <>
                      <Play size={14} /> Run investigation
                    </>
                  )}
                </Button>
                <Button variant="ghost" onClick={reset} disabled={running && !report}>
                  <RotateCcw size={14} /> Reset
                </Button>
              </div>
              {error && (
                <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
                  {error}
                </div>
              )}
            </div>
          </aside>

          <section className="col-span-12 lg:col-span-9 space-y-5 min-w-0">
            <Tabs tabs={tabs} active={tab} onChange={setTab} />

            <div id={`panel-${tab}`} role="tabpanel" aria-labelledby={`tab-${tab}`}>
              {tab === "overview" && (
                <OverviewTab
                  running={running}
                  report={report}
                  agentState={agentState}
                  messagesByRole={messagesByRole}
                  totalCalls={totalCalls}
                  blockedCount={blockedCount}
                  safetyStatus={safetyStatus}
                  onOpenAgent={openAgent}
                  onOpenTab={(id) => (id === "gateway" ? openGateway() : setTab(id))}
                />
              )}
              {tab === "agents" && (
                <AgentsTab
                  selected={selectedAgent}
                  onSelect={setSelectedAgent}
                  agentState={agentState}
                  messagesByRole={messagesByRole}
                  onOpenGateway={openGateway}
                />
              )}
              {tab === "gateway" && (
                <MCPGateway
                  events={events}
                  toolLog={report?.tool_log}
                  agentFilter={gatewayAgent}
                  onAgentFilterChange={setGatewayAgent}
                />
              )}
              {tab === "run" && <RunDetailsTab report={report} events={events} health={health} />}
            </div>
          </section>
        </main>

        <footer className="mt-10 text-center text-xs text-muted">
          OpsLens. “The most responsible AI is not the one with the most confidence; it is the one that knows what
          it does not know.”
        </footer>
      </div>
    </div>
  );
}

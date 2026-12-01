"use client";

import { useState } from "react";
import { Play, RotateCcw, Activity, LayoutDashboard, Users, Shield, Workflow } from "lucide-react";

import AppHeader from "@/components/layout/AppHeader";
import Tabs from "@/components/layout/Tabs";
import IncidentSelector from "@/components/intake/IncidentSelector";
import OverviewTab from "@/components/overview/OverviewTab";
import AgentsTab from "@/components/agents/AgentsTab";
import MCPGateway from "@/components/gateway/MCPGateway";
import RunDetailsTab from "@/components/run/RunDetailsTab";
import { Button } from "@/components/ui/Button";

import { useInvestigation } from "@/hooks/useInvestigation";
import { AGENT_ORDER } from "@/lib/agents";

/** The RCA console: intake on the left, the investigation in tabs on the right. */
export default function Page() {
  const inv = useInvestigation();

  const [tab, setTab] = useState("overview");
  const [selectedAgent, setSelectedAgent] = useState(AGENT_ORDER[0]);
  const [gatewayAgent, setGatewayAgent] = useState("all");

  function start() {
    setTab("overview");
    setGatewayAgent("all");
    inv.start();
  }

  function reset() {
    setTab("overview");
    inv.reset();
  }

  function openAgent(role) {
    setSelectedAgent(role);
    setTab("agents");
  }

  function openGateway(agent = "all") {
    setGatewayAgent(agent);
    setTab("gateway");
  }

  const started = inv.running || inv.report;
  const tabs = [
    { id: "overview", label: "Overview", Icon: LayoutDashboard, live: inv.running && !inv.report },
    { id: "agents", label: "Agents", Icon: Users, count: started ? AGENT_ORDER.length : null, disabled: !started },
    { id: "gateway", label: "Safety Gateway", Icon: Shield, count: started ? inv.totalCalls : null, disabled: !started },
    { id: "run", label: "Run details", Icon: Workflow, disabled: !inv.report },
  ];

  return (
    <div className="grid-bg min-h-screen">
      <div className="mx-auto max-w-[1500px] px-4 py-6 sm:px-6 sm:py-8">
        <AppHeader health={inv.health} />

        <main className="mt-6 grid grid-cols-12 gap-6">
          <aside className="col-span-12 lg:col-span-3 space-y-4">
            <div className="lg:sticky lg:top-6 space-y-4">
              <IncidentSelector
                mode={inv.mode}
                onModeChange={inv.changeMode}
                incidents={inv.incidents}
                selected={inv.selected}
                onSelect={inv.setSelected}
                assets={inv.assets}
                newAssetId={inv.newAssetId}
                onNewAssetChange={inv.setNewAssetId}
                description={inv.description}
                onDescriptionChange={inv.setDescription}
                disabled={inv.running}
              />
              <div className="flex gap-2">
                <Button onClick={start} disabled={!inv.canRun} className="flex-1 justify-center">
                  {inv.running ? (
                    <>
                      <Activity size={14} className="animate-pulse" /> Investigating…
                    </>
                  ) : (
                    <>
                      <Play size={14} /> Run investigation
                    </>
                  )}
                </Button>
                <Button variant="ghost" onClick={reset} disabled={inv.running && !inv.report}>
                  <RotateCcw size={14} /> Reset
                </Button>
              </div>
              {inv.error && (
                <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
                  {inv.error}
                </div>
              )}
            </div>
          </aside>

          <section className="col-span-12 lg:col-span-9 space-y-5 min-w-0">
            <Tabs tabs={tabs} active={tab} onChange={setTab} />

            <div id={`panel-${tab}`} role="tabpanel" aria-labelledby={`tab-${tab}`}>
              {tab === "overview" && (
                <OverviewTab
                  running={inv.running}
                  report={inv.report}
                  agentState={inv.agentState}
                  messagesByRole={inv.messagesByRole}
                  totalCalls={inv.totalCalls}
                  blockedCount={inv.blockedCount}
                  safetyStatus={inv.safetyStatus}
                  onOpenAgent={openAgent}
                  onOpenTab={(id) => (id === "gateway" ? openGateway() : setTab(id))}
                />
              )}
              {tab === "agents" && (
                <AgentsTab
                  selected={selectedAgent}
                  onSelect={setSelectedAgent}
                  agentState={inv.agentState}
                  messagesByRole={inv.messagesByRole}
                  onOpenGateway={openGateway}
                />
              )}
              {tab === "gateway" && (
                <MCPGateway
                  events={inv.events}
                  toolLog={inv.report?.tool_log}
                  agentFilter={gatewayAgent}
                  onAgentFilterChange={setGatewayAgent}
                />
              )}
              {tab === "run" && <RunDetailsTab report={inv.report} events={inv.events} health={inv.health} />}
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

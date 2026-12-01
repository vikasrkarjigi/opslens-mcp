"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { getAssets, getHealth, getIncidents, streamRCA } from "@/lib/api";
import { agentStates, gatewayCounts, messagesByRole } from "@/lib/investigation";

/**
 * Everything the console needs to run an investigation:
 *   intake    incident queue, fleet assets, "new report" mode, operator notes
 *   run       start / reset, streamed events, final report, errors
 *   derived   per-agent messages and state, gateway counters
 */
export function useInvestigation() {
  // --- reference data ------------------------------------------------------
  const [incidents, setIncidents] = useState([]);
  const [assets, setAssets] = useState([]);
  const [health, setHealth] = useState(null);

  // --- intake --------------------------------------------------------------
  const [mode, setMode] = useState("queue"); // queue | new
  const [selected, setSelected] = useState(null);
  const [newAssetId, setNewAssetId] = useState("");
  const [description, setDescription] = useState("");

  // --- run -----------------------------------------------------------------
  const [running, setRunning] = useState(false);
  const [events, setEvents] = useState([]);
  const [report, setReport] = useState(null);
  const [error, setError] = useState(null);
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

  // --- derived -------------------------------------------------------------
  const byRole = useMemo(() => messagesByRole(events), [events]);
  const states = useMemo(() => agentStates(events, running), [events, running]);
  const counts = useMemo(() => gatewayCounts(events), [events]);
  const safetyStatus = counts.blocked > 0 ? "blocked" : running ? "active" : "idle";
  const canRun = Boolean(!running && description.trim() && (mode === "new" ? newAssetId : selected));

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

  // --- actions -------------------------------------------------------------
  async function start() {
    if (!canRun) return;
    setRunning(true);
    setEvents([]);
    setReport(null);
    setError(null);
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
    if (mode === "queue" && selected) setDescription(selected.description);
  }

  function changeMode(next) {
    setMode(next);
    if (next === "new") setDescription("");
    else if (selected) setDescription(selected.description);
  }

  return {
    // reference data
    incidents,
    assets,
    health,
    // intake
    mode,
    changeMode,
    selected,
    setSelected,
    newAssetId,
    setNewAssetId,
    description,
    setDescription,
    // run
    running,
    events,
    report,
    error,
    canRun,
    start,
    reset,
    // derived
    messagesByRole: byRole,
    agentState: states,
    totalCalls: counts.total,
    blockedCount: counts.blocked,
    safetyStatus,
  };
}

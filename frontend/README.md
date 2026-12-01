# OpsLens: Frontend

Next.js 14 console for the OpsLens multi-agent root cause analysis backend.

## What it shows

- **Intake**: an incident queue of open reports, or a new report against any asset in the fleet, with editable operator notes.
- **Overview**: before a run, what an investigation does; during a run, a live agent pipeline; afterwards, the safety verdict, key metrics, shortcuts into every agent and the full report (hypotheses, known unknowns, human review checklist, CAPA and purchase requisition drafts).
- **Agents**: one agent at a time in pipeline order, with its role, confidence, reasoning, tool calls and previous / next navigation.
- **Safety Gateway**: every tool call with agent, decision, risk, access, arguments and payload, filterable by decision and agent.
- **Run details**: run summary, reasoning engine, LLM usage and cost, timeline, and Markdown or JSON export.

## Structure

```
app/page.jsx              layout and tab navigation
hooks/useInvestigation.js intake, data loading, run lifecycle, derived state
lib/                      api client (SSE over POST), event selectors, agent metadata, exports, formatters
components/
  layout/                 AppHeader, Tabs
  intake/                 IncidentSelector
  overview/               OverviewTab, SafetyBanner
  report/                 RCAReport
  agents/                 AgentsTab, AgentPanel
  gateway/                MCPGateway
  run/                    RunDetailsTab
  ui/                     Card, Badge, Button
```

See [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) for how the frontend maps onto the backend.

## Run it

```bash
cd frontend
npm install
echo "NEXT_PUBLIC_BACKEND_URL=http://localhost:8000" > .env.local
npm run dev
```

Open http://localhost:3000 with the backend running on port 8000 (`backend/run.ps1` or `backend/run.sh`).

## Wiring

- All API calls go through `lib/api.js`. They hit `NEXT_PUBLIC_BACKEND_URL` directly; if it is empty, requests go to `/api/*` and are proxied by `next.config.js` to `http://localhost:8000` (the proxy buffers, so set the variable when you want live streaming).
- Streaming uses `fetch` + `ReadableStream`, because the native `EventSource` does not support POST and `/rca/stream` carries the incident in its body.

## Deploy

Set `NEXT_PUBLIC_BACKEND_URL` to the backend URL and deploy to Vercel, or run `npm run build && npm start`.

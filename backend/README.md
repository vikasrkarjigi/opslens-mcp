# OpsLens MCP - Backend Starter

Multi-agent industrial RCA system built on Anthropic's Model Context Protocol.

> *"The most responsible AI is not the one with the most confidence; it is the one that knows what it does not know."*

## What you get

- **FastAPI backend** with `/rca` (sync) and `/rca/stream` (Server-Sent Events) endpoints.
- **Local MCP server** (`mcp_server/server.py`) exposing **10 tools** (8 read only, 2 draft only):
  1. `query_sensor_data`
  2. `get_maintenance_history`
  3. `search_incident_database`
  4. `fetch_equipment_specs`
  5. `run_diagnostic_check`
  6. `get_safety_protocols`
  7. `search_sop`
  8. `check_spare_parts`
  9. `generate_capa_draft` (draft only, suppressed on a safety veto)
  10. `draft_purchase_requisition` (draft only, suppressed on a safety veto, quantity and cost capped by the gateway)
- **Visible Safety Gateway** (`app/safety_gateway.py`) - deterministic policy layer every tool call passes through. Cannot be overridden by an LLM.
- **5 specialised agents** that debate over 2 rounds: Data, Pattern, Hypothesis, Safety Critic, Synthesis.
- **Synthetic industrial dataset** (`data/synthetic_dataset.py`) - 30 days of hourly sensor traces for 4 assets (pump, compressor, heat exchanger, motor) with embedded faults, plus maintenance history, historical incidents, and safety protocols.
- **Provider agnostic LLM layer** (`app/llm/`) - Claude by default, or any OpenAI-compatible endpoint (OpenAI, OpenRouter, DeepSeek, Moonshot, Gemini, or a self-hosted model behind vLLM / Ollama / TGI), with per-agent model routing, retries with backoff, validated JSON output and cost tracing.
- **Mock LLM mode** - the whole system runs end-to-end with **zero API keys** using deterministic rule-based reasoning. Drop in `ANTHROPIC_API_KEY` (or `LLM_BASE_URL`) to upgrade. See `.env.example` for every setting.
- **Observability** - per-run LLM traces on every report, `GET /metrics` across runs, and a `POST /feedback` loop.

## Layout

```
backend/
├── app/
│   ├── main.py             # FastAPI routes
│   ├── orchestrator.py     # 2 round debate; gateway, tracer and agents are per run
│   ├── safety_gateway.py   # deterministic policy layer + audit trail
│   ├── agents/             # base.py + one module per agent
│   ├── llm/                # providers.py (Anthropic, OpenAI-compatible) + client.py
│   ├── tracing.py          # LLM spans: tokens, cost, latency, retries
│   ├── metrics.py          # /metrics aggregates
│   ├── feedback.py         # /feedback store
│   ├── mcp_client.py       # in-process or stdio MCP client
│   ├── schemas.py
│   └── config.py
├── mcp_server/
│   ├── server.py           # MCP stdio server
│   └── tools/              # telemetry, knowledge, actions, registry
├── data/                   # synthetic dataset (regenerates on first import), SOPs, parts catalog
├── tests/                  # pytest suite + smoke_test.py
├── evals/                  # evaluation harness + latest results
├── requirements.txt        # runtime
├── requirements-hf.txt     # optional: Hugging Face embedding retrieval
├── pytest.ini / ruff.toml
├── run.ps1 / run.sh
└── .env.example
```

## Run it (Windows / PowerShell)

```powershell
cd backend
.\run.ps1
```

That script creates a venv, installs deps, regenerates the synthetic dataset, and starts the API on `http://localhost:8000`.

### Tests (no server needed)

```powershell
cd backend
pip install pytest ruff
python -m pytest            # unit + API tests
python -m tests.smoke_test  # end to end smoke test
python -m evals.run_evals   # evaluation harness
ruff check .
```

Expected smoke test output:
```
[DEMO-001] Top hypothesis (p=0.65): Outer race spalling on drive-end bearing ...
[DEMO-001] Confidence: 0.65  Verdict: CAUTION_REQUIRED
[DEMO-001] Tool calls executed: 14
[DEMO-001] Tool calls blocked by gateway: 0
  [critical] Lock-Out / Tag-Out (LOTO) ...
  ...
[INC-3005] Verdict: DO_NOT_RESTART
...
SMOKE TEST OK
```

### Hit the API

```powershell
# health + tool list
curl http://localhost:8000/health
curl http://localhost:8000/tools

# canned demo
curl http://localhost:8000/demo

# aggregates over recent runs, and the feedback loop
curl http://localhost:8000/metrics
curl -X POST http://localhost:8000/feedback `
  -H "Content-Type: application/json" `
  -d '{"incident_id":"INC-1042","verdict_correct":true,"hypothesis_correct":true}'

# real incident (sync)
curl -X POST http://localhost:8000/rca `
  -H "Content-Type: application/json" `
  -d '{"incident_id":"INC-1","asset_id":"COMP-118","description":"discharge temp climbing, motor current high"}'

# streaming (SSE), useful for the Next.js UI
curl -N -X POST http://localhost:8000/rca/stream `
  -H "Content-Type: application/json" `
  -d '{"incident_id":"INC-2","asset_id":"HX-307","description":"flow dropping, outlet temperature rising"}'
```

## Demoing MCP interoperability

The MCP server runs standalone, so you can also plug it into Claude Desktop:

```powershell
python -m mcp_server.server
```

Or have the FastAPI orchestrator talk to it over stdio instead of in-process:

```powershell
$env:MCP_USE_SUBPROCESS = "1"
.\run.ps1
```

## How a request flows

```
POST /rca
   │
   ▼
Orchestrator
   ├── Round 1
   │     ├── DataAgent       → SafetyGateway → MCP tools (sensors / specs / maint)
   │     ├── PatternAgent    → SafetyGateway → run_diagnostic_check, search_incident_database
   │     ├── HypothesisAgent (reasons over shared findings)
   │     └── SafetyCritic    → SafetyGateway → get_safety_protocols
   ├── Round 2 (debate)
   │     ├── HypothesisAgent revisits with full context
   │     └── SafetyCritic re-checks the proposed plan
   └── SynthesisAgent → SafetyGateway → generate_capa_draft, check_spare_parts,
         │                draft_purchase_requisition (all skipped on DO_NOT_RESTART)
         └── final RCAReport with:
         • top hypothesis + alternatives + likelihoods
         • known unknowns
         • human review checklist (the engineer is the final decision-maker)
         • CAPA and purchase requisition drafts for human approval
         • full transcript + every gateway-audited tool call + LLM trace
```

## Next steps

- Promote reviewed `/feedback` rows into the evaluation golden set.
- Move `/metrics` and feedback to a shared store for multi-instance deployments.
- Replace the synthetic dataset and parts catalog with customer historian and ERP feeds.

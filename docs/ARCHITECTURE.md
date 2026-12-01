# OpsLens Architecture

This guide explains how OpsLens is put together, where each responsibility lives, and how to extend it safely. For setup and results, see the [README](../README.md).

## System overview

```mermaid
flowchart LR
    UI["Next.js console<br/>(frontend/)"] -- "POST /rca/stream (SSE)" --> API["FastAPI<br/>app/main.py"]
    API --> ORCH["Orchestrator<br/>app/orchestrator.py"]
    ORCH --> AGENTS["5 agents<br/>app/agents/"]
    AGENTS -- "reason" --> LLM["LLM client<br/>app/llm/"]
    AGENTS -- "every tool call" --> GW["Safety Gateway<br/>app/safety_gateway.py"]
    GW -- "allowed calls only" --> MCP["MCP tools<br/>mcp_server/tools/"]
    MCP --> DATA[("Plant data<br/>backend/data/")]
    LLM --> P1["Anthropic"]
    LLM --> P2["OpenAI-compatible<br/>(OpenAI, OpenRouter, vLLM, ...)"]
    ORCH --> TRACE["Tracer · metrics · feedback"]
```

Three rules shape the design:

1. **The model reasons; code decides anything that touches the physical world.** The restart verdict is a deterministic decision tree, and every tool call passes the Safety Gateway first.
2. **Agents act only through drafts.** The two non-read tools produce a CAPA draft and a purchase requisition draft for named human approvers, and both are capped by the gateway.
3. **Every run is isolated and observable.** Each run gets its own gateway, audit trail, tracer and agents. Every decision lands in the report.

## Life of a request

```mermaid
sequenceDiagram
    participant UI as Console
    participant API as FastAPI
    participant O as Orchestrator
    participant A as Agent
    participant G as Safety Gateway
    participant T as MCP tool

    UI->>API: POST /rca/stream {incident_id, asset_id, description}
    API->>O: run_stream() in a worker thread
    loop Round 1 (Data, Pattern, Hypothesis, Safety) then Round 2 (Hypothesis, Safety)
        O-->>UI: agent_start
        A->>G: invoke(tool, args, role)
        G->>G: allow list, role permission, hard limits, caps, override check
        alt allowed
            G->>T: execute
            T-->>G: result
            O-->>UI: tool_call + tool_result
        else blocked
            O-->>UI: tool_blocked (with reason)
        end
        A->>A: reason (LLM, or deterministic fallback)
        O-->>UI: agent_message
    end
    O->>A: Synthesis: report, known unknowns, drafts if not vetoed
    O-->>UI: report_ready (verdict, checklist, drafts, tool_log, llm_trace)
```

## Backend module map (`backend/`)

| Path | Responsibility |
| --- | --- |
| `app/main.py` | HTTP routes: `/rca`, `/rca/stream`, `/health`, `/tools`, `/incidents`, `/assets`, `/metrics`, `/feedback`. No business logic. |
| `app/orchestrator.py` | Builds a fresh gateway, tracer, LLM client and agent set per run; runs the two-round debate; assembles the `RCAReport`. |
| `app/agents/base.py` | `BaseAgent` (tool routing through the gateway, LLM reasoning with deterministic fallback) and `AgentContext` (shared findings for the run). |
| `app/agents/{data,pattern,hypothesis,safety,synthesis}.py` | One agent each. `safety.py` holds the verdict decision tree and the danger and caution phrase lists. |
| `app/safety_gateway.py` | The deterministic policy layer and audit trail. Every tool call goes through `SafetyGateway.invoke()`. |
| `app/llm/providers.py` | Wire-format adapters: `AnthropicProvider`, `OpenAICompatibleProvider`. |
| `app/llm/client.py` | `LLMClient`: per-agent model routing, retries with backoff, tracing, `complete_json` structured output. |
| `app/tracing.py` | `LLMTracer`: one span per model call (tokens, latency, cost, attempts, status). |
| `app/metrics.py`, `app/feedback.py` | Aggregates for `/metrics`; operator feedback store for `/feedback`. |
| `app/config.py` | Typed settings from environment variables. Every setting defaults to safe, deterministic behaviour. |
| `app/schemas.py` | Pydantic models for requests, reports and stream events: the API contract the UI depends on. |
| `app/mcp_client.py` | Calls tools in process (default) or over MCP stdio (`MCP_USE_SUBPROCESS=1`). |
| `mcp_server/server.py` | Standalone MCP stdio server; any MCP host (for example Claude Desktop) can use the same tools. |
| `mcp_server/tools/telemetry.py` | Read tools: sensors, maintenance history, equipment specs, diagnostics. |
| `mcp_server/tools/knowledge.py` | Read tools: fleet incident search, SOP retrieval (keyword or Hugging Face embeddings), safety protocols. |
| `mcp_server/tools/actions.py` | Draft tools and the spare-parts lookup. Nothing here writes to an external system. |
| `mcp_server/tools/registry.py` | Tool schemas, risk and access metadata, dispatch. |
| `data/` | Synthetic plant data generator, SOP corpus, incident queue, spare-parts catalog. |
| `tests/` | pytest suite (gateway, orchestrator, LLM layer, tools, API) and the end-to-end smoke test. |
| `evals/run_evals.py` | Evaluation harness: verdict, robustness, gateway, latency, LLM usage, LLM-as-judge. Gates CI. |

## Frontend module map (`frontend/`)

| Path | Responsibility |
| --- | --- |
| `app/page.jsx` | Page layout and tab navigation only. |
| `hooks/useInvestigation.js` | Intake state, data loading, starting and resetting a run, streamed events, derived state. |
| `lib/api.js` | Backend calls and the POST-based SSE reader. |
| `lib/investigation.js` | Pure selectors over the event stream (messages per agent, agent states, gateway counters). |
| `lib/agents.js` | Agent display metadata, pipeline order, role descriptions. |
| `lib/report.js` | Markdown and JSON export. |
| `lib/format.js` | Shared display formatters. |
| `components/layout/` | `AppHeader`, `Tabs`. |
| `components/intake/` | `IncidentSelector`: incident queue and new-report form. |
| `components/overview/` | `OverviewTab` (before, during and after a run) and `SafetyBanner`. |
| `components/report/` | `RCAReport`: hypothesis, checklist, CAPA and requisition drafts. |
| `components/agents/` | `AgentsTab` (stepper with previous and next) and `AgentPanel`. |
| `components/gateway/` | `MCPGateway`: audit trail with filters. |
| `components/run/` | `RunDetailsTab`: run summary, engine, LLM trace, exports. |
| `components/ui/` | `Card`, `Badge`, `Button` primitives. |

## Safety model

| Layer | Where | Guarantee |
| --- | --- | --- |
| Tool allow list and per-role permissions | `safety_gateway.py` | An agent can only call the tools its role needs; only Synthesis can draft. |
| Hard limits and required arguments | `safety_gateway.py` | No sensor window over 168 h, no diagnostic without an asset, non-numeric input is rejected, not crashed on. |
| Purchase caps | `safety_gateway.py` | Requisition parts must exist in the catalog, at most 10 per line and $5,000 in total (configurable). |
| Override detection | `safety_gateway.py` | Instructions aimed at safety controls are blocked; plant vocabulary such as "bypass valve" is allowed. |
| Deterministic verdict | `agents/safety.py` | Operator cues can only make the verdict stricter; a model cannot produce `CLEAR_TO_PROCEED`. |
| Draft suppression | `agents/synthesis.py` | No CAPA or requisition is drafted on `DO_NOT_RESTART`. |
| Human sign-off | report checklist | Every draft names its approvers; the engineer is the final decision-maker. |

## How to extend

**Add an MCP tool**
1. Implement it in the matching module in `mcp_server/tools/` (read tools in `telemetry.py` or `knowledge.py`, drafts in `actions.py`).
2. Register it in `registry.py` with a JSON schema, `risk` and `access`.
3. Add it to `ALLOWED_TOOLS` and to the right roles in `ROLE_PERMISSIONS` (`app/safety_gateway.py`), plus any argument checks in `_check`.
4. Add tests in `tests/test_tools.py` and `tests/test_gateway.py`, and an adversarial case in `evals/run_evals.py` if it can act.

**Add an agent**
1. Create `app/agents/<name>.py` subclassing `BaseAgent`: set `role` and `system_prompt`, implement `run()` and `_mock_reason()`.
2. Add the role to `AgentRole` (`app/schemas.py`), to `_AGENT_CLASSES` and the round plan (`app/orchestrator.py`), and its tool permissions to the gateway.
3. Add display metadata in `frontend/lib/agents.js` (`AGENT_META`, `AGENT_ORDER`, `AGENT_ROLE_DETAIL`); the tabs pick it up automatically.

**Add an LLM provider**
Implement the `LLMProvider` protocol in `app/llm/providers.py` (one `complete()` method returning a `Completion`, raising `ProviderError` with `retryable` set), then select it in `build_provider()`. Retries, routing, tracing and structured output come from `LLMClient` for free. Most hosted and self-hosted models already work through `OpenAICompatibleProvider`.

**Add a gateway policy**
Add the check to `SafetyGateway._check()` returning a `GatewayDecision` with a clear reason, then add a blocked case and a benign case to `evals/run_evals.py` so the policy cannot regress into false positives.

## Quality gates

| Check | Command (from `backend/` unless noted) | Runs in CI |
| --- | --- | --- |
| Lint | `ruff check .` | yes |
| Unit and API tests | `python -m pytest` | yes |
| End-to-end smoke test | `python -m tests.smoke_test` | yes |
| Evaluation harness | `python -m evals.run_evals` | yes, fails the build on any regression |
| Frontend build | `npm run build` (in `frontend/`) | yes |

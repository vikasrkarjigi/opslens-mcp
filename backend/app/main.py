"""FastAPI entry-point for OpsLens MCP.

Run with `uvicorn app.main:app` from `backend/`.
"""
from __future__ import annotations

import json
import logging
import time
from functools import cache

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sse_starlette.sse import EventSourceResponse
from starlette.concurrency import iterate_in_threadpool

from .config import DATA_DIR, settings
from .feedback import FeedbackStore
from .mcp_client import build_client
from .metrics import RunMetrics
from .orchestrator import Orchestrator
from .schemas import Feedback, IncidentRequest, RCAReport, StreamEvent

log = logging.getLogger("opslens")

app = FastAPI(title=settings.app_name, version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=settings.cors_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_orchestrator = Orchestrator()
_client = build_client()
_metrics = RunMetrics(window=settings.metrics_window)
_feedback = FeedbackStore(settings.feedback_path)


@cache
def _read_json(name: str) -> list[dict]:
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "app": settings.app_name,
        "mock_llm": settings.use_mock_llm,
        "llm_provider": settings.resolved_provider,
        "llm_model": None if settings.use_mock_llm else settings.default_model,
        "tool_count": len(_client.list_tools()),
    }


@app.get("/tools")
def list_tools() -> list[dict]:
    return _client.list_tools()


@app.get("/assets")
def list_assets() -> list[dict]:
    return _read_json("assets.json")


@app.get("/incidents")
def list_incidents() -> list[dict]:
    """Hand-curated demo incidents shown in the UI's incident selector."""
    return _read_json("demo_incidents.json")


@app.post("/rca", response_model=RCAReport)
def run_rca(req: IncidentRequest) -> RCAReport:
    t0 = time.perf_counter()
    try:
        report = _orchestrator.run(req)
    except Exception as e:
        _metrics.record_failure()
        log.exception("orchestrator failure")
        raise HTTPException(500, f"orchestrator failure: {e}") from e
    _metrics.record(report, wall_ms=(time.perf_counter() - t0) * 1000)
    return report


@app.post("/rca/stream")
async def run_rca_stream(req: IncidentRequest):
    """Stream every agent step + tool call to the UI as Server-Sent Events.

    The orchestrator is synchronous (LLM and tool calls block), so it is
    iterated in a worker thread to keep the event loop free for other
    requests while a run is in progress.
    """

    async def event_gen():
        t0 = time.perf_counter()
        try:
            async for event in iterate_in_threadpool(_orchestrator.run_stream(req)):
                if event.type == "report_ready":
                    _metrics.record(RCAReport.model_validate(event.payload), wall_ms=(time.perf_counter() - t0) * 1000)
                yield _sse(event)
        except Exception as e:
            _metrics.record_failure()
            log.exception("orchestrator failure during stream")
            yield _sse(StreamEvent(type="error", payload={"message": f"orchestrator failure: {e}"}))

    return EventSourceResponse(event_gen())


def _sse(event: StreamEvent) -> dict:
    return {"event": event.type, "data": json.dumps(event.payload, default=str)}


@app.get("/metrics")
def metrics() -> dict:
    """Aggregates over recent runs: verdicts, gateway blocks, LLM usage, latency."""
    return {**_metrics.snapshot(), "feedback": _feedback.summary()}


@app.post("/feedback", status_code=201)
def submit_feedback(fb: Feedback) -> dict:
    """Record an operator's judgement of a finished RCA."""
    return _feedback.add(fb)


@app.get("/feedback/summary")
def feedback_summary() -> dict:
    return _feedback.summary()


# convenience: a minimal demo incident so curl-style smoke tests work.
@app.get("/demo")
def demo() -> RCAReport:
    return _orchestrator.run(
        IncidentRequest(
            incident_id="DEMO-001",
            asset_id="PUMP-204",
            description="Operator reports rising vibration and bearing temperature on drive end.",
        )
    )

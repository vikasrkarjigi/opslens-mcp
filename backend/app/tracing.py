"""Lightweight LLM observability for OpsLens.

Every Claude call made by an agent is recorded as an `LLMSpan` with the
agent role, model, latency, token usage and outcome (ok / error / mock).
The orchestrator resets the tracer at the start of each RCA run and
attaches the spans to the final report, so the same data is available to
the UI, the Markdown export and the evaluation harness.

The format is intentionally flat so spans can be shipped to any tracing
backend (Langfuse, OpenTelemetry, a log pipeline) without reshaping.
"""
from __future__ import annotations

import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from typing import Iterator


@dataclass
class LLMSpan:
    agent: str
    model: str
    status: str = "ok"  # ok | error | mock
    latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    error: str | None = None
    started_at: float = field(default_factory=time.time)


class LLMTracer:
    def __init__(self) -> None:
        self.spans: list[LLMSpan] = []

    def reset(self) -> None:
        self.spans = []

    @contextmanager
    def span(self, agent: str, model: str) -> Iterator[LLMSpan]:
        s = LLMSpan(agent=agent, model=model)
        t0 = time.perf_counter()
        try:
            yield s
        finally:
            s.latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            self.spans.append(s)

    def summary(self) -> dict:
        live = [s for s in self.spans if s.status != "mock"]
        return {
            "llm_calls": len(live),
            "errors": sum(1 for s in live if s.status == "error"),
            "input_tokens": sum(s.input_tokens for s in live),
            "output_tokens": sum(s.output_tokens for s in live),
            "llm_latency_ms": round(sum(s.latency_ms for s in live), 2),
        }

    def export(self) -> list[dict]:
        return [asdict(s) for s in self.spans]


tracer = LLMTracer()

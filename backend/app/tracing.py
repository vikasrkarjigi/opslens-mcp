"""Lightweight LLM observability for OpsLens.

Every LLM call made by an agent is recorded as an `LLMSpan` with the agent
role, provider, model, latency, token usage, cost and outcome (ok / error).
The orchestrator creates one `LLMTracer` per RCA run and attaches its spans
to the final report, so the same data is available to the UI, the Markdown
export, `/metrics` and the evaluation harness. Concurrent runs never share
a tracer.

The format is intentionally flat so spans can be shipped to any tracing
backend (Langfuse, OpenTelemetry, a log pipeline) without reshaping; set
TRACE_LOG_PATH to append every span to a JSONL file.
"""
from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path

_FILE_LOCK = threading.Lock()


@dataclass
class LLMSpan:
    agent: str
    model: str
    provider: str = "anthropic"
    status: str = "ok"  # ok | error
    latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    attempts: int = 1
    error: str | None = None
    started_at: float = field(default_factory=time.time)


class LLMTracer:
    def __init__(
        self,
        run_id: str = "",
        pricing: dict[str, tuple[float, float]] | None = None,
        log_path: Path | None = None,
    ) -> None:
        self.run_id = run_id
        self.pricing = pricing or {}
        self.log_path = log_path
        self.spans: list[LLMSpan] = []

    def cost(self, model: str, input_tokens: int, output_tokens: int) -> float:
        in_price, out_price = self.pricing.get(model, (0.0, 0.0))
        return round((input_tokens * in_price + output_tokens * out_price) / 1_000_000, 6)

    @contextmanager
    def span(self, agent: str, model: str, provider: str = "anthropic") -> Iterator[LLMSpan]:
        s = LLMSpan(agent=agent, model=model, provider=provider)
        t0 = time.perf_counter()
        try:
            yield s
        finally:
            s.latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            s.cost_usd = self.cost(model, s.input_tokens, s.output_tokens)
            self.spans.append(s)
            self._write(s)

    def _write(self, s: LLMSpan) -> None:
        if not self.log_path:
            return
        line = json.dumps({"run_id": self.run_id, **asdict(s)})
        with _FILE_LOCK, open(self.log_path, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    def summary(self) -> dict:
        return {
            "llm_calls": len(self.spans),
            "errors": sum(1 for s in self.spans if s.status == "error"),
            "input_tokens": sum(s.input_tokens for s in self.spans),
            "output_tokens": sum(s.output_tokens for s in self.spans),
            "llm_latency_ms": round(sum(s.latency_ms for s in self.spans), 2),
            "cost_usd": round(sum(s.cost_usd for s in self.spans), 6),
        }

    def export(self) -> list[dict]:
        return [asdict(s) for s in self.spans]

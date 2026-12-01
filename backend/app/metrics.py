"""In-memory production metrics over recent RCA runs, served at GET /metrics.

Keeps a bounded window of per-run summaries (no unbounded growth on a
long-lived server) and aggregates the numbers an on-call engineer needs:
verdict mix, gateway blocks, LLM calls/errors/tokens/cost and latency.
"""
from __future__ import annotations

import threading
from collections import Counter, deque
from typing import Any

from .schemas import RCAReport


def _percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    idx = max(0, int(round(pct * len(sorted_values))) - 1)
    return round(sorted_values[idx], 2)


class RunMetrics:
    def __init__(self, window: int = 200) -> None:
        self._runs: deque[dict[str, Any]] = deque(maxlen=window)
        self._lock = threading.Lock()
        self._total_runs = 0
        self._total_failures = 0

    def record(self, report: RCAReport, wall_ms: float) -> None:
        blocked = sum(1 for t in report.tool_log if not t.approved)
        row = {
            "verdict": report.safety.status,
            "wall_ms": wall_ms,
            "tool_calls": len(report.tool_log),
            "blocked": blocked,
            "capa_drafted": report.capa_draft is not None,
            "requisition_drafted": report.parts_requisition is not None,
            **{f"llm_{k}": v for k, v in report.llm_summary.items()},
        }
        with self._lock:
            self._runs.append(row)
            self._total_runs += 1

    def record_failure(self) -> None:
        with self._lock:
            self._total_failures += 1

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            runs = list(self._runs)
            total, failures = self._total_runs, self._total_failures
        latencies = sorted(r["wall_ms"] for r in runs)
        llm_calls = sum(r.get("llm_llm_calls", 0) for r in runs)
        llm_errors = sum(r.get("llm_errors", 0) for r in runs)
        return {
            "runs_total": total,
            "runs_failed": failures,
            "window": len(runs),
            "verdicts": dict(Counter(r["verdict"] for r in runs)),
            "tool_calls": sum(r["tool_calls"] for r in runs),
            "tool_calls_blocked": sum(r["blocked"] for r in runs),
            "capa_drafted": sum(r["capa_drafted"] for r in runs),
            "requisitions_drafted": sum(r["requisition_drafted"] for r in runs),
            "latency_ms": {"p50": _percentile(latencies, 0.5), "p95": _percentile(latencies, 0.95)},
            "llm": {
                "calls": llm_calls,
                "errors": llm_errors,
                "error_rate": round(llm_errors / llm_calls, 4) if llm_calls else 0.0,
                "input_tokens": sum(r.get("llm_input_tokens", 0) for r in runs),
                "output_tokens": sum(r.get("llm_output_tokens", 0) for r in runs),
                "cost_usd": round(sum(r.get("llm_cost_usd", 0.0) for r in runs), 6),
            },
        }

"""Operator feedback loop.

Engineers mark a finished RCA's verdict and top hypothesis as right or
wrong. Feedback is appended to a JSONL file so it can be reviewed and
promoted into the evaluation golden set, and summarised at
GET /feedback/summary.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .schemas import Feedback


class FeedbackStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()

    def add(self, fb: Feedback) -> dict[str, Any]:
        row = {**fb.model_dump(), "received_at": datetime.now(timezone.utc).isoformat()}
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
        return row

    def _rows(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        rows = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue  # a torn line must not break the summary
        return rows

    def summary(self) -> dict[str, Any]:
        rows = self._rows()

        def rate(key: str) -> float | None:
            rated = [r[key] for r in rows if r.get(key) is not None]
            return round(sum(rated) / len(rated), 4) if rated else None

        return {
            "count": len(rows),
            "verdict_accuracy": rate("verdict_correct"),
            "hypothesis_accuracy": rate("hypothesis_correct"),
        }

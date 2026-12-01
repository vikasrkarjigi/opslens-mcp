"""Read-only telemetry tools: sensors, maintenance history, specs, diagnostics."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pandas as pd

from ._store import load_json, load_sensors

SENSOR_METRICS = ["temperature_c", "vibration_mm_s", "current_a", "pressure_bar", "flow_m3h"]


def query_sensor_data(asset_id: str, hours: int = 72, metrics: list[str] | None = None) -> dict[str, Any]:
    """Return summary statistics + recent samples for the given asset."""
    df = load_sensors()
    sub = df[df["asset_id"] == asset_id].copy()
    if sub.empty:
        return {"error": f"unknown asset_id {asset_id}", "asset_id": asset_id}

    cutoff = sub["timestamp"].max() - pd.Timedelta(hours=hours)
    window = sub[sub["timestamp"] >= cutoff]

    numeric = [m for m in SENSOR_METRICS if m in metrics] if metrics else list(SENSOR_METRICS)

    stats = {}
    for col in numeric:
        baseline = sub[col].iloc[: max(1, len(sub) - 72)]
        recent = window[col]
        stats[col] = {
            "baseline_mean": round(float(baseline.mean()), 3),
            "baseline_std": round(float(baseline.std()), 3),
            "recent_mean": round(float(recent.mean()), 3),
            "recent_max": round(float(recent.max()), 3),
            "delta_pct": round(float((recent.mean() - baseline.mean()) / max(abs(baseline.mean()), 1e-6) * 100), 2),
        }

    samples = window.tail(12)[["timestamp", *numeric]].to_dict(orient="records")
    for s in samples:
        s["timestamp"] = s["timestamp"].isoformat()

    return {
        "asset_id": asset_id,
        "window_hours": hours,
        "stats": stats,
        "recent_samples": samples,
    }


def get_maintenance_history(asset_id: str) -> dict[str, Any]:
    history = load_json("maintenance_history.json").get(asset_id, [])
    quality = [q for q in load_json("quality_records.json") if q.get("asset_id") == asset_id]
    return {
        "asset_id": asset_id,
        "entries": history,
        "count": len(history),
        "quality_records": quality,
    }


def fetch_equipment_specs(asset_id: str) -> dict[str, Any]:
    for a in load_json("assets.json"):
        if a["asset_id"] == asset_id:
            return a
    return {"error": f"unknown asset_id {asset_id}"}


def run_diagnostic_check(asset_id: str) -> dict[str, Any]:
    """Apply rule-based diagnostics over the latest sensor window vs. specs."""
    specs = fetch_equipment_specs(asset_id)
    if "error" in specs:
        return specs
    snap = query_sensor_data(asset_id, hours=24)
    findings: list[dict[str, Any]] = []

    s = snap.get("stats", {})
    sp = specs.get("specs", {})

    def _flag(metric: str, recent: float, limit: float, kind: str) -> None:
        if recent is None or limit is None:
            return
        ratio = recent / limit
        if ratio >= 0.9:
            findings.append(
                {
                    "metric": metric,
                    "recent": recent,
                    "limit": limit,
                    "ratio": round(ratio, 3),
                    "severity": "critical" if ratio >= 1.0 else "warning",
                    "kind": kind,
                }
            )

    if "temperature_c" in s and "max_temp_c" in sp:
        _flag("temperature_c", s["temperature_c"]["recent_max"], sp["max_temp_c"], "thermal")
    if "vibration_mm_s" in s and "max_vibration_mm_s" in sp:
        _flag("vibration_mm_s", s["vibration_mm_s"]["recent_max"], sp["max_vibration_mm_s"], "mechanical")
    if "current_a" in s and "rated_current_a" in sp:
        _flag("current_a", s["current_a"]["recent_max"], sp["rated_current_a"] * 1.1, "electrical")

    return {
        "asset_id": asset_id,
        "asset_class": specs.get("class"),
        "findings": findings,
        "stats_snapshot": s,
        "ran_at": datetime.now(timezone.utc).isoformat(),
    }

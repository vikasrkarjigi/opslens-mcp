"""Data Agent: reports what the sensors and maintenance log say. No speculation."""
from __future__ import annotations

from typing import Any

from ..schemas import AgentMessage, AgentRole
from .base import AgentContext, BaseAgent


class DataAgent(BaseAgent):
    role = AgentRole.DATA
    system_prompt = (
        "You are the Data Agent. You only report what the sensors and the "
        "maintenance log actually say. You never speculate about causes."
    )

    def run(self, ctx: AgentContext, round_num: int) -> AgentMessage:
        sensors = self.call_tool("query_sensor_data", asset_id=ctx.asset_id, hours=72)
        specs = self.call_tool("fetch_equipment_specs", asset_id=ctx.asset_id)
        maint = self.call_tool("get_maintenance_history", asset_id=ctx.asset_id)
        evidence = {"sensors": sensors.result, "specs": specs.result, "maintenance": maint.result}
        ctx.shared_findings["data"] = evidence

        confidence = 0.85 if isinstance(sensors.result, dict) and "stats" in (sensors.result or {}) else 0.4
        return AgentMessage(
            role=self.role,
            round=round_num,
            content=self.reason(ctx, evidence),
            tool_calls=[sensors, specs, maint],
            confidence=confidence,
        )

    def _mock_reason(self, ctx: AgentContext, evidence: dict[str, Any]) -> str:
        stats = (evidence.get("sensors") or {}).get("stats", {})
        lines = ["Sensor delta vs baseline (last 72h):"]
        for metric, s in stats.items():
            lines.append(f"  - {metric}: recent_mean={s['recent_mean']} (Δ {s['delta_pct']}%)")
        spec = evidence.get("specs") or {}
        lines.append(
            f"Asset class: {spec.get('class', 'unknown')} ({spec.get('manufacturer', '?')} {spec.get('model', '?')})"
        )
        maint = (evidence.get("maintenance") or {}).get("entries", [])
        if maint:
            lines.append(f"Most recent work-order: {maint[-1]['date']} - {maint[-1]['action']} [{maint[-1]['status']}]")
        return "\n".join(lines)

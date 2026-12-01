"""Pattern Agent: matches the anomaly against fleet incident history."""
from __future__ import annotations

from typing import Any

from ..schemas import AgentMessage, AgentRole
from .base import AgentContext, BaseAgent


class PatternAgent(BaseAgent):
    role = AgentRole.PATTERN
    system_prompt = (
        "You are the Pattern Agent. You compare current sensor anomalies against "
        "the fleet incident history and identify the closest analogues."
    )

    def run(self, ctx: AgentContext, round_num: int) -> AgentMessage:
        diag = self.call_tool("run_diagnostic_check", asset_id=ctx.asset_id)
        # Build a query from operator description + flagged metrics
        findings = (diag.result or {}).get("findings", []) if isinstance(diag.result, dict) else []
        query = " ".join([ctx.description] + [f["metric"] for f in findings])
        matches = self.call_tool(
            "search_incident_database",
            query=query,
            asset_class=(ctx.shared_findings.get("data", {}).get("specs") or {}).get("class"),
        )
        evidence = {"diagnostic": diag.result, "historical_matches": matches.result}
        ctx.shared_findings["pattern"] = evidence
        return AgentMessage(
            role=self.role,
            round=round_num,
            content=self.reason(ctx, evidence),
            tool_calls=[diag, matches],
            confidence=min(0.4 + 0.15 * len(findings), 0.9),
        )

    def _mock_reason(self, ctx: AgentContext, evidence: dict[str, Any]) -> str:
        lines = ["Diagnostic findings:"]
        for f in (evidence.get("diagnostic") or {}).get("findings", []):
            lines.append(f"  - {f['metric']} {f['recent']} vs limit {f['limit']} ({f['severity']})")
        matches = (evidence.get("historical_matches") or {}).get("matches", [])
        if matches:
            lines.append("Closest historical analogues:")
            for m in matches[:3]:
                lines.append(f"  - {m['incident_id']}: {m['root_cause']}")
        else:
            lines.append("No close historical analogue - treat as novel.")
        return "\n".join(lines)

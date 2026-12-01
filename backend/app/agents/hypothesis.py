"""Hypothesis Agent: proposes 2-3 candidate root causes with likelihoods.

Hypotheses are built deterministically from historical analogues and
diagnostic flags so every one is grounded in retrieved evidence; the LLM
writes the reasoning around them.
"""
from __future__ import annotations

from typing import Any

from ..schemas import AgentMessage, AgentRole, Hypothesis
from .base import AgentContext, BaseAgent


class HypothesisAgent(BaseAgent):
    role = AgentRole.HYPOTHESIS
    system_prompt = (
        "You are the Hypothesis Agent. You propose 2-3 candidate root causes "
        "with explicit likelihoods and the evidence that would falsify each."
    )

    def run(self, ctx: AgentContext, round_num: int) -> AgentMessage:
        # No fresh tool call usually needed - reason over shared findings.
        evidence = {"shared": ctx.shared_findings}
        bullets = self.reason(ctx, evidence)
        ctx.shared_findings["hypotheses"] = self.build_hypotheses(ctx)
        return AgentMessage(role=self.role, round=round_num, content=bullets, confidence=0.7)

    def build_hypotheses(self, ctx: AgentContext) -> list[dict[str, Any]]:
        pattern = ctx.shared_findings.get("pattern") or {}
        diag = pattern.get("diagnostic") or {}
        matches = (pattern.get("historical_matches") or {}).get("matches", [])
        hyps: list[dict[str, Any]] = []
        seen: set[str] = set()
        for m in matches[:3]:
            cause = m["root_cause"]
            if cause in seen:
                continue
            seen.add(cause)
            hyps.append(
                Hypothesis(
                    summary=cause,
                    likelihood=round(0.65 - 0.15 * len(hyps), 2),
                    evidence=[f"matches {m['incident_id']} on {', '.join(m['symptoms'])}"]
                    + [f"diagnostic flag: {f['metric']} ({f['severity']})" for f in diag.get("findings", [])][:2],
                    contradicting_evidence=[],
                ).model_dump()
            )
        if not hyps:
            hyps.append(
                Hypothesis(
                    summary="Unknown - insufficient analogues; recommend on-site inspection.",
                    likelihood=0.4,
                    evidence=["no strong historical match"],
                ).model_dump()
            )
        return hyps

    def _mock_reason(self, ctx: AgentContext, evidence: dict[str, Any]) -> str:
        hyps = self.build_hypotheses(ctx)
        return "\n".join(f"H{i+1} (p={h['likelihood']}): {h['summary']}" for i, h in enumerate(hyps))

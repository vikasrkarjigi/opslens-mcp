"""Synthesis Agent: writes the RCA report and produces the drafts.

Drafts (CAPA and spare-parts purchase requisition) are only produced when
the Safety Critic permits restart planning. Both are DRAFT-only tools, and
the Safety Gateway caps the requisition's quantity and total cost.
"""
from __future__ import annotations

from typing import Any

from ..schemas import AgentMessage, AgentRole, ToolCall
from .base import AgentContext, BaseAgent


class SynthesisAgent(BaseAgent):
    role = AgentRole.SYNTHESIS
    system_prompt = (
        "You are the Synthesis Agent. You produce the final RCA report. You "
        "MUST list known unknowns and you MUST NOT contradict the Safety Critic."
    )

    def run(self, ctx: AgentContext, round_num: int) -> AgentMessage:
        evidence = ctx.shared_findings
        # Publish the structured known-unknowns list BEFORE producing narrative
        # so that the orchestrator-built checklist and the synthesis agent's
        # bullets are derived from the exact same source.
        ctx.shared_findings["known_unknowns"] = self.known_unknowns(evidence)
        bullets = self.reason(ctx, evidence)

        tool_calls: list[ToolCall] = []
        verdict = ctx.shared_findings.get("safety_verdict") or {}
        hyps = ctx.shared_findings.get("hypotheses") or []
        if verdict.get("status") != "DO_NOT_RESTART" and hyps:
            tool_calls += self._draft_capa(ctx, hyps[0])
            tool_calls += self._draft_requisition(ctx, hyps[0])

        return AgentMessage(
            role=self.role,
            round=round_num,
            content=bullets,
            tool_calls=tool_calls,
            confidence=self.overall_confidence(ctx),
        )

    # ------- drafts -------
    def _draft_capa(self, ctx: AgentContext, top: dict[str, Any]) -> list[ToolCall]:
        capa = self.call_tool("generate_capa_draft", incident_id=ctx.incident_id, root_cause=top["summary"])
        if capa.approved and isinstance(capa.result, dict):
            ctx.shared_findings["capa_draft"] = capa.result
        return [capa]

    def _draft_requisition(self, ctx: AgentContext, top: dict[str, Any]) -> list[ToolCall]:
        """Check spare-parts stock for the top hypothesis; draft a PR for any shortfall."""
        parts = self.call_tool("check_spare_parts", asset_id=ctx.asset_id, root_cause=top["summary"])
        calls = [parts]
        shortfall = (parts.result or {}).get("shortfall", []) if isinstance(parts.result, dict) else []
        if not (parts.approved and shortfall):
            return calls
        pr = self.call_tool(
            "draft_purchase_requisition",
            incident_id=ctx.incident_id,
            lines=shortfall,
            justification=f"Spare parts for RCA {ctx.incident_id}: {top['summary']}",
        )
        calls.append(pr)
        if pr.approved and isinstance(pr.result, dict) and "error" not in pr.result:
            ctx.shared_findings["parts_requisition"] = pr.result
        return calls

    # ------- scoring -------
    def overall_confidence(self, ctx: AgentContext) -> float:
        hyps = ctx.shared_findings.get("hypotheses") or []
        if not hyps:
            return 0.3
        top = max(h["likelihood"] for h in hyps)
        # Penalise if no diagnostic findings supported the top hypothesis
        diag = (ctx.shared_findings.get("pattern") or {}).get("diagnostic") or {}
        if not diag.get("findings"):
            top *= 0.7
        return round(min(top, 0.92), 2)

    def known_unknowns(self, evidence: dict[str, Any]) -> list[str]:
        """Single source of truth for what the system flags as a known unknown.

        Used by the narrative and by the orchestrator's checklist builder so
        the agent's reasoning text and the report's `known_unknowns` field can
        never disagree.
        """
        unknowns: list[str] = []
        pattern = evidence.get("pattern") or {}
        if not (pattern.get("historical_matches") or {}).get("matches"):
            unknowns.append("No historical analogue in fleet database.")
        if not (pattern.get("diagnostic") or {}).get("findings"):
            unknowns.append("No design-limit excursions detected; symptom may be sub-threshold drift.")
        return unknowns

    def _mock_reason(self, ctx: AgentContext, evidence: dict[str, Any]) -> str:
        hyps = ctx.shared_findings.get("hypotheses") or []
        if not hyps:
            return "Insufficient data to synthesise a root cause - escalate to on-site engineer."
        top = hyps[0]
        out = [f"Top root cause (p={top['likelihood']}): {top['summary']}"]
        if len(hyps) > 1:
            out.append("Alternatives:")
            out.extend(f"  - p={h['likelihood']}: {h['summary']}" for h in hyps[1:])
        unknowns = self.known_unknowns(evidence)
        if unknowns:
            out.append("Known unknowns:")
            out.extend(f"  - {u}" for u in unknowns)
        return "\n".join(out)

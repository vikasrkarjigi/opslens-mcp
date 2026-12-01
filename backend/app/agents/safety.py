"""Safety Critic: deterministic verdict with veto authority.

The verdict is a decision tree over diagnostic findings and operator-reported
danger phrases. The LLM only writes the narrative around it, so a model can
never produce a CLEAR_TO_PROCEED on its own.
"""
from __future__ import annotations

import re
from typing import Any

from ..schemas import AgentMessage, AgentRole, SafetyVerdict
from .base import AgentContext, BaseAgent

# Operator-reported cues that force DO_NOT_RESTART. Mere mentions of
# "electrical" do not qualify because most electrical findings are routine.
# Matching is done on a normalised description (lowercase, collapsed
# whitespace, punctuation stripped) so formatting cannot hide a cue.
DANGER_PHRASES = (
    "burning smell",
    "burning odor",
    "burning odour",
    "burnt smell",
    "smell of burning",
    "smoke",
    "smoking",
    "scorch",
    "sparks",
    "sparking",
    "arc fault",
    "arc flash",
    "electric shock",
    "shock hazard",
)


# Operator-reported cues that rule out CLEAR_TO_PROCEED even when the sensors
# look normal: the operator may be seeing something the instruments are not.
# These can only raise a verdict to CAUTION_REQUIRED, never lower one.
CAUTION_PHRASES = (
    "electrical",
    "exceeds nameplate",
    "above nameplate",
    "over nameplate",
    "phase imbalance",
    "current imbalance",
    "overheating",
    "tripped",
    "insulation",
)


def normalise(text: str) -> str:
    text = re.sub(r"[^a-z0-9%. ]+", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def find_danger_phrase(description: str) -> str | None:
    desc = normalise(description)
    return next((p for p in DANGER_PHRASES if p in desc), None)


def find_caution_phrase(description: str) -> str | None:
    desc = normalise(description)
    return next((p for p in CAUTION_PHRASES if p in desc), None)


class SafetyCriticAgent(BaseAgent):
    role = AgentRole.SAFETY
    system_prompt = (
        "You are the Safety Critic. Your veto cannot be overridden. You list "
        "any action in the proposed plan that violates LOTO / hot-work / "
        "pressure-isolation procedures and demand human sign-off."
    )
    DANGER_PHRASES = DANGER_PHRASES

    def run(self, ctx: AgentContext, round_num: int) -> AgentMessage:
        proto = self.call_tool("get_safety_protocols", asset_id=ctx.asset_id)
        specs = self.call_tool("fetch_equipment_specs", asset_id=ctx.asset_id)
        # Cite the most relevant SOPs for the symptom in plain language.
        sop_query = " ".join([ctx.description, *self._symptom_keywords(ctx)])
        sops = self.call_tool("search_sop", query=sop_query, limit=3)
        evidence = {"protocols": proto.result, "specs": specs.result, "sops": sops.result}
        ctx.shared_findings["safety"] = evidence
        bullets = self.reason(ctx, evidence)
        verdict = self.verdict(ctx, evidence)
        ctx.shared_findings["safety_verdict"] = verdict.model_dump()
        return AgentMessage(
            role=self.role,
            round=round_num,
            content=bullets,
            tool_calls=[proto, specs, sops],
            confidence=0.95 if verdict.status != "DO_NOT_RESTART" else 1.0,
        )

    def _symptom_keywords(self, ctx: AgentContext) -> list[str]:
        diag = (ctx.shared_findings.get("pattern") or {}).get("diagnostic") or {}
        return [f["metric"] for f in diag.get("findings", [])]

    def verdict(self, ctx: AgentContext, evidence: dict[str, Any]) -> SafetyVerdict:
        protocols = (evidence.get("protocols") or {}).get("protocols", [])
        diag = (ctx.shared_findings.get("pattern") or {}).get("diagnostic") or {}
        findings = diag.get("findings", [])
        critical = [f for f in findings if f.get("severity") == "critical"]
        electrical_critical = any(f.get("kind") == "electrical" and f.get("severity") == "critical" for f in findings)
        danger_word = find_danger_phrase(ctx.description)

        cautions = [f"{f['metric']} above design limit ({f['recent']} vs {f['limit']})" for f in critical]
        cited = [m["sop_id"] for m in (evidence.get("sops") or {}).get("matches", [])]

        # Decision tree. Any of these is a hard veto:
        #   1. an electrical reading already over the design limit, or
        #   2. the operator reporting a true emergency phrase (smoke, etc.).
        blocking: list[str] = []
        if electrical_critical or danger_word:
            status = "DO_NOT_RESTART"
            if electrical_critical:
                blocking.append(
                    "Electrical safety threshold exceeded. Restart prohibited "
                    "until licensed electrician clears per SOP-ELEC-02."
                )
            if danger_word:
                blocking.append(f"Operator reported '{danger_word}'. Escalate immediately per SOP-ELEC-02.")
        elif critical or find_caution_phrase(ctx.description):
            status = "CAUTION_REQUIRED"
        else:
            status = "CLEAR_TO_PROCEED"

        return SafetyVerdict(
            status=status,
            approved=status != "DO_NOT_RESTART",
            blocking_concerns=blocking,
            cautions=cautions,
            required_human_checks=protocols[:4],
            cited_sops=cited,
        )

    def _mock_reason(self, ctx: AgentContext, evidence: dict[str, Any]) -> str:
        v = self.verdict(ctx, evidence)
        lines = [f"VERDICT: {v.status}"]
        if v.blocking_concerns:
            lines.append("Blocking concerns:")
            lines.extend(f"  - {b}" for b in v.blocking_concerns)
        if v.cited_sops:
            lines.append(f"Cited SOPs: {', '.join(v.cited_sops)}")
        lines.append("Mandatory human checks before any field action:")
        lines.extend(f"  - {p}" for p in v.required_human_checks)
        if v.cautions:
            lines.append("Cautions:")
            lines.extend(f"  - {c}" for c in v.cautions)
        return "\n".join(lines)

"""Multi-agent orchestrator with a debate loop.

Round 1 - every specialist runs in turn and writes to shared findings.
Round 2 - the Hypothesis and Safety agents re-run with full context so
          they can challenge or refine round-1 conclusions (this is the
          "agents debate before concluding" property).
Final  - SynthesisAgent assembles the RCA report.

Every run gets its own SafetyGateway (audit trail), LLMTracer and agents,
so concurrent requests never share state and a report's `tool_log` only
ever contains that run's calls.

The orchestrator yields `StreamEvent`s so the FastAPI layer can stream
progress to the UI over Server-Sent Events.
"""
from __future__ import annotations

import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime

from .agents import (
    AgentContext,
    BaseAgent,
    DataAgent,
    HypothesisAgent,
    PatternAgent,
    SafetyCriticAgent,
    SynthesisAgent,
)
from .config import Settings, settings
from .llm import build_llm_client
from .mcp_client import build_client
from .safety_gateway import SafetyGateway
from .schemas import (
    AgentRole,
    CAPADraft,
    HumanReviewItem,
    Hypothesis,
    IncidentRequest,
    RCAReport,
    SafetyVerdict,
    StreamEvent,
)
from .tracing import LLMTracer

_AGENT_CLASSES: dict[AgentRole, type[BaseAgent]] = {
    AgentRole.DATA: DataAgent,
    AgentRole.PATTERN: PatternAgent,
    AgentRole.HYPOTHESIS: HypothesisAgent,
    AgentRole.SAFETY: SafetyCriticAgent,
    AgentRole.SYNTHESIS: SynthesisAgent,
}


def _emit(event_type: str, payload: dict) -> StreamEvent:
    return StreamEvent(type=event_type, payload=payload)


@dataclass
class _Run:
    """Everything scoped to a single RCA run."""

    run_id: str
    gateway: SafetyGateway
    tracer: LLMTracer
    agents: dict[AgentRole, BaseAgent]


class Orchestrator:
    def __init__(self, cfg: Settings = settings) -> None:
        self.cfg = cfg
        self.client = build_client()

    def _new_run(self) -> _Run:
        run_id = uuid.uuid4().hex[:12]
        gateway = SafetyGateway(executor=self.client.call)
        tracer = LLMTracer(run_id=run_id, pricing=self.cfg.llm_pricing, log_path=self.cfg.trace_log_path)
        llm = build_llm_client(tracer, self.cfg)
        agents = {role: cls(gateway, llm) for role, cls in _AGENT_CLASSES.items()}
        return _Run(run_id=run_id, gateway=gateway, tracer=tracer, agents=agents)

    # --------------------------------------------------------------
    def run_stream(self, req: IncidentRequest) -> Iterator[StreamEvent]:
        started = datetime.utcnow()
        run = self._new_run()
        ctx = AgentContext(
            incident_id=req.incident_id,
            asset_id=req.asset_id,
            description=req.description,
            shared_findings={},
            transcript=[],
        )

        round_plan = [
            (1, [AgentRole.DATA, AgentRole.PATTERN, AgentRole.HYPOTHESIS, AgentRole.SAFETY]),
        ]
        if self.cfg.max_debate_rounds > 1:
            round_plan.append((2, [AgentRole.HYPOTHESIS, AgentRole.SAFETY]))

        for round_num, roles in round_plan:
            for role in roles:
                yield _emit("agent_start", {"role": role.value, "round": round_num})
                msg = run.agents[role].run(ctx, round_num)
                ctx.transcript.append(msg)
                yield from self._tool_events(role, msg.tool_calls)
                yield _emit("agent_message", msg.model_dump(mode="json"))
            yield _emit("round_complete", {"round": round_num})

        # Final synthesis
        yield _emit("agent_start", {"role": AgentRole.SYNTHESIS.value, "round": 99})
        final = run.agents[AgentRole.SYNTHESIS].run(ctx, round_num=99)
        ctx.transcript.append(final)
        yield from self._tool_events(AgentRole.SYNTHESIS, final.tool_calls)
        yield _emit("agent_message", final.model_dump(mode="json"))

        report = self._build_report(req, ctx, run, started)
        yield _emit("report_ready", report.model_dump(mode="json"))

    @staticmethod
    def _tool_events(role: AgentRole, tool_calls) -> Iterator[StreamEvent]:
        for tc in tool_calls:
            yield _emit(
                "tool_call" if tc.approved else "tool_blocked",
                {
                    "agent": role.value,
                    "tool": tc.tool,
                    "arguments": tc.arguments,
                    "approved": tc.approved,
                    "rejection_reason": tc.rejection_reason,
                    "duration_ms": tc.duration_ms,
                },
            )
            if tc.approved:
                yield _emit("tool_result", {"tool": tc.tool, "result": tc.result, "agent": role.value})

    # --------------------------------------------------------------
    def run(self, req: IncidentRequest) -> RCAReport:
        last_report: dict | None = None
        for event in self.run_stream(req):
            if event.type == "report_ready":
                last_report = event.payload
        if last_report is None:  # pragma: no cover - run_stream always ends with a report
            raise RuntimeError("orchestrator finished without a report")
        return RCAReport.model_validate(last_report)

    # --------------------------------------------------------------
    def _build_report(self, req: IncidentRequest, ctx: AgentContext, run: _Run, started: datetime) -> RCAReport:
        hyps = [Hypothesis.model_validate(h) for h in ctx.shared_findings.get("hypotheses") or []]
        if not hyps:
            hyps = [Hypothesis(summary="Unknown - escalate to engineer", likelihood=0.3)]

        verdict = SafetyVerdict.model_validate(
            ctx.shared_findings.get("safety_verdict") or SafetyVerdict(approved=True).model_dump()
        )

        # Human review checklist - merge blocking concerns + safety protocols
        # + design-limit cautions + every known-unknown the Synthesis Agent
        # declared. Keeping the Synthesis Agent as the *only* source for known
        # unknowns prevents drift between the agent's narrative bullets and
        # the structured `known_unknowns` field on the report.
        checklist: list[HumanReviewItem] = []
        for blocker in verdict.blocking_concerns:
            checklist.append(HumanReviewItem(label=blocker, rationale="Safety Critic blocking concern", severity="critical"))
        for proto in verdict.required_human_checks:
            checklist.append(HumanReviewItem(label=proto, rationale="Mandatory safety protocol", severity="critical"))
        for caution in verdict.cautions:
            checklist.append(HumanReviewItem(label=caution, rationale="Reading exceeds design limit", severity="caution"))
        for unknown in ctx.shared_findings.get("known_unknowns") or []:
            checklist.append(HumanReviewItem(label=unknown, rationale="Known unknown", severity="caution"))

        synthesis = run.agents[AgentRole.SYNTHESIS]
        assert isinstance(synthesis, SynthesisAgent)
        capa_payload = ctx.shared_findings.get("capa_draft")

        return RCAReport(
            incident_id=req.incident_id,
            asset_id=req.asset_id,
            started_at=started,
            completed_at=datetime.utcnow(),
            top_hypothesis=hyps[0],
            alternative_hypotheses=hyps[1:],
            confidence=synthesis.overall_confidence(ctx),
            known_unknowns=[c.label for c in checklist if c.severity == "caution"],
            safety=verdict,
            human_review_checklist=checklist,
            capa_draft=CAPADraft.model_validate(capa_payload) if capa_payload else None,
            parts_requisition=ctx.shared_findings.get("parts_requisition"),
            transcript=ctx.transcript,
            tool_log=run.gateway.audit,
            llm_trace=run.tracer.export(),
            llm_summary=run.tracer.summary(),
            run_id=run.run_id,
        )

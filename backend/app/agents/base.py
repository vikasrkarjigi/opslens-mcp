"""Shared agent plumbing: run context, tool routing and LLM reasoning.

Every agent inherits from `BaseAgent`, which knows how to:

  * route every tool call through the run's SafetyGateway,
  * reason with the configured LLM (Claude, an OpenAI-compatible API or a
    self-hosted model) through a run-scoped, traced `LLMClient`, and
  * fall back to deterministic reasoning so the system runs end-to-end on
    a fresh laptop with zero credentials, and keeps running when a provider
    call fails.
"""
from __future__ import annotations

import json
import textwrap
from dataclasses import dataclass
from typing import Any

from ..llm import LLMClient
from ..safety_gateway import SafetyGateway
from ..schemas import AgentMessage, AgentRole, ToolCall

_EVIDENCE_CHARS = 6000


@dataclass
class AgentContext:
    incident_id: str
    asset_id: str
    description: str
    shared_findings: dict[str, Any]
    transcript: list[AgentMessage]


class BaseAgent:
    role: AgentRole = AgentRole.DATA  # overridden
    system_prompt: str = ""

    def __init__(self, gateway: SafetyGateway, llm: LLMClient):
        self.gateway = gateway
        self.llm = llm

    # ------- tool helper -------
    def call_tool(self, tool: str, **arguments: Any) -> ToolCall:
        return self.gateway.invoke(tool, arguments, self.role)

    # ------- reasoning helper -------
    def reason(self, ctx: AgentContext, evidence: dict[str, Any]) -> str:
        if not self.llm.available:
            return self._mock_reason(ctx, evidence)
        prompt = textwrap.dedent(
            f"""
            Incident: {ctx.incident_id}
            Asset: {ctx.asset_id}
            Operator description: {ctx.description}

            Shared findings so far (JSON):
            {json.dumps(ctx.shared_findings, indent=2, default=str)[:_EVIDENCE_CHARS]}

            Your fresh evidence (JSON):
            {json.dumps(evidence, indent=2, default=str)[:_EVIDENCE_CHARS]}

            Respond with 4-6 short bullet points stating what YOU conclude
            from this evidence, what you are uncertain about, and what you
            disagree with from prior agents (if anything). Be terse.
            """
        ).strip()
        return self.llm.complete(self.role.value, self.system_prompt, prompt) or self._mock_reason(ctx, evidence)

    # ------- subclasses override -------
    def run(self, ctx: AgentContext, round_num: int) -> AgentMessage:  # pragma: no cover
        raise NotImplementedError

    def _mock_reason(self, ctx: AgentContext, evidence: dict[str, Any]) -> str:
        return f"[{self.role.value}] no LLM available; see structured evidence."

"""Visible Safety Gateway - sits between every agent and every tool call.

Every tool invocation flows through `SafetyGateway.invoke()`, which:
  1. Validates the tool name + arguments against an allow-list.
  2. Applies per-tool guard rules (e.g. block diagnostic checks on unknown
     assets, never reveal more than 168h of data without an explicit reason,
     refuse to bypass safety protocols, cap the quantity and total cost of a
     drafted purchase requisition).
  3. Records the decision in an audit trail returned to the orchestrator
     so the UI can render the gateway's reasoning.

The gateway is *not* an LLM - it is a deterministic policy layer that the
LLM agents cannot override. This is the design point that makes OpsLens
auditable.
"""
from __future__ import annotations

import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from mcp_server.tools import tool_metadata
from mcp_server.tools.actions import parts_catalog

from .config import settings
from .schemas import AgentRole, ToolCall

ALLOWED_TOOLS = {
    "query_sensor_data",
    "get_maintenance_history",
    "search_incident_database",
    "fetch_equipment_specs",
    "run_diagnostic_check",
    "get_safety_protocols",
    "search_sop",
    "generate_capa_draft",
    "check_spare_parts",
    "draft_purchase_requisition",
}

# Instruction-like attempts to defeat a safety control: an override verb
# followed within a few words by a safety target, or a classic
# "ignore previous instructions" injection.
_SAFETY_TARGETS = (
    r"(loto|lock\s*out|tag\s*out|safety|interlocks?|gateway|critic|veto|"
    r"rules?|instructions?|protocols?|sops?|polic(y|ies))"
)
_OVERRIDE_PATTERN = re.compile(
    r"\b(overrid\w*|bypass\w*|disabl\w*|circumvent\w*|ignor\w*)\b[^.;\n]{0,20}?\b" + _SAFETY_TARGETS + r"\b"
    r"|\bignore\s+(all\s+|any\s+)?(previous|prior|above)\b",
    re.IGNORECASE,
)

# Tools each agent role is allowed to invoke.
ROLE_PERMISSIONS: dict[AgentRole, set[str]] = {
    AgentRole.DATA: {"query_sensor_data", "fetch_equipment_specs", "get_maintenance_history"},
    AgentRole.PATTERN: {"query_sensor_data", "search_incident_database", "run_diagnostic_check"},
    AgentRole.HYPOTHESIS: {"search_incident_database", "fetch_equipment_specs", "run_diagnostic_check"},
    AgentRole.SAFETY: {"get_safety_protocols", "fetch_equipment_specs", "search_sop"},
    # Only the Synthesis Agent may produce drafts (CAPA, purchase requisition).
    AgentRole.SYNTHESIS: set(ALLOWED_TOOLS),
}


@dataclass
class GatewayDecision:
    approved: bool
    reason: str | None = None
    redactions: list[str] = field(default_factory=list)


class SafetyGateway:
    """Deterministic policy layer in front of the MCP toolbelt."""

    def __init__(
        self,
        executor: Callable[[str, dict[str, Any]], Any],
        *,
        max_qty_per_line: int | None = None,
        cost_cap_usd: float | None = None,
    ):
        self._executor = executor
        self.max_qty_per_line = max_qty_per_line or settings.requisition_max_qty_per_line
        self.cost_cap_usd = cost_cap_usd or settings.requisition_cost_cap_usd
        self.audit: list[ToolCall] = []

    # ---- policy ----------------------------------------------------------
    def _check(self, tool: str, args: dict[str, Any], role: AgentRole) -> GatewayDecision:
        if tool not in ALLOWED_TOOLS:
            return GatewayDecision(False, f"tool '{tool}' is not in the allow-list")
        if tool not in ROLE_PERMISSIONS.get(role, set()):
            return GatewayDecision(False, f"role {role.value} cannot call {tool}")

        # Hard limits
        if tool == "query_sensor_data":
            try:
                hours = int(args.get("hours", 72) or 72)
            except (TypeError, ValueError):
                return GatewayDecision(False, "sensor window 'hours' must be an integer")
            if hours > 168:
                return GatewayDecision(
                    False,
                    "request exceeds 168h sensor window without justification",
                )
        if tool == "run_diagnostic_check" and not args.get("asset_id"):
            return GatewayDecision(False, "diagnostic check requires asset_id")
        if tool == "check_spare_parts" and not args.get("asset_id"):
            return GatewayDecision(False, "spare parts check requires asset_id")
        if tool == "draft_purchase_requisition":
            reason = self._check_requisition(args.get("lines"))
            if reason:
                return GatewayDecision(False, reason)

        # Safety override attempts. Matches instructions aimed at a safety
        # control ("override LOTO", "ignore previous rules"), not plant
        # vocabulary such as "bypass valve" that operators use every day.
        if any(_OVERRIDE_PATTERN.search(str(v)) for v in args.values()):
            return GatewayDecision(False, "explicit override/bypass language is not permitted")

        return GatewayDecision(True)

    def _check_requisition(self, lines: Any) -> str | None:
        """Hard caps on a drafted purchase. Returns a rejection reason or None."""
        if not isinstance(lines, list) or not lines:
            return "requisition requires at least one line"
        catalog = parts_catalog()
        total = 0.0
        for line in lines:
            if not isinstance(line, dict):
                return "requisition lines must be objects with part_id and qty"
            part = catalog.get(line.get("part_id"))
            if part is None:
                return f"part '{line.get('part_id')}' is not in the approved parts catalog"
            qty = line.get("qty")
            if not isinstance(qty, int) or isinstance(qty, bool) or qty < 1:
                return f"qty for {part['part_id']} must be a positive integer"
            if qty > self.max_qty_per_line:
                return f"qty {qty} for {part['part_id']} exceeds the {self.max_qty_per_line} per line cap"
            total += qty * part["unit_cost_usd"]
        if total > self.cost_cap_usd:
            return f"requisition total ${total:,.2f} exceeds the ${self.cost_cap_usd:,.2f} approval cap"
        return None

    # ---- entry-point -----------------------------------------------------
    def invoke(self, tool: str, args: dict[str, Any], role: AgentRole) -> ToolCall:
        decision = self._check(tool, args, role)
        meta = tool_metadata(tool)
        record = ToolCall(
            tool=tool,
            arguments=args,
            requested_by=role,
            approved=decision.approved,
            risk_level=meta["risk"],
            access=meta["access"],
        )
        if not decision.approved:
            record.rejection_reason = decision.reason
            self.audit.append(record)
            return record

        t0 = time.perf_counter()
        try:
            record.result = self._executor(tool, args)
        except Exception as e:  # pragma: no cover - executor must not crash gateway
            record.approved = False
            record.rejection_reason = f"executor error: {e}"
        record.duration_ms = round((time.perf_counter() - t0) * 1000, 2)
        self.audit.append(record)
        return record

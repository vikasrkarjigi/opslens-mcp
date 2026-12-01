"""Action tools: everything here produces a DRAFT for human approval.

Nothing in this module writes to a plant, CMMS or ERP system. The two
draft tools (`generate_capa_draft`, `draft_purchase_requisition`) return a
document that a named human must approve, and the Safety Gateway enforces
caps on them before they run (see `app/safety_gateway.py`).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ._store import load_json
from .telemetry import fetch_equipment_specs


def generate_capa_draft(
    incident_id: str,
    root_cause: str,
    corrective_actions: list[str] | None = None,
    preventive_actions: list[str] | None = None,
) -> dict[str, Any]:
    """Generate a Corrective & Preventive Action draft.

    This is a *draft*; it must be reviewed and signed by a human engineer
    before being submitted to the CMMS / quality system.
    """
    corrective = corrective_actions or [
        "Take asset out of service and apply LOTO per SOP-SAFE-01.",
        "Replace the suspected component (see hypothesis) with OEM-spec parts.",
        "Re-run post-maintenance verification per SOP-MAINT-04.",
    ]
    preventive = preventive_actions or [
        "Add the failure-mode signature to the predictive-maintenance ruleset.",
        "Tighten the inspection interval for similar assets in the fleet.",
        "Update operator round-sheets to capture the early warning signal.",
    ]
    return {
        "incident_id": incident_id,
        "draft_status": "DRAFT: requires engineer sign-off",
        "root_cause": root_cause,
        "corrective_actions": corrective,
        "preventive_actions": preventive,
        "approvals_required": ["Maintenance Lead", "Quality Lead", "Site Safety Officer"],
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


# --- spare parts / procurement ------------------------------------------------
def parts_catalog() -> dict[str, dict[str, Any]]:
    """Spare-parts master data keyed by part_id."""
    return {p["part_id"]: p for p in load_json("spare_parts.json")}


def check_spare_parts(asset_id: str, root_cause: str = "") -> dict[str, Any]:
    """Match the root cause to spare parts for the asset class and report stock.

    `shortfall` lists the parts (and quantities) needed to execute the repair
    and restore the reorder point. It is advisory; buying anything requires
    `draft_purchase_requisition` plus human approval.
    """
    specs = fetch_equipment_specs(asset_id)
    if "error" in specs:
        return specs
    cause = root_cause.lower()
    parts, shortfall = [], []
    for p in parts_catalog().values():
        if p["asset_class"] != specs.get("class"):
            continue
        if cause and not any(k in cause for k in p["keywords"]):
            continue
        needed = max(0, p["qty_per_job"] + p["reorder_point"] - p["on_hand"])
        parts.append(
            {
                "part_id": p["part_id"],
                "description": p["description"],
                "on_hand": p["on_hand"],
                "reorder_point": p["reorder_point"],
                "qty_per_job": p["qty_per_job"],
                "lead_time_days": p["lead_time_days"],
                "unit_cost_usd": p["unit_cost_usd"],
                "suggested_order_qty": needed,
            }
        )
        if needed:
            shortfall.append({"part_id": p["part_id"], "qty": needed})
    return {
        "asset_id": asset_id,
        "asset_class": specs.get("class"),
        "root_cause": root_cause,
        "parts": parts,
        "shortfall": shortfall,
    }


def draft_purchase_requisition(
    incident_id: str,
    lines: list[dict[str, Any]],
    justification: str = "",
) -> dict[str, Any]:
    """Draft a purchase requisition for spare parts. Output is a DRAFT only."""
    catalog = parts_catalog()
    priced, total, max_lead = [], 0.0, 0
    for line in lines:
        part = catalog.get(line.get("part_id"))
        if part is None:
            return {"error": f"unknown part_id {line.get('part_id')}"}
        qty = int(line.get("qty", 0))
        extended = round(qty * part["unit_cost_usd"], 2)
        total += extended
        max_lead = max(max_lead, part["lead_time_days"])
        priced.append(
            {
                "part_id": part["part_id"],
                "description": part["description"],
                "qty": qty,
                "unit_cost_usd": part["unit_cost_usd"],
                "extended_cost_usd": extended,
                "supplier": part["supplier"],
                "lead_time_days": part["lead_time_days"],
            }
        )
    return {
        "requisition_id": f"PR-{incident_id}",
        "incident_id": incident_id,
        "draft_status": "DRAFT: requires buyer and maintenance lead approval",
        "lines": priced,
        "total_cost_usd": round(total, 2),
        "expected_lead_time_days": max_lead,
        "justification": justification,
        "approvals_required": ["Maintenance Lead", "Procurement Buyer"],
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

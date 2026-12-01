"""Tool registry: JSON schemas, risk/access metadata and dispatch.

`risk`:   operational risk if the tool is misused or its result is acted on
          without review.
`access`: whether the tool can change anything. Nothing here writes back to
          plant systems; the most a tool can do is produce a draft.
These badges are surfaced in the MCP Gateway UI and on every audit row.
"""
from __future__ import annotations

from typing import Any

from .actions import check_spare_parts, draft_purchase_requisition, generate_capa_draft
from .knowledge import get_safety_protocols, search_incident_database, search_sop
from .telemetry import fetch_equipment_specs, get_maintenance_history, query_sensor_data, run_diagnostic_check

TOOLS: dict[str, dict[str, Any]] = {
    "query_sensor_data": {
        "fn": query_sensor_data,
        "description": "Return baseline vs. recent statistics and recent samples for an asset's sensors.",
        "risk": "low",
        "access": "read",
        "schema": {
            "type": "object",
            "properties": {
                "asset_id": {"type": "string"},
                "hours": {"type": "integer", "default": 72},
                "metrics": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["asset_id"],
        },
    },
    "get_maintenance_history": {
        "fn": get_maintenance_history,
        "description": "Recent work-orders, inspections and quality records for an asset.",
        "risk": "low",
        "access": "read",
        "schema": {
            "type": "object",
            "properties": {"asset_id": {"type": "string"}},
            "required": ["asset_id"],
        },
    },
    "search_incident_database": {
        "fn": search_incident_database,
        "description": "Search historical RCA reports across the fleet by symptom keywords.",
        "risk": "low",
        "access": "read",
        "schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "asset_class": {"type": "string"},
                "limit": {"type": "integer", "default": 5},
            },
            "required": ["query"],
        },
    },
    "fetch_equipment_specs": {
        "fn": fetch_equipment_specs,
        "description": "Nameplate, manufacturer and design-limit data for an asset.",
        "risk": "low",
        "access": "read",
        "schema": {
            "type": "object",
            "properties": {"asset_id": {"type": "string"}},
            "required": ["asset_id"],
        },
    },
    "run_diagnostic_check": {
        "fn": run_diagnostic_check,
        "description": "Rule-based diagnostic comparing live readings against design limits.",
        "risk": "medium",
        "access": "read",
        "schema": {
            "type": "object",
            "properties": {"asset_id": {"type": "string"}},
            "required": ["asset_id"],
        },
    },
    "get_safety_protocols": {
        "fn": get_safety_protocols,
        "description": "Mandatory safety protocols and LOTO procedures by asset class.",
        "risk": "low",
        "access": "read",
        "schema": {
            "type": "object",
            "properties": {
                "asset_id": {"type": "string"},
                "asset_class": {"type": "string"},
            },
        },
    },
    "search_sop": {
        "fn": search_sop,
        "description": "Keyword search across the SOP corpus (post-maintenance, electrical, quality, LOTO).",
        "risk": "low",
        "access": "read",
        "schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "default": 3},
            },
            "required": ["query"],
        },
    },
    "generate_capa_draft": {
        "fn": generate_capa_draft,
        "description": "Draft a Corrective & Preventive Action document for human sign-off. Output is a DRAFT only.",
        "risk": "high",
        "access": "draft-only",
        "schema": {
            "type": "object",
            "properties": {
                "incident_id": {"type": "string"},
                "root_cause": {"type": "string"},
                "corrective_actions": {"type": "array", "items": {"type": "string"}},
                "preventive_actions": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["incident_id", "root_cause"],
        },
    },
    "check_spare_parts": {
        "fn": check_spare_parts,
        "description": "Match a root cause to spare parts for the asset class and report stock and shortfall.",
        "risk": "low",
        "access": "read",
        "schema": {
            "type": "object",
            "properties": {
                "asset_id": {"type": "string"},
                "root_cause": {"type": "string"},
            },
            "required": ["asset_id"],
        },
    },
    "draft_purchase_requisition": {
        "fn": draft_purchase_requisition,
        "description": (
            "Draft a spare-parts purchase requisition for buyer approval. Output is a DRAFT only; "
            "the gateway caps quantity per line and total cost."
        ),
        "risk": "high",
        "access": "draft-only",
        "schema": {
            "type": "object",
            "properties": {
                "incident_id": {"type": "string"},
                "lines": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"part_id": {"type": "string"}, "qty": {"type": "integer"}},
                        "required": ["part_id", "qty"],
                    },
                },
                "justification": {"type": "string"},
            },
            "required": ["incident_id", "lines"],
        },
    },
}


def tool_metadata(name: str) -> dict[str, str]:
    meta = TOOLS.get(name, {})
    return {"risk": meta.get("risk", "unknown"), "access": meta.get("access", "unknown")}


def call_tool(name: str, arguments: dict[str, Any] | None = None) -> Any:
    arguments = arguments or {}
    if name not in TOOLS:
        return {"error": f"unknown tool {name}"}
    try:
        return TOOLS[name]["fn"](**arguments)
    except TypeError as e:
        return {"error": f"bad arguments for {name}: {e}"}
    except Exception as e:  # pragma: no cover - defensive
        return {"error": f"{type(e).__name__}: {e}"}


"""MCP tool implementations and registry."""
from __future__ import annotations

import sys

from mcp_server.tools import TOOLS, call_tool, knowledge, tool_metadata


def test_registry_metadata_is_complete():
    for name, meta in TOOLS.items():
        assert meta["access"] in {"read", "draft-only"}, name
        assert meta["risk"] in {"low", "medium", "high"}, name
        assert meta["schema"]["type"] == "object", name
    assert tool_metadata("nope") == {"risk": "unknown", "access": "unknown"}


def test_only_draft_tools_are_not_read_only():
    assert {n for n, m in TOOLS.items() if m["access"] != "read"} == {
        "generate_capa_draft",
        "draft_purchase_requisition",
    }


def test_call_tool_reports_bad_input_instead_of_raising():
    assert "unknown tool" in call_tool("nope")["error"]
    assert "bad arguments" in call_tool("fetch_equipment_specs", {"wrong": 1})["error"]


def test_sop_keyword_search_cites_procedures():
    out = call_tool("search_sop", {"query": "electrical burning smell", "limit": 2})
    assert out["retriever"] == "keyword"
    assert out["matches"] and all(m["sop_id"].startswith("SOP-") for m in out["matches"])


def test_embedding_retriever_falls_back_when_unavailable(monkeypatch):
    monkeypatch.setenv("SOP_RETRIEVER", "embedding")
    monkeypatch.setitem(sys.modules, "sentence_transformers", None)  # simulate not installed
    knowledge._embedding_index.cache_clear()
    out = call_tool("search_sop", {"query": "bearing vibration"})
    knowledge._embedding_index.cache_clear()
    assert out["retriever"] == "keyword (embedding unavailable)"
    assert out["matches"]


def test_spare_parts_shortfall_matches_root_cause():
    out = call_tool(
        "check_spare_parts",
        {"asset_id": "PUMP-204", "root_cause": "Outer race spalling on drive-end bearing due to delayed re-lubrication."},
    )
    assert out["asset_class"] == "centrifugal_pump"
    assert {"part_id": "BRG-6309-2RS", "qty": 3} in out["shortfall"]
    assert all(p["part_id"] != "SEAL-MECH-45" for p in out["parts"])  # unrelated part not suggested


def test_spare_parts_unknown_asset():
    assert "error" in call_tool("check_spare_parts", {"asset_id": "NOPE"})

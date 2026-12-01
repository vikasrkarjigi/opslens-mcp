"""OpsLens MCP toolbelt.

Pure-python tool implementations shared by the MCP stdio server and the
in-process client used inside the FastAPI app, so the system runs whether
or not the MCP server is reachable.

    telemetry.py  sensors, maintenance history, specs, diagnostics (read)
    knowledge.py  incident history, SOP retrieval, safety protocols (read)
    actions.py    CAPA and purchase-requisition drafts, spare-parts lookup
    registry.py   tool schemas, risk/access metadata, dispatch
"""
from ._store import DATA_DIR, ensure_data

ensure_data()

from .registry import TOOLS, call_tool, tool_metadata  # noqa: E402

__all__ = ["DATA_DIR", "TOOLS", "call_tool", "tool_metadata"]

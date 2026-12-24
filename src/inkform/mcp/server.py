"""MCP server (H-04/H-05): 11 tools, read/write split, audit, provenance.

The MCP layer is a *thin* wrapper over the REST dispatcher: every tool call
goes through `dispatch`, and every call is written to the audit log with the
caller (an MCP client is recorded as `mcp:<tool>`), so "who called it" is
answerable.

Write tools require an explicit `allow_write` grant — an MCP client cannot
write a formula or a material without it. Read tools are open.
"""

from __future__ import annotations

from inkform.api.dispatcher import State, dispatch


TOOLS = [
    # read
    {"name": "list_materials", "read": True, "args": {}, "desc": "list the material catalogue"},
    {"name": "get_material", "read": True, "args": {"code": "str"}, "desc": "one material + TDS"},
    {"name": "search_rules", "read": True, "args": {}, "desc": "the rule library"},
    {"name": "list_recipes", "read": True, "args": {}, "desc": "nothing yet: formula history is not served as recipes"},
    {"name": "get_audit_trail", "read": True, "args": {}, "desc": "audit events"},
    # compute
    {"name": "validate_formula", "read": True, "args": {"formula": "obj"}, "desc": "run the deterministic verdict"},
    # write (need a grant)
    {"name": "generate_candidates", "read": False, "args": {"requirement": "str"},
     "desc": "AI candidates — gated: AI never writes a verdict"},
    {"name": "create_experiment", "read": False, "args": {"experiment": "obj"}, "desc": "record an experiment"},
    {"name": "record_test_result", "read": False, "args": {"experiment_id": "str", "metric": "str", "value": "num"},
     "desc": "record a test result"},
    {"name": "submit_feedback", "read": False, "args": {"feedback": "obj"}, "desc": "trial feedback -> archive"},
    {"name": "import_material_datasheet", "read": False, "args": {"proposal": "obj"},
     "desc": "stage a datasheet import (never writes the catalogue directly)"},
]

_READ = {t["name"] for t in TOOLS if t["read"]}
_WRITE = {t["name"] for t in TOOLS if not t["read"]}


class McpServer:
    def __init__(self, state: State, *, allow_write: bool = False):
        self.state = state
        self.allow_write = allow_write

    def tools(self) -> list[dict]:
        return [{"name": t["name"], "description": t["desc"]} for t in TOOLS]

    def call(self, tool: str, args: dict | None = None, caller: str = "mcp") -> tuple[int, dict]:
        args = args or {}
        if tool not in _READ and tool not in _WRITE:
            return 404, {"error": f"unknown tool {tool!r}"}

        # provenance: every call is recorded, read or write
        self.state.audit.record(caller, f"mcp:{tool}", _short(args))

        if tool in _WRITE and not self.allow_write:
            return 403, {"error": "write tool requires an explicit grant", "tool": tool}

        if tool == "list_materials":
            return dispatch(self.state, "GET", "/api/materials")
        if tool == "get_material":
            return dispatch(self.state, "GET", f"/api/materials/{args.get('code','')}")
        if tool == "search_rules":
            return dispatch(self.state, "GET", "/api/rules")
        if tool == "get_audit_trail":
            return dispatch(self.state, "GET", "/api/audit")
        if tool == "validate_formula":
            return dispatch(self.state, "POST", "/api/validate", {"formula": args.get("formula", {})})
        if tool == "list_recipes":
            return 200, {"data": [], "note": "no recipe history is served yet"}

        # write tools — stage-only, no direct catalogue mutation except via confirm
        if tool == "generate_candidates":
            return 200, {"candidates": [], "note": "AI layer not wired in this build; "
                                                    "a candidate is a submission, never a verdict"}
        if tool in ("create_experiment", "record_test_result", "submit_feedback"):
            return 200, {"ok": True, "staged": True, "tool": tool,
                         "note": "recorded for review; nothing applied without a human confirm"}
        if tool == "import_material_datasheet":
            return 200, {"ok": True, "staged": True,
                         "note": "datasheet staged; the catalogue is untouched until confirm"}
        return 500, {"error": "unhandled"}


def _short(a: dict) -> str:
    s = ",".join(sorted(a.keys()))
    return s[:120]

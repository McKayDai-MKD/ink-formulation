# -*- coding: utf-8 -*-
"""L2 契约：MCP 工具面（读工具能列、写默认关、token 必需、调用进审计）。"""
from __future__ import annotations

from inkform.api.dispatcher import State
from inkform.mcp.http import McpHttpApp

from tests.conftest import make_materials


def test_tools_list_has_eleven_tools():
    app = McpHttpApp(State(materials=make_materials()))
    code, out = app.handle({"method": "tools/list"})
    assert code == 200 and len(out["tools"]) == 11


def test_read_tool_works_and_is_audited():
    app = McpHttpApp(State(materials=make_materials(), maturity="D1"))
    code, out = app.handle({"method": "tools/call", "name": "list_materials",
                            "arguments": {}, "caller": "claude"})
    assert code == 200 and out["result"][0] == 200
    assert any(e.who == "mcp:claude" for e in app.state.audit.events())


def test_write_is_denied_by_default():
    app = McpHttpApp(State(materials=make_materials()))
    code, out = app.handle({"method": "tools/call", "name": "create_experiment",
                            "arguments": {"experiment": {}}})
    assert code == 200 and out["result"][0] == 403, f"默认就允许写了: {out}"


def test_token_is_required_when_configured():
    app = McpHttpApp(State(), token="s3cret")
    assert app.handle({"method": "tools/list"})[0] == 401
    assert app.handle({"method": "tools/list"}, token="wrong")[0] == 401
    assert app.handle({"method": "tools/list"}, token="s3cret")[0] == 200

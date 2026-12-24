"""MCP over HTTP: initialize / tools/list / tools/call, auth, audit, write gate."""

import json
import threading
import urllib.request

from inkform.api.dispatcher import State
from inkform.mcp.http import McpHttpApp, serve


def test_app_initialize_list_and_call():
    app = McpHttpApp(State(materials=[]))
    c, out = app.handle({"method": "initialize"})
    assert c == 200 and out["serverInfo"]["name"] == "inkform-mcp"

    c, out = app.handle({"method": "tools/list"})
    assert c == 200 and len(out["tools"]) == 11

    c, out = app.handle({"method": "tools/call", "name": "list_materials",
                         "arguments": {}, "caller": "claude"})
    assert c == 200
    assert out["result"][0] == 200
    assert any(e.who == "mcp:claude" for e in app.state.audit.events())


def test_token_is_required_when_configured():
    app = McpHttpApp(State(), token="s3cret")
    assert app.handle({"method": "tools/list"})[0] == 401
    assert app.handle({"method": "tools/list"}, token="wrong")[0] == 401
    assert app.handle({"method": "tools/list"}, token="s3cret")[0] == 200


def test_write_needs_grant_even_with_token():
    app = McpHttpApp(State(), allow_write=False)
    c, out = app.handle({"method": "tools/call", "name": "create_experiment",
                         "arguments": {"experiment": {}}})
    assert c == 200
    assert out["result"][0] == 403


def test_http_round_trip_over_a_real_socket():
    import socket

    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()

    state = State(materials=[])
    srv = serve(state, "127.0.0.1", port, token="tok")
    try:
        def post(payload, token="tok"):
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/mcp",
                data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json", "X-MCP-Token": token},
                method="POST",
            )
            try:
                r = urllib.request.urlopen(req, timeout=10)
                return r.status, json.loads(r.read().decode())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read().decode())

        code, out = post({"method": "tools/list"})
        assert code == 200 and len(out["tools"]) == 11
        code, out = post({"method": "tools/call", "name": "list_materials", "arguments": {}}, token="bad")
        assert code == 401
        code, out = post({"method": "tools/call", "name": "list_materials", "arguments": {}})
        assert code == 200 and out["result"][0] == 200
    finally:
        srv.shutdown()

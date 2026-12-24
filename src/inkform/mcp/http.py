"""HTTP entry for the MCP layer — a small stdlib server, no deps.

Why a plain JSON protocol instead of implementing the MCP spec bit-for-bit:
this build's job is to prove the *contract* (tools, read/write split, audit,
provenance) end-to-end over HTTP. Any MCP client that can call a JSON tool
endpoint fits; the standard `initialize` / `tools/list` / `tools/call` method
names are kept so a stdio→http bridge can forward them without a rewrite.

Endpoints (POST /mcp, JSON body):
    {"method": "tools/list"}                         -> {"tools": [...]}
    {"method": "tools/call", "name": "...", "arguments": {...}, "caller": "claude"}
                                                     -> {"result": [[status, body]]}
    {"method": "initialize", "params": {...}}        -> server info + capabilities

Auth: a token is optional. If `token` is configured, every request must carry
`X-MCP-Token` (or `?token=`); a missing/incorrect token is 401. Write tools
additionally need the server to have been started with allow_write=True.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from inkform.api.dispatcher import State
from inkform.mcp.server import McpServer


class McpHttpApp:
    """The thing that handles one request; separable from the socket so it is testable."""

    def __init__(self, state: State, *, allow_write: bool = False,
                 token: str = "", server_name: str = "inkform-mcp"):
        self.state = state
        self.mcp = McpServer(state, allow_write=allow_write)
        self.token = token
        self.server_name = server_name

    def handle(self, body: dict, token: str = "", caller: str = "http") -> tuple[int, dict]:
        if self.token and token != self.token:
            return 401, {"error": "missing or wrong token"}

        method = str(body.get("method") or "")
        if method == "initialize":
            return 200, {
                "protocolVersion": "2026-12-24",
                "serverInfo": {"name": self.server_name, "version": "0.1.0"},
                "capabilities": {"tools": {}},
            }
        if method == "tools/list":
            return 200, {"tools": self.mcp.tools()}
        if method == "tools/call":
            name = str(body.get("name") or "")
            args = body.get("arguments") or {}
            who = str(body.get("caller") or caller)
            code, payload = self.mcp.call(name, args, caller=f"mcp:{who}")
            return 200, {"result": [code, payload]}
        return 404, {"error": f"unknown method {method!r}"}


def serve(state: State, host: str = "127.0.0.1", port: int = 8799, *,
          allow_write: bool = False, token: str = "") -> ThreadingHTTPServer:
    """Start the HTTP server in the current process. Returns the server object."""
    app = McpHttpApp(state, allow_write=allow_write, token=token)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):   # keep test output quiet
            pass

        def _send(self, code: int, payload: dict):
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            if self.path.rstrip("/") != "/mcp":
                self._send(404, {"error": "POST /mcp"})
                return
            try:
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n) if n else b"{}"
                body = json.loads(raw or b"{}")
            except Exception:
                self._send(400, {"error": "invalid json"})
                return
            tok = self.headers.get("X-MCP-Token", "")
            if not tok and "token=" in self.path:
                tok = self.path.split("token=", 1)[1].split("&")[0]
            code, payload = app.handle(body, token=tok)
            self._send(code, payload)

        def do_GET(self):
            self._send(200, {"status": "ok", "post": "/mcp"})

    server = ThreadingHTTPServer((host, port), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server

"""REST over HTTP: dispatcher + tiny standard-library server (no Flask).

`dispatch(state, method, path, body)` is a pure function; this module wraps it
as a JSON-over-HTTP endpoint so the management UI (Strapi) can call it.
`ThreadingHTTPServer` — one slow client must not block all others.

    inkform serve --port 8800 --research data/materials-researched.json
    inkform serve --port 8800 --catalogue cat.json --specs data/rules-from-gb38507.json

Endpoints: every path the dispatcher knows (`/api/materials`, `/api/validate`,
`/api/formulas/<id>/publish`, ...) plus `GET /api/health`.
"""

from __future__ import annotations

import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from inkform.api.dispatcher import State, dispatch


def _make_handler(state: State, token: str = ""):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, payload) -> None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _authorized(self) -> bool:
            if not token:
                return True
            auth = self.headers.get("Authorization") or ""
            if auth.startswith("Bearer "):
                return auth[7:].strip() == token
            return urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("token", [""])[0] == token

        def do_GET(self) -> None:  # noqa: N802
            if not self._authorized():
                return self._send(401, {"error": "unauthorized"})
            path = urllib.parse.urlparse(self.path).path
            if path == "/api/health":
                return self._send(200, {"ok": True, "materials": len(state.materials),
                                        "rules": len(state.ruleset.rules), "specs": len(state.specs)})
            code, body = dispatch(state, "GET", path)
            self._send(code, body)

        def do_POST(self) -> None:  # noqa: N802
            if not self._authorized():
                return self._send(401, {"error": "unauthorized"})
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                body = json.loads(raw.decode("utf-8") or "{}")
            except Exception:
                return self._send(400, {"error": "invalid json"})
            path = urllib.parse.urlparse(self.path).path
            code, out = dispatch(state, "POST", path, body)
            self._send(code, out)

        def log_message(self, *a):  # keep test output quiet
            pass

    return Handler


def serve(state: State, host: str = "127.0.0.1", port: int = 8800, *, token: str = "",
          as_thread: bool = False, serve_forever: bool = False):
    """Start the REST server.

    `as_thread=True`  -> serve_forever runs in a background thread (tests).
    `serve_forever=True` -> block in this thread until shutdown (CLI).
    default -> returns the httpd WITHOUT serving (call .serve_forever() yourself).
    """
    ThreadingHTTPServer.allow_reuse_address = True
    httpd = ThreadingHTTPServer((host, port), _make_handler(state, token))
    if as_thread:
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
    elif serve_forever:
        httpd.serve_forever()
    return httpd

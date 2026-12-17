import http.server
import json
import sys
import threading
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT))


class _Stub(http.server.BaseHTTPRequestHandler):
    """A stand-in for calc-service and Strapi. Behaviour is set per test via `handler.routes`."""

    routes: dict = {}
    calls: list = []

    def _dispatch(self):
        type(self).calls.append((self.command, self.path, self.body()))
        status, payload = type(self).routes.get((self.command, self.path), (404, {"message": "not found"}))
        raw = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(raw)

    def body(self):
        return json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")

    do_GET = do_POST = _dispatch

    def log_message(self, *args):
        pass


@pytest.fixture
def stub():
    class Live(_Stub):
        routes, calls = {}, []

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Live)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}", Live
    server.shutdown()

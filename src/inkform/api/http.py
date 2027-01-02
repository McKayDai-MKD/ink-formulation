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
import os
import threading
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from inkform.api.dispatcher import State, dispatch
from inkform.api import persist


def _stub(state: State) -> dict:
    """轻量状态：不拉料号档案，只给界面一个「内核在线」的读数。"""
    return {"ok": True, "materials": len(state.materials),
            "rules": len(state.ruleset.rules), "specs": len(state.specs)}


def _make_handler(state: State, token: str = "", store_path: str = ""):
    class Handler(BaseHTTPRequestHandler):
        def _session_role(self) -> str:
            """会话角色：来自登录会话（测试替身头 X-Inkform-Role），不是请求体。
            REST 无会话时返回 ""，由 dispatcher 决定 401/403。"""
            return (self.headers.get("X-Inkform-Role") or "").strip()

        def _persist(self) -> None:
            """下单后立刻落盘。写失败要响（500），不能吞。"""
            if not store_path:
                return
            persist.save(state, store_path)

        def _cors(self) -> None:
            """开源自托管：允许静态页面（如 inkformulation.dev/console/）跨域调内核。

            只放行 Bearer / X-Inkform-Role 头；是否放行写操作由 token 与角色决定。"""
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Inkform-Role, X-MCP-Token")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")

        def _send(self, code: int, payload) -> None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self._cors()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_OPTIONS(self) -> None:  # noqa: N802 - CORS preflight
            self.send_response(204)
            self._cors()
            self.send_header("Content-Length", "0")
            self.end_headers()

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
            if path == "/api/feedback/generation" and "?" in self.path:
                path = path + "?" + urllib.parse.urlparse(self.path).query
            if path == "/api/health":
                return self._send(200, {"ok": True, "materials": len(state.materials),
                                        "rules": len(state.ruleset.rules), "specs": len(state.specs)})
            if path == "/api/config":
                return self._send(200, _config(state))
            if path == "/api/settings/async":
                return self._send(200, _async_get(state))
            code, body = dispatch(state, "GET", path, session_role=self._session_role())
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
            if path == "/api/settings/async":
                code, out = _async_post(state, body)
                return self._send(code, out)
            code, out = dispatch(state, "POST", path, body, session_role=self._session_role())
            # any POST that succeeded may have changed the store -> snapshot it
            if code < 400:
                try:
                    self._persist()
                except Exception as e:  # noqa: BLE001 - a lost snapshot must be loud
                    return self._send(500, {"error": "persist failed", "detail": f"{type(e).__name__}: {e}"})
            self._send(code, out)

        def do_DELETE(self) -> None:  # noqa: N802 - L-10 whitelist remove
            if not self._authorized():
                return self._send(401, {"error": "unauthorized"})
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                body = json.loads(raw.decode("utf-8") or "{}")
            except Exception:
                return self._send(400, {"error": "invalid json"})
            path = urllib.parse.urlparse(self.path).path
            code, out = dispatch(state, "DELETE", path, body, session_role=self._session_role())
            if code < 400 and store_path:
                try:
                    self._persist()
                except Exception as e:  # noqa: BLE001
                    return self._send(500, {"error": "persist failed", "detail": f"{type(e).__name__}: {e}"})
            self._send(code, out)

        def log_message(self, *a):  # keep test output quiet
            pass

    return Handler


# ---------------------------------------------------------------------------
# 配置（Strapi 后台用）+ 异步源（Strapi 重启不会丢：记忆数据本来保存在那边）
# ---------------------------------------------------------------------------

def _config(state: State) -> dict:
    """给管理界面看的「这台内核现在按什么规则说话」。"""
    prof = getattr(state, "profile", None)
    return {
        "maturity": getattr(state, "maturity", ""),
        "profile": {"data_maturity": prof.data_maturity, "governance": prof.governance}
        if prof is not None else None,
        "materials": len(state.materials),
        "rules": len(state.ruleset.rules),
        "specs": len(state.specs),
        "engine_version": None,
    }


def _async_get(state: State) -> dict:
    url = getattr(state, "async_source_url", "")
    return {"configured": bool(url), "url": url, "last": getattr(state, "async_last", "")}


def _async_post(state: State, body: dict) -> tuple[int, dict]:
    """把「从哪里读料号/规则/档位」改成 Strapi（或清空）。失败不清空当前状态。"""
    url = (body.get("url") or "").strip()
    if not url:
        state.async_source_url = ""
        state.async_source_token = ""
        state.async_last = "cleared"
        return 200, {"ok": True, "configured": False}
    token = (body.get("token") or "").strip()
    base = url.rstrip("/")
    # 探活：一个能说明「Strapi 在、且这个 token 读得到料号」的请求
    try:
        req = urllib.request.Request(base + "/api/materials?pagination[pageSize]=1",
                                     headers={"Accept": "application/json",
                                              **({"Authorization": "Bearer " + token} if token else {})})
        with urllib.request.urlopen(req, timeout=8) as r:
            json.loads(r.read().decode("utf-8") or "{}")
    except Exception as e:  # noqa: BLE001
        return 502, {"ok": False, "error": f"Strapi 探活失败：{type(e).__name__}: {e}"}
    state.async_source_url = base
    state.async_source_token = token
    state.async_last = "ok"
    return 200, {"ok": True, "configured": True, "url": base}


def serve(state: State, host: str = "127.0.0.1", port: int = 8800, *, token: str = "",
          as_thread: bool = False, serve_forever: bool = False, store_path: str = ""):
    """Start the REST server.

    `as_thread=True`  -> serve_forever runs in a background thread (tests).
    `serve_forever=True` -> block in this thread until shutdown (CLI).
    default -> returns the httpd WITHOUT serving (call .serve_forever() yourself).

    `store_path` -> one JSON snapshot; loaded at start, written after every
    successful POST (a container restart must not lose the audit trail).
    """
    if store_path:
        loaded = persist.load(state, store_path)
        print(f"inkform: restored {loaded} formula(s) from {store_path}")
    ThreadingHTTPServer.allow_reuse_address = True
    httpd = ThreadingHTTPServer((host, port), _make_handler(state, token, store_path))
    if as_thread:
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
    elif serve_forever:
        httpd.serve_forever()
    return httpd

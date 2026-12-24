"""LLM adapter round-trip against a local stub server (real HTTP, fake model)."""

import json
import os
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

from inkform.api.dispatcher import State, dispatch
from inkform.model.material import Material, TdsValue as Tds


class _Stub(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        content = json.dumps({"candidates": [{"title": "stub-候选", "lines": [
            {"name": "热塑性丙烯酸树脂（60% 乙酸丁酯溶液）", "parts": 60},
            {"name": "醋酸丁酯", "parts": 40}], "rationale": "stub"}]}, ensure_ascii=False)
        payload = {"choices": [{"message": {"content": content}}]}
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


def _mats():
    return [Material(code="ACR60-BAC", name="热塑性丙烯酸树脂（60% 乙酸丁酯溶液）",
                     tds={"solids": Tds(0.6), "density": Tds(1.0), "voc": Tds(0.4)}),
            Material(code="BAC", name="醋酸丁酯", tds={"solids": Tds(0.0), "density": Tds(0.88),
                                                     "voc": Tds(1.0)})]


def test_use_llm_roundtrip_with_a_stub_endpoint(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _Stub)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        monkeypatch.setenv("INKFORM_LLM_ENDPOINT", f"http://127.0.0.1:{port}/chat")
        monkeypatch.setenv("INKFORM_LLM_KEY", "test")
        st = State(materials=_mats(), maturity="D1")
        code, out = dispatch(st, "POST", "/api/ai/candidates", {
            "text": "凹印油墨", "print_type": "凹印油墨", "substrate": "吸收性",
            "targets": {"voc_pct": 75}, "use_llm": True})
        assert code == 200, out
        assert out["candidates"][0]["title"] == "stub-候选"
        assert out["candidates"][0]["unregistered"] is False
        assert out["candidates"][0]["resolved"][0]["code"] == "ACR60-BAC"
    finally:
        srv.shutdown()


def test_use_llm_without_endpoint_returns_503(monkeypatch):
    monkeypatch.delenv("INKFORM_LLM_ENDPOINT", raising=False)
    st = State(materials=_mats(), maturity="D1")
    code, out = dispatch(st, "POST", "/api/ai/candidates", {
        "text": "凹印油墨", "print_type": "凹印油墨", "substrate": "吸收性",
        "targets": {"voc_pct": 75}, "use_llm": True})
    assert code == 503 and "llm adapter" in out["reason"]

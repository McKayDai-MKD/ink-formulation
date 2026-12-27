"""REST over HTTP: /api/* round-trip on a real socket + health."""

import json
import socket
import threading
import urllib.request

from inkform.api.dispatcher import State
from inkform.api.http import serve
from inkform.model.material import Material, TdsValue as Tds


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _get(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.status, json.loads(r.read())


def _post(url, payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.status, json.loads(r.read())


def test_health_and_materials_over_http():
    st = State(materials=[Material(code="M1", name="M1",
                                   tds={"solids": Tds(1.0), "voc": Tds(0.5)})], maturity="D1")
    port = _free_port()
    srv = serve(st, "127.0.0.1", port, as_thread=True)
    try:
        c, h = _get(f"http://127.0.0.1:{port}/api/health")
        assert c == 200 and h["materials"] == 1
        c, m = _get(f"http://127.0.0.1:{port}/api/materials")
        assert c == 200 and m["data"][0]["code"] == "M1"
    finally:
        srv.shutdown()


def test_validate_and_publish_over_http():
    st = State(materials=[Material(code="M1", name="M1",
                                   tds={"solids": Tds(1.0), "voc": Tds(0.5)})], maturity="D1")
    port = _free_port()
    srv = serve(st, "127.0.0.1", port, as_thread=True)
    try:
        body = {"formula": {"name": "f", "solutions": [{"title": "s", "lines": [
            {"material_code": "M1", "parts": 100}]}]}}
        c, v = _post(f"http://127.0.0.1:{port}/api/validate", body)
        assert c == 200 and v["verdict"] == "pass"
        # create a formula, then publish (gate)
        c, f = _post(f"http://127.0.0.1:{port}/api/formulas", body)
        fid = f["id"]
        c, pub = _post(f"http://127.0.0.1:{port}/api/formulas/{fid}/publish", {"who": "alice"})
        assert c == 200 and pub["state"] == "published"
    finally:
        srv.shutdown()


def test_token_required_when_configured():
    port = _free_port()
    srv = serve(State(), "127.0.0.1", port, token="s3cret", as_thread=True)
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/materials")
        try:
            urllib.request.urlopen(req, timeout=10)
            raise AssertionError("should 401")
        except urllib.error.HTTPError as e:
            assert e.code == 401
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/materials",
                                     headers={"Authorization": "Bearer s3cret"})
        with urllib.request.urlopen(req, timeout=10) as r:
            assert r.status == 200
    finally:
        srv.shutdown()

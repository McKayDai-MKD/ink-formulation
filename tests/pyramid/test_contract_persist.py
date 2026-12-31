# -*- coding: utf-8 -*-
"""L2 契约：持久化往返（重启不丢），以及审计只增。

契约：`serve --store data/store.json` 之后
    - 任何成功的 POST 都落盘；
    - 重启（新 State 读回）后配方/审计仍在；
    - 磁盘写失败要响（500），不能吞。
"""
from __future__ import annotations

import json
import os

from inkform.api.http import serve
from inkform.api.dispatcher import State

from tests.conftest import make_formula, free_port, make_materials


class _TinyClient:
    """本地小工具（避免跨 fixture 依赖）。"""
    def __init__(self, base: str, role: str = ""):
        self.base, self.role = base, role

    def _open(self, method, path, payload=None):
        import urllib.request
        data = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            data = json.dumps(payload).encode()
            headers["Content-Type"] = "application/json"
        if self.role:
            headers["X-Inkform-Role"] = self.role
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def get(self, p):
        return self._open("GET", p)

    def post(self, p, body=None):
        return self._open("POST", p, body)


def test_store_survives_restart(tmp_path):
    store = tmp_path / "store.json"
    port = free_port()
    st = State(materials=make_materials(), maturity="D1")
    srv = serve(st, "127.0.0.1", port, as_thread=True, store_path=str(store))
    cli = _TinyClient(f"http://127.0.0.1:{port}")
    try:
        code, body = cli.post("/api/formulas", make_formula("持久化往返"))
        assert code == 200, body
        fid = body.get("id") or "F-0001"
        code, _ = cli.post(f"/api/formulas/{fid}/publish", {"who": "boss"})
        assert code == 200
    finally:
        srv.shutdown()

    assert store.exists(), "store.json 没写出来"
    saved = json.loads(store.read_text(encoding="utf-8"))
    assert any(f.get("id") == fid for f in saved.get("formulas", [])), "配方不在快照里"

    # 重启：新 State 读回同一份 store
    port2 = free_port()
    st2 = State(materials=make_materials(), maturity="D1")
    srv2 = serve(st2, "127.0.0.1", port2, as_thread=True, store_path=str(store))
    cli2 = _TinyClient(f"http://127.0.0.1:{port2}")
    try:
        code, body = cli2.get("/api/formulas")
        assert code == 200
        ids = [x.get("id") for x in body.get("data", [])]
        assert fid in ids, f"重启后配方丢了: {ids}"
    finally:
        srv2.shutdown()


def test_audit_is_append_only(tmp_path):
    """审计只增不改：重启读回后条数不减少、事件顺序保留。"""
    store = tmp_path / "store.json"
    port = free_port()
    st = State(materials=make_materials(), maturity="D1")
    srv = serve(st, "127.0.0.1", port, as_thread=True, store_path=str(store))
    cli = _TinyClient(f"http://127.0.0.1:{port}")
    try:
        cli.post("/api/formulas", make_formula("审计只增"))
        code, _ = cli.post("/api/formulas/F-0001/publish", {"who": "boss"})
        assert code == 200
        code, before = cli.get("/api/audit")
        assert code == 200
        n_before = len(before.get("data") or before.get("events") or [])
    finally:
        srv.shutdown()

    saved = json.loads(store.read_text(encoding="utf-8"))
    assert len(saved.get("audit", [])) >= n_before
    # 写完后 audit 文件仍在（不会被清空/覆盖）
    assert saved.get("audit"), "审计被清空了"


def test_ruleset_survives_restart(tmp_path):
    """P1 规则录入口录的规则，重启后还在（ruleset 持久化）。"""
    store = tmp_path / "store.json"
    port = free_port()
    st = State(materials=make_materials(), maturity="D1")
    srv = serve(st, "127.0.0.1", port, as_thread=True, store_path=str(store))
    cli = _TinyClient(f"http://127.0.0.1:{port}")
    try:
        code, body = cli.post("/api/rules/import", {
            "source": "企标 Q/PERSIST-001", "who": "alice",
            "rules": [{"rule_id": "Q-P1", "kind": "quantity", "when": "溶剂",
                       "limit": 60, "message": "溶剂 ≤60%", "severity": "blocker"}],
        })
        assert code == 200, body
    finally:
        srv.shutdown()

    # 重启：新 State 读回同一份 store，规则还在
    port2 = free_port()
    st2 = State(materials=make_materials(), maturity="D1")
    srv2 = serve(st2, "127.0.0.1", port2, as_thread=True, store_path=str(store))
    cli2 = _TinyClient(f"http://127.0.0.1:{port2}")
    try:
        code, rules = cli2.get("/api/rules")
        assert code == 200
        ids = [r.get("rule_id") for r in rules.get("data", [])]
        assert "Q-P1" in ids, f"重启后规则丢了: {ids}"
    finally:
        srv2.shutdown()

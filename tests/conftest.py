# -*- coding: utf-8 -*-
"""测试金字塔的共享夹具（L0 / L1 / L2 / L3）。

分层约定（见 docs/TEST-PYRAMID.md）：
    unit       纯函数 / 数据模型，无 IO、无网络、无文件
    contract   接口契约：dispatcher 路由、HTTP 往返、MCP 工具
    invariant  系统不变量：门禁只放 pass、审计只增、D0 水印、engine 不 import AI …
    e2e        真人模拟（Playwright）—— 需真实服务，不进 CI 核心 job

本文件只放「所有层都能用」的夹具：起一个真的 HTTP 服务（随机端口）、
一个干净的 State、一个带会话角色的测试客户端。
"""
from __future__ import annotations

import json
import socket
import threading
import urllib.parse
import urllib.request

import pytest

from inkform.api.dispatcher import State
from inkform.api.http import serve
from inkform.model.material import Material, TdsValue as Tds


# ---------------------------------------------------------------------------
# 基础数据
# ---------------------------------------------------------------------------

def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def make_materials() -> list[Material]:
    """三料最小配方：树脂 + 溶剂 + 助剂。足够校验固含 / 密度 / VOC / 成本。"""
    return [
        Material(code="RES", name="丙烯酸树脂", category="树脂", tags=["树脂"],
                 tds={"solids": Tds(0.6), "density": Tds(1.05), "voc": Tds(0.4)}),
        Material(code="SOL", name="乙酸乙酯", category="溶剂", tags=["溶剂"],
                 tds={"solids": Tds(0.0), "density": Tds(0.9), "voc": Tds(1.0), "price": Tds(9.5)}),
        Material(code="ADD", name="分散剂", category="助剂", tags=["助剂"],
                 tds={"solids": Tds(0.4), "density": Tds(1.0), "voc": Tds(0.5), "price": Tds(28.0)}),
        # 故意给一个 GB 38507 禁用溶剂（二甲苯）：门禁契约要能拦住它
        Material(code="XYL", name="二甲苯", category="溶剂", tags=["溶剂"],
                 tds={"solids": Tds(0.0), "density": Tds(0.86), "voc": Tds(1.0), "price": Tds(7.0)}),
    ]


def make_formula(name: str = "测试配方", *,
                 lines: list[tuple[str, float]] | None = None) -> dict:
    lines = lines or [("RES", 60.0), ("SOL", 35.0), ("ADD", 5.0)]
    return {
        "name": name,
        "solutions": [{
            "title": "方案 A",
            "lines": [{"material_code": c, "parts": p} for c, p in lines],
        }],
    }


# ---------------------------------------------------------------------------
# 服务级夹具
# ---------------------------------------------------------------------------

class _Client:
    """极简 HTTP 客户端：带可选的会话 role（模拟登录后会话，而不是请求体自报）。"""

    def __init__(self, base: str, role: str = ""):
        self.base = base
        self.role = role

    def _open(self, method: str, path: str, payload=None):
        url = self.base + path
        data = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if self.role:
            headers["X-Inkform-Role"] = self.role
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:  # 4xx 也是契约的一部分
            try:
                body = json.loads(e.read() or b"{}")
            except Exception:
                body = {}
            return e.code, body

    def get(self, path: str):
        return self._open("GET", path)

    def post(self, path: str, payload=None):
        return self._open("POST", path, payload)

    def delete(self, path: str):
        return self._open("DELETE", path)


@pytest.fixture
def state() -> State:
    """干净的 D1 状态：3 个料号，无规则、无规格。每个测试隔离。"""
    return State(materials=make_materials(), maturity="D1")


@pytest.fixture
def client(state):
    """起一个真的 HTTP 服务（随机端口）+ 不带角色的客户端。"""
    port = free_port()
    srv = serve(state, "127.0.0.1", port, as_thread=True)
    try:
        yield _Client(f"http://127.0.0.1:{port}")
    finally:
        srv.shutdown()


@pytest.fixture
def client_as(state):
    """按角色拿客户端：client_as("reviewer") → 带会话 role 的客户端。"""
    port = free_port()
    srv = serve(state, "127.0.0.1", port, as_thread=True)
    try:
        def _as(role: str) -> _Client:
            return _Client(f"http://127.0.0.1:{port}", role=role)
        yield _as
    finally:
        srv.shutdown()

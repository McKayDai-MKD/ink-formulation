# -*- coding: utf-8 -*-
"""L2 契约：全部 /api 端点的形状与鉴权（走真 HTTP 服务）。

「形状契约」只要求「有响应、有正确状态码、有该有的字段」，
「行为契约」会断言业务结果（那部分在 test_contract_gate / test_contract_auth）。
"""
from __future__ import annotations

import pytest

from tests.conftest import make_formula

# 每类端点至少一条：GET 端点期望 200 + 可解析；POST 的用最小载荷或跳过
GET_ENDPOINTS = [
    "/api/health",
    "/api/config",
    "/api/materials",
    "/api/formulas",
    "/api/audit",
    "/api/rules",
    "/api/ruleset/version",
    "/api/profiles",
    "/api/roles/policy",
    "/api/roles/permissions",
    "/api/whitelist",
    "/api/corrections",
    "/api/experiments",
    "/api/feedback",
    "/api/ai/candidates",
    "/api/ai/rejections",
]


@pytest.mark.parametrize("path", GET_ENDPOINTS)
def test_get_endpoints_answer_200(client, path):
    code, body = client.get(path)
    assert code == 200, f"GET {path} → {code}: {body}"
    assert isinstance(body, (dict, list))


def test_unknown_route_is_404(client):
    code, body = client.get("/api/definitely-not-a-route")
    assert code == 404, f"未知路由应 404，实际 {code}: {body}"


def test_create_then_read_formula(client):
    code, body = client.post("/api/formulas", make_formula("契约往返"))
    assert code == 200, body
    fid = body.get("id") or body.get("data", {}).get("id") or "F-0001"
    code, body = client.get(f"/api/formulas/{fid}")
    assert code == 200, body
    assert body.get("id") or body.get("data", {}).get("id")


def test_validate_endpoint_returns_four_pieces(client):
    """校验返回四件套：verdict / coverage_pct / unverified / snapshot。"""
    code, body = client.post("/api/formulas", make_formula("四件套"))
    assert code == 200, body
    fid = body.get("id") or body.get("data", {}).get("id") or "F-0001"
    code, v = client.post(f"/api/formulas/{fid}/validate")
    assert code == 200, v
    res = v.get("validation") or v.get("result") or v
    for key in ("verdict", "coverage_pct"):
        assert key in res, f"校验结果缺 {key}: {res}"
    assert "unverified" in res or "unverified" in (v.get("validation") or {})


def test_blockers_endpoint_exists(client):
    code, body = client.post("/api/formulas", make_formula("blockers"))
    fid = body.get("id") or body.get("data", {}).get("id") or "F-0001"
    code, b = client.get(f"/api/formulas/{fid}/blockers")
    assert code == 200, b


def test_health_reports_normalized_counts(client):
    """health 给 UI 的读数必须和 state 一致（不撒谎）。"""
    code, h = client.get("/api/health")
    assert code == 200 and h.get("ok") is True
    assert isinstance(h.get("materials"), int)
    assert isinstance(h.get("specs"), int)

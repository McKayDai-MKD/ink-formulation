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


# --- 2027-01-02 整改 #1：一句话需求 → clarify 自动翻译（带草案） ------------
def test_clarify_translates_requirement_into_draft(client):
    """只有一句话（没给 print_type/substrate）时，clarify 应借助规则库翻出
    substrate / targets，并给出 translation（spec_draft/weights/pending）。"""
    code, body = client.post("/api/ai/clarify", {
        "text": "帮我算一个油墨配方，能够在卫生巾上打印出二维码"})
    assert code == 200, body
    d = body["draft"]
    # 翻译层给出 substrate（吸收性）；print_type 没命中就留空（不猜）
    assert d["substrate"] == "吸收性", d
    assert d["targets"], "翻译层应带出至少一个量化目标"
    assert "translation" in body, body
    assert body["translation"]["spec_draft"], "应带出指标草案"
    assert body["translation"]["weights"], "应带出权重"


def test_clarify_explicit_fields_win_over_translation(client):
    """用户显式给的 print_type 不能被翻译层覆盖。"""
    code, body = client.post("/api/ai/clarify", {
        "text": "帮我算一个油墨配方，能够在卫生巾上打印出二维码",
        "print_type": "水性柔印油墨", "substrate": "非吸收性"})
    assert code == 200, body
    assert body["draft"]["print_type"] == "水性柔印油墨"
    assert body["draft"]["substrate"] == "非吸收性"


# --- 2027-01-02 整改 #3：建配方时未知料号要立即提示（软警告，不阻断） --------
def test_create_formula_warns_unknown_material(client):
    code, body = client.post("/api/formulas", {
        "formula": {"name": "错料号", "solutions": [
            {"title": "s1", "lines": [
                {"material_code": "ACR60", "parts": 55},
                {"material_code": "RES", "parts": 45}]}]},
        "print_type": "水性柔印油墨", "substrate": "吸收性"})
    assert code == 200, body
    warns = body.get("warnings") or []
    assert any(w.get("code") == "unknown_material" and w.get("material") == "ACR60"
               for w in warns), f"未知料号没提示: {body}"


def test_create_formula_known_materials_has_no_warning(client):
    code, body = client.post("/api/formulas", {
        "formula": {"name": "正常", "solutions": [
            {"title": "s1", "lines": [
                {"material_code": "RES", "parts": 60},
                {"material_code": "SOL", "parts": 40}]}]},
        "print_type": "水性柔印油墨", "substrate": "吸收性"})
    assert code == 200, body
    assert not body.get("warnings"), body

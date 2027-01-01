# -*- coding: utf-8 -*-
"""L2 契约：D-05 求解器端点 POST /api/formulas/{id}/reduce-voc。

走真 HTTP（conftest 的 client），断言的是「接口长成什么样、给什么状态码」，
以及关键行为：可达给 fraction、不可达给 floor、缺参 400、不存在 404。
"""
from __future__ import annotations

from tests.conftest import make_formula


def _make(client):
    code, out = client.post("/api/formulas", make_formula("solver-contract"))
    assert code == 200, out
    return out["id"]


def test_reduce_voc_endpoint_shape(client):
    fid = _make(client)
    code, body = client.post(f"/api/formulas/{fid}/reduce-voc",
                             {"target_voc_g_per_l": 500})
    assert code == 200, body
    assert body["id"] == fid
    assert body["target_voc_g_per_l"] == 500.0
    assert "removed_fraction" in body
    assert "floor_g_per_l" in body


def test_reduce_voc_needs_target(client):
    fid = _make(client)
    code, body = client.post(f"/api/formulas/{fid}/reduce-voc", {})
    assert code == 400


def test_reduce_voc_unknown_formula_404(client):
    code, body = client.post("/api/formulas/F-9999/reduce-voc", {"target_voc_g_per_l": 500})
    assert code == 404


def test_reduce_voc_unreachable_reports_floor(client):
    fid = _make(client)          # conftest 的 RES/SOL 混合物
    code, body = client.post(f"/api/formulas/{fid}/reduce-voc",
                             {"target_voc_g_per_l": 1})
    assert code == 200
    assert body["removed_fraction"] is None
    assert body["floor_g_per_l"] is not None and body["floor_g_per_l"] > 0


def test_reduce_voc_accepts_alias_target(client):
    fid = _make(client)
    code, body = client.post(f"/api/formulas/{fid}/reduce-voc", {"target": 500})
    assert code == 200
    assert body["target_voc_g_per_l"] == 500.0

# -*- coding: utf-8 -*-
"""L2 契约：D-06 配方求解器 POST /api/solve（给定指标上限 + 权重 → 反推配比）。

守住：
  1. 接口形状 + 返回解（x 份额之和 = 1）；
  2. 硬约束真的被满足（voc_pct 上限）；
  3. 不可行时如实报 violations，不假装有解；
  4. 类目覆盖约束生效（树脂/溶剂的份额在范围内）；
  5. 权重真的影响结果（成本优先 → 更便宜）；
  6. 指定材料白名单（allowed）只在这些料里解。
"""
from __future__ import annotations

from inkform.api.dispatcher import State
from inkform.engine.solve import SolveRequest, solve as solve_formula
from inkform.model.material import Material, TdsValue as Tds

from tests.conftest import make_materials


def _priced():
    """带价格的料（conftest 的 RES 没给 price → 权重目标算不出成本，测不了权重）。"""
    return [
        Material(code="CHEAP", name="便宜树脂", category="树脂", tags=["树脂"],
                 tds={"solids": Tds(0.6), "density": Tds(1.05), "voc": Tds(0.4), "price": Tds(2.0)}),
        Material(code="PRICEY", name="贵树脂", category="树脂", tags=["树脂"],
                 tds={"solids": Tds(0.6), "density": Tds(1.05), "voc": Tds(0.4), "price": Tds(30.0)}),
        Material(code="SOL", name="溶剂", category="溶剂", tags=["溶剂"],
                 tds={"solids": Tds(0.0), "density": Tds(0.9), "voc": Tds(1.0), "price": Tds(9.5)}),
    ]


def _solve(**kw):
    return solve_formula(make_materials(), SolveRequest(**kw))


def test_solve_returns_solution_summing_to_one():
    r = _solve(metrics={"voc_pct": {"max": 80}}, categories={"树脂": {"min": 0.3}})
    assert r.ok is True, r.violations
    assert abs(sum(r.x.values()) - 1.0) < 1e-6
    assert r.properties.get("voc_pct") is not None


def test_solve_respects_metric_ceiling():
    """硬约束：voc_pct ≤ 80 必须满足（算出来的值不能超）。"""
    r = _solve(metrics={"voc_pct": {"max": 80}})
    assert r.ok is True, r.violations
    v = r.properties.get("voc_pct")
    assert v is not None and v <= 80 + 1e-6, f"voc={v} 超了上限"


def test_solve_reports_infeasible_honestly():
    """指标上限根本达不到（比如 VOC 上限 0），必须报 violations，不能假装有解。"""
    r = _solve(metrics={"voc_pct": {"max": 0}})
    assert r.ok is False
    assert r.violations, "不可行必须给出违约清单"
    assert any("voc_pct" in v for v in r.violations), r.violations


def test_solve_respects_category_share():
    """类目覆盖：树脂份额 ≥ 0.3 → 解的树脂份额必须 ≥ 0.3。"""
    r = _solve(metrics={"voc_pct": {"max": 100}}, categories={"树脂": {"min": 0.3, "max": 0.6}})
    assert r.ok is True, r.violations
    # conf test 的 make_materials 里 RES 的 category=树脂，SOL/ADD 无类目
    share = r.category_shares.get("树脂", 0.0)
    assert 0.3 - 1e-6 <= share <= 0.6 + 1e-6, f"树脂份额 {share} 不在 [0.3,0.6]"


def test_solve_weight_changes_result():
    """权重真的起作用：成本权重越大，结果成本越低（或至少不同）。"""
    mats = _priced()
    # 先让“无权重”的解达不到最优（约束把可行域钉住），再给成本权重看它被推低
    a = solve_formula(mats, SolveRequest(metrics={"voc_pct": {"max": 100}}, categories={"树脂": {"min": 0.5}}, weights={}))
    b = solve_formula(mats, SolveRequest(metrics={"voc_pct": {"max": 100}}, categories={"树脂": {"min": 0.5}}, weights={"cost_per_kg": 10.0}))
    assert a.ok and b.ok
    ca, cb = a.properties.get("cost_per_kg"), b.properties.get("cost_per_kg")
    assert ca is not None and cb is not None
    assert cb < ca - 1e-6, f"加了成本权重成本没有变低: {ca} -> {cb}"


def test_solve_allowed_materials_only():
    """白名单：只允许用 SOL，解里就只能出现 SOL。"""
    r = _solve(metrics={"voc_pct": {"max": 100}}, allowed=["SOL"])
    assert r.ok is True
    assert set(r.x.keys()) == {"SOL"}


def test_solve_endpoint_shape(client):
    """POST /api/solve 走真 HTTP：返回解 + 属性 + 违约清单。"""
    code, body = client.post("/api/solve", {
        "metrics": {"voc_pct": {"max": 80}},
        "categories": {"树脂": {"min": 0.2}},
        "weights": {"cost_per_kg": 1.0},
    })
    assert code == 200, body
    assert "ok" in body and "x" in body and "properties" in body
    assert abs(sum(body["x"].values()) - 1.0) < 1e-6


def test_solve_endpoint_records_audit(client):
    client.post("/api/solve", {"metrics": {"voc_pct": {"max": 80}}})
    code, audit = client.get("/api/audit")
    assert code == 200
    assert any(e.get("action") == "formula.solve" for e in audit.get("data", []))


def test_solve_respects_allowed_water_only():
    """白名单（水性体系只留非VOC料）→ 解的 VOC 必须为 0（≤5% 上限）。"""
    mats = [
        Material(code="W", name="水", category="溶剂", tags=["溶剂", "水", "非VOC"],
                 tds={"solids": Tds(0.0), "density": Tds(1.0), "voc": Tds(0.0), "price": Tds(0.01)}),
        Material(code="R", name="固体丙烯酸树脂", category="树脂", tags=["树脂", "丙烯酸"],
                 tds={"solids": Tds(0.98), "density": Tds(1.124), "voc": Tds(0.02), "price": Tds(20.0)}),
        Material(code="P", name="钛白粉", category="颜料", tags=["颜料"],
                 tds={"solids": Tds(1.0), "density": Tds(4.2), "voc": Tds(0.0), "price": Tds(14.5)}),
    ]
    # 白名单只给水 + 钛白（都不是 voc>0 的溶剂型）→ VOC 应为 0
    r = solve_formula(mats, SolveRequest(metrics={"voc_pct": {"max": 5}}, allowed=["W", "P"]))
    assert r.ok is True, r.violations
    assert r.properties.get("voc_pct", 999) <= 5 + 1e-6, r.properties

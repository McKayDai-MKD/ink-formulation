# -*- coding: utf-8 -*-
"""D-05 求解器（reduce_solvent）的完整测试 —— 一个求解器该测的方方面面。

覆盖：
  1. 量纲与单调性（去溶剂越多 VOC 越低，且不超过原值）
  2. 边界（target = 当前 / target 极大 / target <= 0 / floor 恰等于 target）
  3. 可达性（可达给 fraction 且回代验证；不可达给 floor 不给数字）
  4. 与 compute_properties 一致（返回的 floor 与手算 floor 一致）
  5. 输入健壮性（缺 TDS / 未知料号 / 空方案 / 只有溶剂 / 只有树脂）
  6. 精度（60 次二分收敛，回代误差 < 0.5 g/L）
  7. 幂等与无副作用（不改 formula / materials）
  8. 多配方与方案结构（只看 solutions[0]）
"""
from __future__ import annotations

import pytest

from inkform.engine.compute import compute_properties, reduce_solvent
from inkform.model.formula import Formula, FormulaLine, FormulaSolution
from inkform.model.material import Material, TdsValue as Tds


def _mat(code, solids=None, density=None, voc=None, price=None):
    tds = {}
    if solids is not None: tds["solids"] = Tds(solids)
    if density is not None: tds["density"] = Tds(density)
    if voc is not None: tds["voc"] = Tds(voc)
    if price is not None: tds["price"] = Tds(price)
    return Material(code=code, name=code, tds=tds)


def _f(*pairs, solution_title="s"):
    return Formula(solutions=[FormulaSolution(solution_title, [FormulaLine(c, p) for c, p in pairs])])


RESIN = _mat("R", solids=0.6, density=1.05, voc=0.4, price=25)
SOLV = _mat("S", solids=0.0, density=0.88, voc=1.0, price=7.6)
MATS = {"R": RESIN, "S": SOLV}


def _voc_after(formula, mats, frac):
    """独立实现（不调 reduce_solvent 内部），用来回代校验。"""
    lines = formula.solutions[0].lines
    total = sum(l.parts for l in lines)
    mass = vol = vm = 0.0
    for l in lines:
        m = mats[l.material_code]
        s = m.tds["solids"].value
        d = m.tds["density"].value
        v = m.tds["voc"].value
        w_full = l.parts / total
        w = w_full * ((1 - frac) * (1 - s) + s)
        mass += w; vol += w / d; vm += w * v
    return vm / vol * 1000.0


def _mk(*pairs):
    return {c: MATS[c] for c, _ in pairs}


# --- 1. 单调性 -------------------------------------------------------------
def test_voc_after_is_monotone_decreasing_in_frac():
    f = _f(("R", 50), ("S", 50))
    vals = [_voc_after(f, MATS, fr) for fr in (0.0, 0.25, 0.5, 0.75, 1.0)]
    assert all(vals[i] > vals[i + 1] for i in range(len(vals) - 1)), vals


def test_reduce_never_returns_negative_or_above_one():
    f = _f(("R", 50), ("S", 50))
    for target in (100, 200, 300, 400, 600, 1000):
        r = reduce_solvent(f, MATS, target)
        if r["removed_fraction"] is not None:
            assert 0.0 <= r["removed_fraction"] <= 1.0, (target, r)


# --- 2. 边界 -------------------------------------------------------------
def test_target_already_met_returns_zero_removed():
    f = _f(("R", 50), ("S", 50))
    cur = compute_properties(f, MATS)["voc_g_per_l"]
    r = reduce_solvent(f, MATS, cur)          # 目标 == 当前
    assert r["removed_fraction"] == 0.0
    assert r["floor_g_per_l"] == cur


def test_target_above_current_returns_zero_removed():
    f = _f(("R", 50), ("S", 50))
    r = reduce_solvent(f, MATS, 10_000)
    assert r["removed_fraction"] == 0.0


def test_target_zero_is_not_reachable_for_a_resin():
    f = _f(("R", 100),)                       # 纯树脂：自带溶剂，VOC 永远 > 0
    r = reduce_solvent(f, MATS, 0.0)
    assert r["removed_fraction"] is None
    assert r["floor_g_per_l"] is not None and r["floor_g_per_l"] > 0


def test_target_equal_to_floor_is_reachable_at_one():
    """目标恰等于 floor 时，最多可去掉全部自由溶剂（frac=1）。"""
    f = _f(("R", 50), ("S", 50))
    floor = _voc_after(f, MATS, 1.0)
    r = reduce_solvent(f, MATS, floor)
    assert r["removed_fraction"] is not None
    assert abs(r["removed_fraction"] - 1.0) < 0.02, r


# --- 3. 可达性（回代）------------------------------------------------------
@pytest.mark.parametrize("target", [560, 500, 480, 450, 430])
def test_reachable_target_round_trips_to_target(target):
    f = _f(("R", 50), ("S", 50))
    r = reduce_solvent(f, MATS, target)
    assert r["removed_fraction"] is not None, (target, r)
    got = _voc_after(f, MATS, r["removed_fraction"])
    assert abs(got - target) < 0.5, f"回代 VOC {got:.2f} != 目标 {target}"


@pytest.mark.parametrize("target", [100, 200, 300, 400])
def test_below_floor_reports_floor_and_refuses_a_number(target):
    f = _f(("R", 50), ("S", 50))
    r = reduce_solvent(f, MATS, target)
    assert r["removed_fraction"] is None, (target, r)
    assert r["floor_g_per_l"] is not None
    assert r["floor_g_per_l"] == round(_voc_after(f, MATS, 1.0), 1)


# --- 4. 与 compute_properties 一致 ----------------------------------------
def test_floor_matches_manual_computation():
    f = _f(("R", 60), ("S", 40))
    r = reduce_solvent(f, MATS, 1.0)          # 肯定不可达
    manual_floor = round(_voc_after(f, MATS, 1.0), 1)
    assert r["floor_g_per_l"] == manual_floor, (r, manual_floor)


def test_floor_is_current_voc_when_no_free_solvent():
    # 纯树脂：floor 就是它自己（没有自由溶剂可去）
    f = _f(("R", 100),)
    cur = compute_properties(f, MATS)["voc_g_per_l"]
    r = reduce_solvent(f, MATS, cur)
    assert r["floor_g_per_l"] == cur


# --- 5. 输入健壮性 ---------------------------------------------------------
def test_unknown_material_reports_cannot_compute():
    f = _f(("R", 50), ("ZZZ", 50))
    r = reduce_solvent(f, MATS, 300)
    assert r["removed_fraction"] is None
    assert "reason" in r


def test_missing_tds_reports_cannot_compute():
    mats = {"R": _mat("R", solids=0.6)}        # 缺 density / voc
    f = _f(("R", 100),)
    r = reduce_solvent(f, mats, 300)
    assert r["removed_fraction"] is None
    assert r.get("reason") or r.get("floor_g_per_l") is None


def test_empty_solution_is_handled():
    f = Formula(solutions=[])                 # 没有方案
    r = reduce_solvent(f, MATS, 300)
    assert r["removed_fraction"] is None


def test_only_solvent_is_allowed():
    f = _f(("S", 100),)                       # 纯溶剂
    r = reduce_solvent(f, MATS, 100)          # 去掉部分溶剂可到 100
    assert r["removed_fraction"] is not None


def test_parts_with_zero_total_is_handled():
    f = _f(("R", 0), ("S", 0))
    r = reduce_solvent(f, MATS, 300)
    assert r["removed_fraction"] is None


# --- 6. 精度 -------------------------------------------------------------
def test_binary_search_converges_tightly():
    f = _f(("R", 50), ("S", 50))
    r = reduce_solvent(f, MATS, 450)
    got = _voc_after(f, MATS, r["removed_fraction"])
    assert abs(got - 450) < 0.1, f"got {got:.3f}"


# --- 7. 幂等 / 无副作用 ----------------------------------------------------
def test_reduce_does_not_mutate_inputs():
    f = _f(("R", 50), ("S", 50))
    before = (f.solutions[0].lines[0].parts, f.solutions[0].lines[1].parts,
              MATS["R"].tds["voc"].value)
    reduce_solvent(f, MATS, 450)
    after = (f.solutions[0].lines[0].parts, f.solutions[0].lines[1].parts,
             MATS["R"].tds["voc"].value)
    assert before == after


def test_reduce_is_deterministic():
    f = _f(("R", 50), ("S", 50))
    a = reduce_solvent(f, MATS, 450)
    b = reduce_solvent(f, MATS, 450)
    assert a == b


# --- 8. 方案结构 -----------------------------------------------------------
def test_only_first_solution_is_used():
    f = Formula(solutions=[
        FormulaSolution("A", [FormulaLine("R", 50), FormulaLine("S", 50)]),
        FormulaSolution("B", [FormulaLine("R", 90), FormulaLine("S", 10)]),
    ])
    r = reduce_solvent(f, MATS, 500)
    # 用 A（50/50）算的；B 的 VOC 会低得多，若误用 B 结果会不同
    assert r["removed_fraction"] is not None
    got = _voc_after(f, MATS, r["removed_fraction"])
    assert abs(got - 500) < 0.5

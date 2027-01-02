# -*- coding: utf-8 -*-
"""L2 契约：门禁（只有 pass 能进 published）+ 状态迁移 + 审计。**

这是系统最值钱的一条承诺：
    「不满足就不许进正式历史；被拒要给出 reason 和 blockers。」
契约测试守的就是「这个承诺在 HTTP 上真的成立」。
"""
from __future__ import annotations

import pytest

from tests.conftest import make_formula


def _create(client, formula=None):
    code, body = client.post("/api/formulas", formula or make_formula())
    assert code == 200, f"建配方失败: {code} {body}"
    return body.get("id") or body.get("data", {}).get("id") or "F-0001"


def test_good_formula_publishes(client):
    """干净配方：建 → 校验 pass → 发布 200。"""
    fid = _create(client)
    code, body = client.post(f"/api/formulas/{fid}/publish", {"who": "boss"})
    assert code == 200, f"好配方发布失败: {code} {body}"
    assert body.get("state") == "published"


def test_banned_solvent_is_rejected_not_published(client):
    """含 GB 38507 禁用溶剂（二甲苯）→ reject → 发布必须 422 + blockers。"""
    f = make_formula("含二甲苯", lines=[("XYL", 40.0), ("RES", 60.0)])
    code, body = client.post("/api/formulas", f)
    assert code == 200, f"建配方失败: {code} {body}"
    fid = body.get("id") or body.get("data", {}).get("id")
    assert body.get("verdict") == "reject", f"应判 reject，实际: {body.get('verdict')}"

    code, pub = client.post(f"/api/formulas/{fid}/publish", {"who": "boss"})
    assert code == 422, f"reject 配方竟然能发布: {code} {pub}"
    assert pub.get("blockers"), "被拒必须给 blockers"
    assert pub.get("reason"), "被拒必须给 reason"


def test_non_pass_never_enters_published(client):
    """不变量（HTTP 层）：任何 verdict != pass 的配方，publish 后状态不能是 published。"""
    f = make_formula("含二甲苯-2", lines=[("XYL", 30.0), ("RES", 70.0)])
    code, body = client.post("/api/formulas", f)
    fid = body.get("id") or body.get("data", {}).get("id")
    code, pub = client.post(f"/api/formulas/{fid}/publish", {"who": "boss"})
    assert code != 200 or pub.get("state") != "published"


def test_publish_audit_records_event(client):
    """发布成功必须进审计（只增不改）。"""
    fid = _create(client)
    client.post(f"/api/formulas/{fid}/publish", {"who": "auditor"})
    code, body = client.get("/api/audit")
    assert code == 200
    events = body.get("data") or body.get("events") or []
    assert any("publish" in str(e) for e in events), f"审计里没有 publish 事件: {events[-5:]}"


def test_unknown_formula_publish_is_404(client):
    code, body = client.post("/api/formulas/F-9999/publish", {"who": "x"})
    assert code == 404


# --- 2027-01-02 P0：未声明 scope 不得给 pass ---------------------------------
def test_scope_unclear_never_passes():
    """spec 需要声明印刷方式/承印物才能判断，未声明时 verdict 不能是 pass。

    否则新人会看到绿色「通过 PASS」，其实是「没数据可判」。
    """
    from inkform.engine.validate import validate
    from inkform.model.formula import Formula, FormulaLine, FormulaSolution
    from inkform.model.material import Material, TdsValue as Tds
    from inkform.model.rule import Spec

    mats = [Material(code="R1", name="树脂", tags=["树脂"],
                     tds={"solids": Tds(0.6), "density": Tds(1.05), "voc": Tds(0.4)})]
    f = Formula(solutions=[FormulaSolution("A", [FormulaLine("R1", 100)])])
    # 这条 spec 带 scope_print_type → 没传 print_type 就没法判
    sp = Spec(metric="voc_pct", max=5, unit="%", scope_print_type="水性柔印油墨",
              source="GB 38507-2020 表1")
    res = validate(f, mats, specs=[sp], data_maturity="D1")  # 故意不传 print_type
    assert res.verdict != "pass", f"未声明 scope 竟然给了 pass: {res.verdict}"
    assert any(u.get("metric") == "spec_scope_unclear" for u in res.unverified)


def test_unverified_is_deduped():
    """P1：同 metric+reason 的 unverified 合并成 1 条（19 条「needs print_type」不该淹界面）。"""
    from inkform.engine.validate import validate
    from inkform.model.formula import Formula, FormulaLine, FormulaSolution
    from inkform.model.material import Material, TdsValue as Tds
    from inkform.model.rule import Spec

    mats = [Material(code="R1", name="树脂", tags=["树脂"],
                     tds={"solids": Tds(0.6), "density": Tds(1.05), "voc": Tds(0.4)})]
    f = Formula(solutions=[FormulaSolution("A", [FormulaLine("R1", 100)])])
    specs = [Spec(metric="voc_pct", max=5, unit="%", scope_print_type="水性柔印油墨",
                  source="GB 38507-2020 表1") for _ in range(5)]
    res = validate(f, mats, specs=specs, data_maturity="D1")
    sc = [u for u in res.unverified if u.get("metric") == "spec_scope_unclear"]
    assert len(sc) == 1, f"重复未校验没合并: {len(sc)}"
    assert sc[0].get("merged_count") == 5, sc[0]

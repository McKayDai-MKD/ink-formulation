# -*- coding: utf-8 -*-
"""端到端演示（最小验证版）：一句话 → 需求单 → 方案 → 用真引擎算+判。

用法:  python e2e_demo.py "帮我算一个油墨配方，能够在卫生巾上打印出二维码"
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
SRC = os.path.join(HERE, "..", "..", "..", "Temp", "gh-src", "ink-formulation", "src")
sys.path.insert(0, SRC)

from req_to_specs import load_rules, derive  # noqa: E402
from inkform.engine.validate import validate  # noqa: E402
from inkform.engine.compute import reduce_solvent, compute_properties  # noqa: E402
from inkform.model.formula import Formula, FormulaLine, FormulaSolution  # noqa: E402
from inkform.model.material import Material, TdsValue as Tds  # noqa: E402
from inkform.model.rule import RuleSet, Spec  # noqa: E402

# 演示用做法（D0 样例仅用于走通链路，非行业真实值）：3 料，水性丙烯酸体系
MATS = [
    Material(code="RES", name="水性丙烯酸乳液(样例)", category="树脂", tags=["树脂"],
             tds={"solids": Tds(0.45), "density": Tds(1.06), "voc": Tds(0.03), "price": Tds(16.0)}),
    Material(code="WAT", name="去离子水", category="溶剂", tags=["溶剂"],
             tds={"solids": Tds(0.0), "density": Tds(1.0), "voc": Tds(0.0), "price": Tds(0.01)}),
    Material(code="ADD", name="分散剂", category="助剂", tags=["助剂"],
             tds={"solids": Tds(0.4), "density": Tds(1.0), "voc": Tds(0.0), "price": Tds(28.0)}),
]
BY_CODE = {m.code: m for m in MATS}

def make_formula(res: float, wat: float, add: float) -> Formula:
    return Formula(name="演示配方", solutions=[FormulaSolution(title="s1", lines=[
        FormulaLine("RES", res), FormulaLine("WAT", wat), FormulaLine("ADD", add)])])

SPECS = None
def load_specs():
    global SPECS
    if SPECS is None:
        raw = json.load(open(os.path.join(SRC, "..", "data", "rules-from-gb38507.json"), encoding="utf-8"))
        SPECS = [Spec(**s) for s in raw["specs"]]
    return SPECS

def main() -> int:
    req = sys.argv[1] if len(sys.argv) > 1 else "帮我算一个油墨配方，能够在卫生巾上打印出二维码"
    rules = load_rules()
    plan = derive(req, rules)

    # 1) 需求单摘要
    print("=" * 60)
    print("【1】需求单（翻译层产出）")
    print("需求:", plan["requirement"])
    print("基材:", plan["substrate_profiles"], "| 工艺:", plan["process"])
    print("法规:", plan["regulations"])
    print("权重:", plan["weights"])

    # 2) 候选方案：按 树脂:水:助剂 扫描，挑固含/VOC/成本 落在合理区间的
    print("\n【2】候选配方（引擎真算）")
    cands = []
    for res in (45, 50, 55, 60):
        for add in (3, 5, 7):
            wat = 100 - res - add
            f = make_formula(res, wat, add)
            p = compute_properties(f, BY_CODE)
            cands.append((res, add, wat, p))
    for res, add, wat, p in cands:
        print(f"  树脂{res}/水{wat}/助剂{add}: 固含={p['solids_pct']}% 密度={p['density']} "
              f"VOC={p['voc_pct']}% 成本={p['cost_per_kg']}元/kg")

    # 3) 用选中的一个走 validate（工艺/基材按需求给：卫生巾→柔印/吸收性？未给→按 paper_absorbent 默认）
    res, add, wat, _ = cands[3]
    f = make_formula(res, wat, add)
    v = validate(f, MATS, ruleset=RuleSet(version="demo"), specs=load_specs(),
                 print_type="水性柔印油墨", substrate="吸收性", data_maturity="D1")
    print("\n【3】引擎判定（示例：按 水性柔印/吸收性 场景）")
    print("  配方: 树脂%d/水%d/助剂%d" % (res, wat, add))
    print("  verdict:", v.verdict, "| coverage:", v.coverage_pct)
    print("  props:", {k: v.properties.get(k) for k in ("solids_pct", "density", "voc_pct", "cost_per_kg")})
    for x in v.findings:
        print("  finding:", x.severity, "|", x.message)
    for u in v.unverified[:3]:
        print("  unverified:", u.get("metric"), "-", u.get("reason"))

    # 4) 求解器：VOC 降到上限需要去掉多少挥发分
    tgt = None
    for x in v.findings:
        if x.metric_hint if hasattr(x, "metric_hint") else False:
            pass
    r = reduce_solvent(f, BY_CODE, 5.0)
    print("\n【4】求解器（把 VOC 压到 5% 上限）:", r)

    print("\n【5】待确认（不猜的项）")
    for p in plan["pending"]:
        print("  -", p)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

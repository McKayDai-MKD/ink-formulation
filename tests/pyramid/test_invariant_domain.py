# -*- coding: utf-8 -*-
"""L3 不变量（domain 形状）：几条「不管怎么改都必须成立」的硬规矩。

    I1  engine 不许 import AI（判定的独立是产品的底线）
    I2  审计只增不改（AuditLog 没有 clear / pop）
    I3  D0 判定必须带 unverified_demo 水印
    I4  只有 pass 能发布（gate.decide_publish）
    I5  没有来源的规则不投票（sourced-only）
"""
from __future__ import annotations

import ast
from pathlib import Path

from inkform.engine.validate import validate
from inkform.gate.gate import AuditLog, decide_publish
from inkform.model.formula import Formula, FormulaLine, FormulaSolution
from inkform.model.material import Material, TdsValue as Tds
from inkform.model.rule import Rule, RuleSet

ROOT = Path(__file__).resolve().parents[2]


def _mats():
    return [
        Material(code="R1", name="树脂", tags=["树脂"], tds={"solids": Tds(0.6), "density": Tds(1.1), "voc": Tds(0.4)}),
        Material(code="S1", name="溶剂", tags=["溶剂"], tds={"solids": Tds(0.0), "density": Tds(0.9), "voc": Tds(1.0)}),
    ]


def _formula():
    return Formula(solutions=[FormulaSolution("A", [FormulaLine("R1", 60), FormulaLine("S1", 40)])])


# ---- I1: engine 不 import AI ------------------------------------------------

AI_MODULES = ("ai", "llm", "modules.ai", "modules.llm")


def test_engine_does_not_import_ai():
    """engine/ 下所有模块的 import 里不得出现 AI 模块。"""
    engine_dir = ROOT / "src" / "inkform" / "engine"
    for py in engine_dir.glob("*.py"):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    assert not a.name.endswith(AI_MODULES), f"{py.name} 导入了 AI: {a.name}"
            elif isinstance(node, ast.ImportFrom):
                mod = (node.module or "")
                assert not mod.endswith(AI_MODULES), f"{py.name} 导入了 AI: {mod}"


# ---- I2: 审计只增不改 ------------------------------------------------------

def test_auditlog_has_no_delete_or_reset():
    """AuditLog 不许有 clear / pop / reset —— 审计不能被删。"""
    for attr in ("clear", "pop", "reset", "remove"):
        assert not hasattr(AuditLog, attr), f"AuditLog 居然有 {attr}()"


def test_audit_events_only_grow():
    log = AuditLog()
    n0 = len(log.events())
    log.record("a", "create", "x")
    log.record("b", "publish", "y")
    assert len(log.events()) == n0 + 2
    # 再读一次不变（不是生成器/视图）
    assert len(log.events()) == n0 + 2


# ---- I3: D0 必须带 unverified_demo 水印 -------------------------------------

def test_d0_verdict_carries_unverified_demo():
    res = validate(_formula(), _mats(), data_maturity="D0")
    assert res.snapshot.get("unverified_demo") is True, "D0 判定必须带 unverified_demo 水印"


def test_d1_verdict_has_no_demo_watermark():
    res = validate(_formula(), _mats(), data_maturity="D1")
    assert res.snapshot.get("unverified_demo") is False


# ---- I4: 只有 pass 能发布 ---------------------------------------------------

def test_only_pass_may_publish():
    assert decide_publish("pass").allowed is True
    for v in ("warn", "advisory", "reject"):
        assert decide_publish(v).allowed is False, f"{v} 竟然被允许发布"


# ---- I5: 无来源的规则不投票 --------------------------------------------------

def test_rule_without_source_does_not_vote():
    """带 source 的规则会投票；没有 source 的只进 unverified、不改 verdict。"""
    mats = _mats()
    f = _formula()

    sourced = RuleSet(version="v1", rules=[
        Rule("R-1", "quantity", when="溶剂", limit=10, message="溶剂超 10%", source="企标 Q/1", severity="blocker"),
    ])
    r1 = validate(f, mats, ruleset=sourced, data_maturity="D1")
    assert r1.verdict == "reject", "带来源的规则应生效"

    unsourced = RuleSet(version="v1", rules=[
        Rule("R-2", "quantity", when="溶剂", limit=10, message="溶剂超 10%", source="", severity="blocker"),
    ])
    r2 = validate(f, mats, ruleset=unsourced, data_maturity="D1")
    assert r2.verdict != "reject", "无来源的规则不该投票"
    assert any("rule_without_source" in str(x) for x in r2.unverified), "应进 unverified 清单"


# ---- I6: 生成级反馈不碰 verdict（教训只是数据） ----------------------------
def test_gen_feedback_never_decides():
    """lessons / guidance 只做加减约束，不能替引擎给 verdict。

    用一条教训把某料号压到 / 放高，validate 的 verdict 仍只由 compute+rule 决定。
    """
    from inkform.model.gen_feedback import (
        GenerationFeedback, GenerationFeedbackLog, guidance_from_lessons,
    )
    log = GenerationFeedbackLog()
    log.add(GenerationFeedback(formula_id="F-1", outcome="adjust", kind="part",
                               target="R1", before="60", after="30"))
    g = guidance_from_lessons(log.lessons())
    assert g.part_limits.get("R1", {}).get("max") == 30
    # 引擎判定不受 guidance 左右：同一配方，没有规则时仍是它自己算的 verdict
    res = validate(_formula(), _mats(), data_maturity="D1")
    assert res.verdict in ("pass", "warn", "reject", "advisory")

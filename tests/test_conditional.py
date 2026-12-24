"""C-02: conditional rules evaluate on computed props; unparseable -> unverified."""

from inkform.engine.trial import Condition, eval_condition, parse_condition
from inkform.engine.validate import validate
from inkform.model.formula import Formula, FormulaLine, FormulaSolution
from inkform.model.material import Material, TdsValue as Tds
from inkform.model.rule import Rule, RuleSet


def _mats():
    return [Material(code="R", name="R", tags=["树脂"],
                     tds={"solids": Tds(1.0), "density": Tds(1.0), "voc": Tds(0.9)})]


def test_parse_and_eval_condition():
    c = parse_condition("voc_pct > 75")
    assert (c.lhs, c.op, c.value) == ("voc_pct", ">", 75.0)
    assert eval_condition(c, {"voc_pct": 80}) is True
    assert eval_condition(c, {"voc_pct": 50}) is False
    assert eval_condition(c, {}) is None            # metric missing -> unknown, never guessed
    try:
        parse_condition("极性")
        raise AssertionError("should reject free text")
    except ValueError:
        pass


def test_conditional_rule_fires_on_real_props():
    rs = RuleSet(version="v1", rules=[Rule("R-C", "conditional", when="voc_pct > 75",
                                           message="VOC 过高", source="企标 Q/1", severity="warning")])
    f = Formula(solutions=[FormulaSolution("s", [FormulaLine("R", 100)])])
    r = validate(f, _mats(), ruleset=rs, data_maturity="D1")
    assert any(x.rule_id == "R-C" for x in r.findings)
    assert r.verdict == "warn"


def test_conditional_rule_does_not_fire_when_false():
    rs = RuleSet(version="v1", rules=[Rule("R-C", "conditional", when="voc_pct > 95",
                                           message="VOC 过高", source="企标 Q/1", severity="warning")])
    f = Formula(solutions=[FormulaSolution("s", [FormulaLine("R", 100)])])
    r = validate(f, _mats(), ruleset=rs, data_maturity="D1")
    assert not any(x.rule_id == "R-C" for x in r.findings)


def test_conditional_on_missing_metric_is_unverified():
    rs = RuleSet(version="v1", rules=[Rule("R-C", "conditional", when="viscosity < 30",
                                           message="x", source="企标 Q/1")])
    f = Formula(solutions=[FormulaSolution("s", [FormulaLine("R", 100)])])
    r = validate(f, _mats(), ruleset=rs, data_maturity="D1")
    assert any(u["metric"] == "conditional_rule" for u in r.unverified)

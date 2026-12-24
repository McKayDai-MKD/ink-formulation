"""Rule library: the six kinds are actually read, versioned, and vote only with a source."""

from inkform.engine.validate import validate
from inkform.model.formula import Formula, FormulaLine, FormulaSolution
from inkform.model.material import Material
from inkform.model.rule import Rule, RuleSet


def _mats():
    return [
        Material(code="RES", name="树脂A", tags=["导电"]),
        Material(code="INS", name="绝缘料B", tags=["绝缘"]),
        Material(code="SOL", name="溶剂C", tags=["极性"]),
        Material(code="ADD", name="分散剂D", tags=["分散剂"]),
        Material(code="NOBOUND", name="某料E", tags=["颜料"]),
    ]


def _f(*pairs):
    return Formula(
        solutions=[
            FormulaSolution(
                title="s",
                lines=[
                    FormulaLine(material_code=c, parts=p, range_max=r if r is not None else None)
                    for c, p, r in pairs
                ],
            )
        ]
    )


def _rs(*rules, version="r1"):
    return RuleSet(version=version, rules=list(rules))


def test_mutual_exclusion_flags():
    rs = _rs(Rule("R-X", "mutual_exclusion", when="导电", then="绝缘",
                  source="企标 Q/X-1", severity="blocker"))
    res = validate(_f(("RES", 50, None), ("INS", 50, None)), _mats(), ruleset=rs, data_maturity="D1")
    assert res.verdict == "reject"
    assert any(f.rule_id == "R-X" for f in res.findings)


def test_dependency_flags_missing():
    rs = _rs(Rule("R-D", "dependency", when="导电", then="分散剂",
                  source="企标 Q/X-2", severity="warning"))
    res = validate(_f(("RES", 100, None)), _mats(), ruleset=rs, data_maturity="D1")
    assert res.verdict == "warn"
    assert any(f.rule_id == "R-D" for f in res.findings)


def test_quantity_limit_flags():
    rs = _rs(Rule("R-Q", "quantity", when="极性", limit=40, source="企标 Q/X-3", severity="warning"))
    res = validate(_f(("SOL", 60, None), ("RES", 40, None)), _mats(), ruleset=rs, data_maturity="D1")
    assert any(f.rule_id == "R-Q" for f in res.findings)


def test_no_upper_limit_flags_missing_bound():
    rs = _rs(Rule("R-N", "no_upper_limit", when="颜料", source="企标 Q/X-4", severity="warning"))
    res = validate(_f(("NOBOUND", 10, None), ("RES", 90, None)), _mats(), ruleset=rs, data_maturity="D1")
    assert any(f.rule_id == "R-N" for f in res.findings)


def test_rule_without_source_does_not_vote_and_is_unverified():
    rs = _rs(Rule("R-NOSRC", "mutual_exclusion", when="导电", then="绝缘", source="",
                  severity="blocker"))
    res = validate(_f(("RES", 50, None), ("INS", 50, None)), _mats(), ruleset=rs, data_maturity="D1")
    assert res.verdict != "reject"
    assert any(u["metric"] == "rule_without_source" for u in res.unverified)
    assert not any(f.rule_id == "R-NOSRC" for f in res.findings)


def test_conditional_is_reported_unverified_not_passed():
    rs = _rs(Rule("R-C", "conditional", when="极性", then="solids>=40", source="企标 Q/X-5"))
    res = validate(_f(("SOL", 100, None)), _mats(), ruleset=rs, data_maturity="D1")
    assert any(u["metric"] == "conditional_rule" for u in res.unverified)


def test_ruleset_version_is_recorded_in_snapshot():
    rs = _rs(Rule("R-Q", "quantity", when="极性", limit=90, source="企标 Q/X-3"), version="2026.12.24")
    res = validate(_f(("SOL", 100, None)), _mats(), ruleset=rs, data_maturity="D1")
    assert res.snapshot["rules_version"] == "2026.12.24"


def test_reject_wins_over_warn():
    rs = _rs(
        Rule("R-W", "quantity", when="极性", limit=10, source="企标 Q/X-3", severity="warning"),
        Rule("R-X", "mutual_exclusion", when="导电", then="绝缘", source="企标 Q/X-1", severity="blocker"),
    )
    res = validate(_f(("SOL", 50, None), ("RES", 30, None), ("INS", 20, None)), _mats(),
                   ruleset=rs, data_maturity="D1")
    assert res.verdict == "reject"

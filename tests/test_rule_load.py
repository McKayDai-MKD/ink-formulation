"""Load the Strapi property-rule records into a RuleSet (the missing link)."""

import json
from pathlib import Path

from inkform.engine.validate import validate
from inkform.model.formula import Formula, FormulaLine, FormulaSolution
from inkform.model.material import Material
from inkform.model.rule_load import rules_from_property_rules, specs_from_property_rules

SEED = Path(__file__).resolve().parent.parent / "cms" / "seed" / "data" / "property-rule.json"


def _records():
    return json.loads(SEED.read_text(encoding="utf-8"))


def test_seed_records_produce_a_ruleset_with_five_kinds():
    rs = rules_from_property_rules(_records(), default_source="", version="seed")
    kinds = {r.kind for r in rs.rules}
    # the seed has: mutual_exclusion, dependency, conditional, ratio, quantity(+untagged)
    assert {"mutual_exclusion", "dependency", "conditional", "ratio", "quantity"} <= kinds
    assert rs.version == "seed"
    assert len(rs.rules) >= 8


def test_without_source_no_rule_votes_but_all_are_listed_unverified():
    rs = rules_from_property_rules(_records(), default_source="")
    assert all(r.source == "" for r in rs.rules)
    mats = [Material(code="RES", name="树脂", tags=["导电"]), Material(code="INS", name="绝缘", tags=["绝缘"])]
    f = Formula(solutions=[FormulaSolution("s", [FormulaLine("RES", 50), FormulaLine("INS", 50)])])
    res = validate(f, mats, ruleset=rs, data_maturity="D1")
    assert res.verdict != "reject"
    assert sum(1 for u in res.unverified if u["metric"] == "rule_without_source") == len(rs.rules)


def test_with_source_the_seed_rules_vote():
    rs = rules_from_property_rules(_records(), default_source="企标 Q/INK-001", version="2026.12.24")
    # 导电 + 绝缘 together triggers the mutual exclusion rule (blocker)
    mats = [Material(code="RES", name="树脂", tags=["导电"]), Material(code="INS", name="绝缘", tags=["绝缘"])]
    f = Formula(solutions=[FormulaSolution("s", [FormulaLine("RES", 50), FormulaLine("INS", 50)])])
    res = validate(f, mats, ruleset=rs, data_maturity="D1")
    assert res.verdict == "reject"
    assert any("mutual" in x.rule_id for x in res.findings)
    assert res.snapshot["rules_version"] == "2026.12.24"


def test_specs_carry_the_voc_limit():
    specs = specs_from_property_rules(_records())
    assert specs and specs[0].metric == "voc_g_per_l"
    assert specs[0].max == 300.0

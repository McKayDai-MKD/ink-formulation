"""The researched data is usable by the engine: real-typical values + sourced limits.

These are *typical* values gathered from public sources (see data/*.json _sources),
not the factory's TDS — so they exercise D1 math but the profiles stay D0 until
the factory confirms them.
"""

import json
from pathlib import Path

from inkform.engine.compute import compute_properties
from inkform.engine.validate import validate
from inkform.model.formula import Formula, FormulaLine, FormulaSolution
from inkform.model.material import Material, TdsValue

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def _materials():
    raw = json.loads((DATA / "materials-researched.json").read_text(encoding="utf-8"))
    out = []
    for m in raw["materials"]:
        tds = {k: TdsValue(float(v)) for k, v in m["tds"].items()}
        out.append(Material(code=m["code"], name=m["name"], aliases=m.get("aliases", []),
                            category=m.get("category", ""), tags=m.get("tags", []), tds=tds))
    return out


def _specs():
    raw = json.loads((DATA / "rules-from-gb38507.json").read_text(encoding="utf-8"))
    return raw["specs"], raw["banned_solvents"]


def test_researched_materials_load_and_carry_tds():
    mats = _materials()
    assert len(mats) >= 12
    by = {m.code: m for m in mats}
    assert by["XYL"].tds["density"].value == 0.86
    assert by["ACR60"].tds["solids"].value == 0.60
    assert by["TIO2"].tds["density"].value == 4.2
    assert all(m.tds for m in mats), "every material needs at least one TDS value"


def test_real_formula_computes_solids_and_density():
    mats = {m.code: m for m in _materials()}
    f = Formula(solutions=[FormulaSolution("s", [
        FormulaLine("ACR60", 50), FormulaLine("BAC", 15), FormulaLine("PM", 10),
        FormulaLine("TIO2", 18), FormulaLine("DISP", 1.5), FormulaLine("DEFO", 0.5),
    ])])
    p = compute_properties(f, mats)
    assert p["solids_pct"] is not None and 0 < p["solids_pct"] < 100
    assert p["density"] is not None and 0.8 < p["density"] < 2.0
    assert p["cost_per_kg"] is not None and p["cost_per_kg"] > 0


def test_gb38507_limits_are_all_sourced():
    specs, banned = _specs()
    assert len(specs) == 19, "GB 38507-2020 has 19 limit rows"
    assert all("GB 38507-2020" in s["source"] for s in specs)
    assert all(s["unit"] == "%" for s in specs)   # oil ink VOC limit is mass %, NOT g/L
    assert banned and all("附录A" in b["source"] for b in banned)


def test_validate_with_sourced_spec_as_a_rule_votes():
    """A GB-sourced VOC limit can vote in D2; an unsourced one cannot."""
    from inkform.model.rule import Rule, RuleSet

    mats = _materials()
    f = Formula(solutions=[FormulaSolution("s", [
        FormulaLine("ACR60", 50), FormulaLine("BAC", 15), FormulaLine("TIO2", 18),
    ])])
    rs = RuleSet(version="GB38507-2020", rules=[
        Rule("GB-VOC-1", "quantity", when="VOC", limit=10,
             message="VOC 超过 10%", source="GB 38507-2020 表1（示例取用）", severity="blocker"),
    ])
    res = validate(f, mats, ruleset=rs, data_maturity="D2")
    # 溶剂型配方里 VOC 占比肯定超 10% -> 这条 sourced 规则投票 -> reject
    assert res.verdict == "reject"
    assert res.snapshot["rules_version"] == "GB38507-2020"

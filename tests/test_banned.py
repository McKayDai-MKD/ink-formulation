"""GB 38507-2020 附录A banned-solvent check is a hard rule."""

import json
from pathlib import Path

from inkform.engine.banned import find_banned
from inkform.engine.validate import validate
from inkform.model.formula import Formula, FormulaLine, FormulaSolution
from inkform.model.material import Material, TdsValue

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "materials-researched.json"


def _materials():
    raw = json.loads(DATA.read_text(encoding="utf-8"))
    return [Material(code=m["code"], name=m["name"], tags=m.get("tags", []),
                     aliases=m.get("aliases", []),
                     tds={k: TdsValue(float(v)) for k, v in m["tds"].items()})
            for m in raw["materials"]]


def _f(*codes):
    return Formula(solutions=[FormulaSolution("s", [FormulaLine(c, 50) for c in codes])])


def test_xylene_is_flagged():
    by = {m.code: m for m in _materials()}
    hits = find_banned(by, _f("XYL"))
    assert any(h.solvent == "二甲苯" for h in hits)
    assert all(h.source.startswith("GB 38507-2020") for h in hits)


def test_xylene_in_a_formula_makes_it_reject():
    res = validate(_f("XYL", "ACR-S"), _materials(), data_maturity="D2")
    assert res.verdict == "reject"
    assert any(f.rule_id.startswith("banned:") for f in res.findings)
    assert any("GB 38507-2020" in (f.source or "") for f in res.findings)


def test_no_banned_in_a_clean_formula():
    res = validate(_f("ACR-S", "BAC"), _materials(), data_maturity="D2")
    assert not any(f.rule_id.startswith("banned:") for f in res.findings)


def test_premixed_resin_is_not_falsely_flagged():
    """ACR60 is a resin supplied in xylene — its name is not a 'banned additive'
    entry, so a substring hit on '二甲苯' would be a false positive."""
    by = {m.code: m for m in _materials()}
    assert find_banned(by, _f("ACR60")) == []

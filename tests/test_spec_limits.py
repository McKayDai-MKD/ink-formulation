"""GB 38507-2020 limits wired into validate(): sourced specs can vote."""

import json
from pathlib import Path

from inkform.engine.validate import validate
from inkform.model.formula import Formula, FormulaLine, FormulaSolution
from inkform.model.material import Material, TdsValue
from inkform.model.rule import Spec

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def _materials():
    raw = json.loads((DATA / "materials-researched.json").read_text(encoding="utf-8"))
    return {m["code"]: Material(code=m["code"], name=m["name"],
                                tds={k: TdsValue(float(v)) for k, v in m["tds"].items()})
            for m in raw["materials"]}


def _specs():
    return json.loads((DATA / "rules-from-gb38507.json").read_text(encoding="utf-8"))["specs"]


def _spec_obj(d):
    return Spec(metric=d["metric"], max=d["max"], unit=d["unit"],
                scope_print_type=d.get("scope_print_type", ""),
                source=d["source"], rule_version=d.get("rule_version", ""))


def _solvent_formula():
    # a solvent-borne gravure ink: high VOC -> must exceed the 75% solvent-ink limit?
    return Formula(solutions=[FormulaSolution("s", [
        FormulaLine("ACR60", 50), FormulaLine("BAC", 15), FormulaLine("PM", 10),
        FormulaLine("TIO2", 18), FormulaLine("DISP", 1.5), FormulaLine("DEFO", 0.5),
    ])])


def test_unsourced_spec_does_not_vote():
    specs = [Spec(metric="voc_pct", max=10, unit="%", scope_print_type="", source="")]
    res = validate(_solvent_formula(), list(_materials().values()), specs=specs,
                   print_type="凹印油墨", data_maturity="D2")
    assert any(u["metric"] == "spec_without_source" for u in res.unverified)
    assert not any(f.rule_id.startswith("spec:") for f in res.findings)


def test_sourced_spec_votes_and_rejects_a_big_overshoot():
    specs = [Spec(metric="voc_pct", max=10, unit="%", scope_print_type="凹印油墨",
                  source="GB 38507-2020 表1 溶剂油墨·凹印油墨")]
    res = validate(_solvent_formula(), list(_materials().values()), specs=specs,
                   print_type="凹印油墨", data_maturity="D2")
    assert res.properties["voc_pct"] > 10
    assert res.verdict == "reject"
    assert any(f.rule_id.startswith("spec:voc_pct") for f in res.findings)


def test_spec_scope_must_match_the_print_type():
    specs = [Spec(metric="voc_pct", max=10, unit="%", scope_print_type="凹印油墨",
                  source="GB 38507-2020 表1 溶剂油墨·凹印油墨")]
    # a 胶印 formula should not be hit by the 凹印 rule
    res = validate(_solvent_formula(), list(_materials().values()), specs=specs,
                   print_type="胶印油墨", data_maturity="D2")
    assert not any(f.rule_id.startswith("spec:") for f in res.findings)


def test_spec_without_print_type_is_unverified_not_passed():
    specs = [Spec(metric="voc_pct", max=10, unit="%", scope_print_type="凹印油墨",
                  source="GB 38507-2020 表1")]
    res = validate(_solvent_formula(), list(_materials().values()), specs=specs,
                   print_type="", data_maturity="D2")
    assert any(u["metric"] == "spec_scope_unclear" for u in res.unverified)
    assert not any(f.rule_id.startswith("spec:") for f in res.findings)


def test_all_19_gb38507_rows_are_loadable_as_specs():
    raw = _specs()
    specs = [_spec_obj(d) for d in raw]
    assert len(specs) == 19
    assert all(s.source.startswith("GB 38507-2020") for s in specs)


def test_substrate_scope_needs_the_substrate_declared():
    """GB 38507 的水性油墨限值按承印物分档（吸收性/非吸收性）——没声明就只能是未校验。"""
    from inkform.engine.validate import validate as V

    mat = Material(code="M", name="M", tds={"solids": TdsValue(1.0), "voc": TdsValue(0.5)})
    f = Formula(solutions=[FormulaSolution("s", [FormulaLine("M", 100)])])
    spec = Spec(metric="voc_pct", max=15, unit="%", scope_print_type="凹印油墨",
                scope_substrate="吸收性", source="GB 38507-2020 表1 水性油墨·凹印·吸收性承印物")
    # no substrate declared -> unverified, not passed
    r1 = V(f, [mat], specs=[spec], print_type="水性凹印油墨", data_maturity="D2")
    assert any(u["metric"] == "spec_scope_unclear" for u in r1.unverified)
    # substrate declared and matching -> the limit applies (50% > 15 -> reject)
    r2 = V(f, [mat], specs=[spec], print_type="水性凹印油墨", substrate="吸收性", data_maturity="D2")
    assert r2.verdict == "reject"

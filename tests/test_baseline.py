"""Baseline gap closure: dicts, formula views, corrections in flow, blockers, explain, trial, dictionaries, BOM."""

import json

from inkform.api.dispatcher import State, dispatch
from inkform.engine.blockers import checklist
from inkform.engine.explain import explain, replay, snapshot_inputs
from inkform.engine.trial import trial_rule
from inkform.engine.validate import validate
from inkform.model.bom import bom_from_solution, diff as bom_diff
from inkform.model.dicts import default_dictionaries
from inkform.model.feedback import Feedback, apply_feedback
from inkform.model.formula import Formula, FormulaLine, FormulaSolution, ProcessStep, to_production
from inkform.model.match import Corrections, resolve_name
from inkform.model.material import Material, TdsValue as Tds, build_index
from inkform.model.rule import Rule, RuleSet, Spec, ValidationResult


def _mat(code="M1", **kw):
    return Material(code=code, name=kw.pop("name", code), **kw)


# --- A-05 dictionaries ------------------------------------------------------

def test_dictionaries_canonicalise_and_catch_typos():
    d = default_dictionaries()
    assert d["substrates"].has("吸收性") and d["substrates"].has("纸张")
    assert d["substrates"].canonical("纸张") == "吸收性"
    assert d["print_types"].canonical("凹版") == "凹印油墨"
    assert not d["substrates"].has("吸吸性")


# --- B-01/B-03/B-04 formula object layer ------------------------------------

def test_formula_normalised_and_production_view():
    sol = FormulaSolution("s", [FormulaLine("A", 60), FormulaLine("B", 40)])
    norm = sol.normalized()
    assert norm.total_parts() == 100.0
    sheet = to_production(sol, batch_kg=1000, loss_pct=2.0)
    assert sheet.lines[0].kg == 600.0
    assert sheet.lines[0].kg_with_loss == 612.0  # 600 * 1.02


def test_formula_premix_expands_into_solution():
    f = Formula(name="x", solutions=[FormulaSolution("s", [FormulaLine("RESIN", 50), FormulaLine("SOLV", 50)])],
                premixes={"PREMIX": FormulaSolution("p", [FormulaLine("A", 80), FormulaLine("B", 20)])})
    f2 = Formula(name="x", solutions=[FormulaSolution("s", [FormulaLine("RESIN", 50), FormulaLine("PREMIX", 50)])],
                 premixes=f.premixes)
    ex = f2.expand()
    parts = {l.material_code: l.parts for l in ex.solutions[0].lines}
    assert parts["RESIN"] == 50 and abs(parts["A"] - 40.0) < 1e-6 and abs(parts["B"] - 10.0) < 1e-6


def test_formula_process_steps_and_range_validation():
    s = FormulaSolution("s", [FormulaLine("A", 50, range_min=40, range_max=60, stage="研磨")])
    assert s.lines[0].stage == "研磨"
    try:
        FormulaLine("A", 1, range_min=60, range_max=40)
        raise AssertionError("should reject inverted range")
    except ValueError:
        pass


def test_bom_derived_from_formula_and_diff():
    sol = FormulaSolution("s", [FormulaLine("A", 60), FormulaLine("B", 40)])
    bom = bom_from_solution(sol, "产品X")
    assert {l.material_code for l in bom.lines} == {"A", "B"}
    assert bom_diff(sol, bom) == []
    sol2 = FormulaSolution("s", [FormulaLine("A", 70), FormulaLine("B", 30)])
    assert any("不一致" in d for d in bom_diff(sol2, bom))


# --- F-06 corrections wired into validate -----------------------------------

def test_corrections_resolve_a_miswritten_code_in_validate():
    mats = [_mat("ACR60-BAC", name="热塑性丙烯酸树脂（60% 乙酸丁酯溶液）", tags=["树脂"],
                 tds={"solids": Tds(0.6), "voc": Tds(0.4), "density": Tds(1.0)})]
    f = Formula(solutions=[FormulaSolution("s", [FormulaLine("ACR60", 50), FormulaLine("ACR60", 50)])])
    assert validate(f, mats, data_maturity="D1").coverage_pct == 0.0
    corr = Corrections(); corr.add("ACR60", "ACR60-BAC", by="alice")
    r = validate(f, mats, data_maturity="D1", corrections=corr)
    assert r.coverage_pct == 100.0


def test_correction_memory_resolves_name():
    mats = [_mat("ACR60-BAC", name="热塑性丙烯酸树脂（60% 乙酸丁酯溶液）",
                 aliases=["热塑性丙烯酸树脂(60%乙酸丁酯溶液)"])]
    idx = build_index(mats)
    assert resolve_name("热塑性丙烯酸树脂（60%乙酸丁酯溶液）", idx) is not None
    assert resolve_name("ACR60", idx) is None
    c = Corrections(); c.add("ACR60", "ACR60-BAC")
    assert resolve_name("ACR60", idx, c).code == "ACR60-BAC"


# --- E-02 blockers + E-04 signature + E-05 explain --------------------------

def test_blocking_checklist_reports_what_blocks():
    vr = ValidationResult(verdict="warn", coverage_pct=43.0,
                          unverified=[{"metric": "x", "reason": "y"}],
                          findings=[])
    items = checklist("warn", vr, coverage_threshold=60.0, has_bom=False)
    codes = {i.code for i in items}
    assert "verdict_warn" in codes and "coverage_low" in codes and "bom_missing" in codes


def test_blockers_endpoint_lists_items_without_bom():
    st = State(materials=[_mat("M1", tds={"solids": Tds(1.0)})], maturity="D1")
    code, out = dispatch(st, "POST", "/api/formulas", {"formula": {"name": "f", "solutions": [
        {"title": "s", "lines": [{"material_code": "M1", "parts": 100}]}]}})
    fid = out["id"]
    code, b = dispatch(st, "GET", f"/api/formulas/{fid}/blockers")
    assert code == 200 and any(x["code"] == "bom_missing" for x in b["blockers"])
    # sign it
    code, s = dispatch(st, "POST", f"/api/formulas/{fid}/sign", {"who": "alice"})
    assert code == 200 and s["signatures"] == ["alice"]


def test_explain_and_replay_round_trip():
    mats = [_mat("M1", tds={"solids": Tds(1.0), "density": Tds(1.0), "voc": Tds(0.5)})]
    f = Formula(solutions=[FormulaSolution("s", [FormulaLine("M1", 100)])])
    inputs = {"materials": [{"code": "M1", "name": "M1",
                             "tds": {"solids": 1.0, "density": 1.0, "voc": 0.5}}],
              "formula": {"name": "f", "solutions": [{"title": "s", "lines": [{"material_code": "M1", "parts": 100}]}]},
              "rules_version": "", "rules": [], "specs": [],
              "print_type": "", "substrate": "", "data_maturity": "D1"}
    r = validate(f, mats, data_maturity="D1", inputs=inputs)
    lines = explain(r)
    assert any("verdict = pass" in x for x in lines)
    rep = replay(snapshot_inputs(r)["snapshot"])
    assert rep["verdict"] == r.verdict


# --- C-04 trial ---------------------------------------------------------------

def test_trial_rule_flags_unknown_tag_and_missing_source():
    mats = [_mat("M1", tags=["树脂"])]
    r1 = trial_rule(Rule("R1", "mutual_exclusion", when="树脂", then="不存在标签", source="企标"), mats)
    assert not r1.ok and any("不在物料库" in p for p in r1.problems)
    r2 = trial_rule(Rule("R2", "quantity", when="树脂", source="", limit=10), mats)
    assert r2.ok and any("没有 source" in w for w in r2.warnings)


# --- G-01/G-03 experiments + feedback through Rest --------------------------

def test_experiment_and_feedback_routes():
    st = State(materials=[_mat("M1", tds={"solids": Tds(1.0)})], maturity="D0")
    code, out = dispatch(st, "POST", "/api/experiments",
                         {"id": "E-1", "formula_version": "F-0001",
                          "results": [{"metric": "viscosity", "value": 25, "unit": "s"}]})
    assert code == 200 and out["results"][0]["metric"] == "viscosity"
    code, fb = dispatch(st, "POST", "/api/feedback",
                        {"experiment_id": "E-1", "outcome": "fail", "target_kind": "material",
                         "target_id": "M1", "change": "solids wrong", "who": "alice"})
    assert code == 200 and fb["n"] == 1
    code, bad = dispatch(st, "POST", "/api/feedback",
                         {"experiment_id": "E-1", "outcome": "fail", "target_kind": "material",
                          "target_id": "NOPE", "change": "x"})
    assert code == 404


def test_feedback_apply_changes_material_tds():
    mats = [_mat("M1", tds={"solids": Tds(0.5)})]
    fb = Feedback("E-1", "fail", "material", "M1", change="solids")
    msg = apply_feedback(fb, mats, RuleSet(), field_name="solids", value=0.55)
    assert "0.55" in msg and mats[0].tds["solids"].value == 0.55

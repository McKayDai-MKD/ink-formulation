"""Remaining code-solvable gaps: F-08, field redaction, evidence, version diff, rule changes, audit fields."""

import hashlib
import os
import tempfile

from inkform.api.dispatcher import State, dispatch
from inkform.api.formulas import FormulaStore, compare_versions
from inkform.engine.validate import validate
from inkform.model.formula import Formula, FormulaLine, FormulaSolution
from inkform.model.importing import ImportProposal, decide, confirm
from inkform.model.material import Material, TdsValue as Tds
from inkform.model.rule import Rule, RuleSet
from inkform.modules.ai import Candidate, ProposedLine, RejectionLog
from inkform.modules.import_flow import apply_rule_changes


def _mats():
    return [Material(code="M1", name="M1", tags=["树脂"],
                     tds={"solids": Tds(1.0), "price": Tds(25.0)}),
            Material(code="M2", name="M2")]


# --- F-08 negative preference -------------------------------------------------

def test_rejection_log_suppresses_after_threshold():
    r = RejectionLog()
    c = Candidate("c", [ProposedLine("M1", 60), ProposedLine("坏料", 40)])
    assert len(r.filter(c).lines) == 2
    r.record("material", "坏料"); r.record("material", "坏料")
    assert ("material", "坏料") in r.suppressed()
    assert [l.name for l in r.filter(c).lines] == ["M1"]
    assert r.warnings()


def test_f08_route_round_trip():
    st = State(materials=_mats(), maturity="D1")
    code, out = dispatch(st, "POST", "/api/ai/reject", {"kind": "material", "value": "坏料",
                                                         "reason": "不存在", "who": "alice"})
    assert code == 200 and out["n"] == 1
    dispatch(st, "POST", "/api/ai/reject", {"kind": "material", "value": "坏料", "who": "alice"})
    code, out = dispatch(st, "GET", "/api/ai/rejections")
    assert out["suppressed"] == [["material", "坏料"]]


# --- E-04 field redaction ------------------------------------------------------

def test_price_is_redacted_for_non_owner_roles():
    st = State(materials=_mats(), maturity="D1")
    st.role = "viewer"
    code, out = dispatch(st, "GET", "/api/materials")
    assert code == 200
    tds = out["data"][0]["tds"]
    assert "price" not in tds and "solids" in tds
    st.role = "owner"
    code, out = dispatch(st, "GET", "/api/materials")
    assert "price" in out["data"][0]["tds"]


# --- A-02 / L-06: who entered it, and the original file kept -------------------

def test_confirm_records_who_and_when_and_evidence_hash(tmp_path):
    f = tmp_path / "tds.pdf"
    f.write_bytes(b"fake-pdf-bytes")
    cat = []
    proposal = ImportProposal("新料", code="NEW1", fields={"solids": 0.5},
                              source_doc="TDS.pdf", source_page="p2",
                              evidence="tds.pdf",
                              evidence_hash=hashlib.sha256(f.read_bytes()).hexdigest())
    st = decide(proposal, cat)
    m = confirm(st, who="alice", catalog=cat)
    tv = m.tds["solids"]
    assert tv.audited_by == "alice" and tv.audited_at
    assert m.evidence == "tds.pdf" and len(m.evidence_hash) == 64


# --- B-02: version diff ---------------------------------------------------------

def test_compare_versions_shows_line_changes():
    st = State(materials=_mats(), maturity="D1")
    body1 = {"formula": {"name": "f", "solutions": [{"title": "s", "lines": [
        {"material_code": "M1", "parts": 60}, {"material_code": "M2", "parts": 40}]}]}}
    code, out = dispatch(st, "POST", "/api/formulas", body1)
    fid = out["id"]
    body2 = {"formula": {"name": "f", "solutions": [{"title": "s", "lines": [
        {"material_code": "M1", "parts": 70}, {"material_code": "M2", "parts": 30}]}]}}
    dispatch(st, "POST", f"/api/formulas/{fid}/validate", body2)
    code, d = dispatch(st, "GET", f"/api/formulas/{fid}/versions")
    assert code == 200
    assert any(x["change"] == "changed" and x["code"] == "M1" and x["from"] == 60 and x["to"] == 70
               for x in d["diff"])


# --- C-03 / B-02: rule changes bump version and keep history ------------------

def test_rule_change_requires_name_and_keeps_history():
    rs = RuleSet(version="v1", rules=[Rule("R1", "quantity", when="树脂", limit=10, source="企标")])
    new = Rule("R1", "quantity", when="树脂", limit=20, source="企标")
    try:
        apply_rule_changes([("R1", new)], rs, by="")
        raise AssertionError("should need a name")
    except ValueError:
        pass
    apply_rule_changes([("R1", new)], rs, by="alice", reason="放宽用量")
    assert rs.version.endswith("+1") and rs.history[-1].rule_id == "R1"
    assert rs.rules[0].limit == 20


def test_rule_change_over_rest():
    st = State(materials=_mats(), maturity="D1")
    st.ruleset = RuleSet(version="v1", rules=[Rule("R1", "quantity", when="树脂", limit=10,
                                                    source="企标")])
    code, out = dispatch(st, "POST", "/api/rules/change", {
        "who": "alice", "reason": "放宽",
        "changes": [{"rule_id": "R1", "kind": "quantity", "when": "树脂", "limit": 20,
                     "source": "企标"}]})
    assert code == 200 and out["version"] == "v1+1"


# --- I-03 smoke: benchmark route exists and returns a number -------------------

def test_benchmark_accepts_small_n():
    st = State(materials=_mats(), maturity="D1")
    code, out = dispatch(st, "POST", "/api/benchmark", {
        "formula": {"solutions": [{"title": "s", "lines": [{"material_code": "M1", "parts": 100}]}]},
        "n": 3})
    assert code == 200 and isinstance(out["ms_per_validate"], float)


# --- end-to-end demo: no LLM, real dispatcher -----------------------------------

def test_run_demo_reaches_published():
    from inkform.modules.import_flow import run_demo

    out = run_demo()
    assert out["verdict"] == "pass"
    assert out["state"] == "published"
    steps = {s["step"]: s for s in out["steps"]}
    assert steps["create_formula"]["code"] == 200
    assert steps["publish"]["code"] == 200
    assert steps["explain"]["lines"][0].startswith("verdict = pass")


def test_run_demo_for_a_dirty_formula_is_refused():
    from inkform.modules.import_flow import run_demo

    bad = {"name": "含二甲苯", "solutions": [{"title": "s", "lines": [
        {"material_code": "XYL", "parts": 100}]}]}
    out = run_demo(formula=bad)
    assert out["verdict"] == "reject"
    assert out["state"] != "published"       # the gate refused it

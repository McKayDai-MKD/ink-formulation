"""More P1 coverage: matching, import staging, feedback, experiments, profiles, API, MCP."""

import pytest

from inkform.api.dispatcher import State, dispatch
from inkform.mcp.server import McpServer
from inkform.model.experiment import Experiment, judge
from inkform.model.feedback import Feedback, apply_feedback
from inkform.model.formula import Formula, FormulaLine, FormulaSolution
from inkform.model.importing import ImportProposal, confirm, decide
from inkform.model.material import Material, TdsValue as Tds
from inkform.model.match import Corrections, coverage, resolve_name
from inkform.model.rule import Rule, RuleSet
from inkform.profiles.profile import Profile, default_profile


# ---- matching -------------------------------------------------------------

def test_normalisation_resolves_alias_and_correction_resolves_miss():
    m = Material(code="ACR60", name="热塑性丙烯酸树脂（60% 二甲苯溶液）")
    idx = {m.code: m, "热塑性丙烯酸树脂(60%二甲苯溶液)": m}
    assert resolve_name("热塑性丙烯酸树脂(60%二甲苯溶液)", idx) is m
    assert resolve_name("别的名字", idx) is None
    corr = Corrections()
    corr.add("别的名字", "ACR60")
    assert resolve_name("别的名字", idx, corr) is m
    assert coverage({"热塑性丙烯酸树脂(60%二甲苯溶液)": 50, "未知": 50}, idx)[0] == 50.0


# ---- import staging -------------------------------------------------------

def test_import_staging_is_not_a_direct_write():
    cat = [Material(code="A", name="树脂A", tds={"solids": Tds(0.5)})]
    st = decide(ImportProposal(name="树脂B", fields={"solids": 0.4}), cat)
    assert st.decision == "new"
    assert len(cat) == 1          # nothing written yet
    confirm(st, who="alice", catalog=cat)
    assert len(cat) == 2 and st.confirmed_by == "alice"


def test_import_conflict_needs_a_human_and_a_who():
    cat = [Material(code="A", name="树脂A", tds={"solids": Tds(0.5)})]
    st = decide(ImportProposal(name="树脂A", fields={"solids": 0.6}), cat)
    assert st.decision == "conflict"
    assert "solids" in st.reason
    with pytest.raises(ValueError):
        confirm(st, who="", catalog=cat)     # no human -> refused


def test_import_same_values_is_revision_no_change():
    cat = [Material(code="A", name="树脂A", tds={"solids": Tds(0.5)})]
    st = decide(ImportProposal(name="树脂A", fields={"solids": 0.5}), cat)
    assert st.decision == "revision"


# ---- feedback -------------------------------------------------------------

def test_feedback_must_point_at_a_real_target():
    mat = Material(code="A", name="树脂A")
    rs = RuleSet("r1", [Rule("R-1", "quantity", when="溶剂", limit=40, source="企标")])
    with pytest.raises(ValueError):
        apply_feedback(Feedback("e1", "fail", "material", "NOPE", change="x"), [mat], rs, field_name="solids", value=1)
    assert apply_feedback(Feedback("e1", "fail", "material", "A", change="x"), [mat], rs,
                          field_name="solids", value=0.55) == "A.solids = 0.55"
    assert mat.tds["solids"].value == 0.55


def test_feedback_for_rule_requires_change():
    rs = RuleSet("r1", [Rule("R-1", "quantity", when="溶剂", limit=40, source="企标")])
    with pytest.raises(ValueError):
        apply_feedback(Feedback("e1", "fail", "rule", "R-1", change=""), [], rs)
    out = apply_feedback(Feedback("e1", "fail", "rule", "R-1", change="limit 40->35"), [], rs)
    assert "R-1" in out


# ---- experiments ----------------------------------------------------------

def test_experiment_judge_marks_unverified_not_pass():
    e = Experiment("e1")
    e.add("viscosity", 20)
    out = judge(e.results, [{"metric": "viscosity", "min": 15, "max": 30},
                            {"metric": "adhesion", "min": 1, "max": 5}])
    assert out[0]["status"] == "pass"
    assert out[1]["status"] == "unverified"


# ---- profiles -------------------------------------------------------------

def test_profile_axes_are_independent():
    p = Profile("D0", "G0", {"mod-import": True})
    assert p.watermark is True and p.can_publish_directly is False
    assert p.module_enabled("mod-import") is False   # needs D1
    p2 = Profile("D1", "G1", {"mod-import": True})
    assert p2.watermark is False and p2.can_publish_directly is True
    assert p2.module_enabled("mod-import") is True
    assert default_profile().data_maturity == "D0"


# ---- API dispatcher -------------------------------------------------------

def test_api_validate_and_publish_gate():
    st = State(materials=[Material(code="A", name="A", tds={"solids": Tds(1.0)})])
    code, out = dispatch(st, "POST", "/api/validate", {
        "formula": {"solutions": [{"title": "s", "lines": [{"material_code": "A", "parts": 100}]}]},
        "maturity": "D1", "coverage_threshold": 60.0})
    assert code == 200 and out["verdict"] == "pass"
    assert out["snapshot"]["unverified_demo"] is False

    code, out = dispatch(st, "POST", "/api/publish", {"verdict": "advisory"})
    assert code == 422 and out["ok"] is False
    code, out = dispatch(st, "POST", "/api/publish", {"verdict": "pass"})
    assert code == 200 and out["ok"] is True
    assert len(st.audit.events()) >= 2


def test_api_404s_are_404():
    st = State()
    assert dispatch(st, "GET", "/api/materials/NOPE")[0] == 404
    assert dispatch(st, "GET", "/api/nope")[0] == 404


# ---- MCP ------------------------------------------------------------------

def test_mcp_read_tools_work_write_tools_need_a_grant_and_everything_is_audited():
    st = State(materials=[Material(code="A", name="A", tds={"solids": Tds(1.0)})])
    srv = McpServer(st, allow_write=False)
    assert any(t["name"] == "validate_formula" for t in srv.tools())

    code, out = srv.call("list_materials")
    assert code == 200 and len(out["data"]) == 1
    assert srv.call("create_experiment", {"experiment": {}})[0] == 403

    srv2 = McpServer(st, allow_write=True)
    assert srv2.call("create_experiment", {"experiment": {}}, caller="claude")[0] == 200
    # every call recorded, with the caller
    assert any(e.who == "claude" for e in st.audit.events())
    assert any("mcp:list_materials" in e.action for e in st.audit.events())

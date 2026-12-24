"""AI layer contract, lifecycle, lineage, webhook, benchmark over REST."""

from inkform.api.dispatcher import State, dispatch
from inkform.model.lineage import BatchRecord, Lineage, LotRecord
from inkform.model.match import Corrections
from inkform.model.material import Material, TdsValue as Tds
from inkform.model.status import Lifecycle
from inkform.modules.ai import Candidate, ProposedLine, clarify, generate_candidates
from inkform.modules.webhook import WebhookDispatcher


def _mats():
    return [
        Material(code="ACR60-BAC", name="热塑性丙烯酸树脂（60% 乙酸丁酯溶液）",
                 aliases=["热塑性丙烯酸树脂(60%乙酸丁酯溶液)"], tags=["树脂"],
                 tds={"solids": Tds(0.6), "density": Tds(1.0), "voc": Tds(0.4)}),
        Material(code="BAC", name="醋酸丁酯", tags=["溶剂"],
                 tds={"solids": Tds(0.0), "density": Tds(0.88), "voc": Tds(1.0)}),
    ]


# --- F-01 ------------------------------------------------------------------

def test_clarify_asks_when_required_fields_missing():
    d = clarify("做个油墨")
    assert set(d.missing) and not (d.missing == [])
    d2 = clarify("凹印油墨", print_type="凹印油墨", substrate="吸收性", targets={"voc_pct": 75})
    assert d2.missing == []


# --- F-02 / F-04 -----------------------------------------------------------

def test_candidate_lines_are_checked_not_trusted():
    cand = Candidate("c1", [ProposedLine("热塑性丙烯酸树脂（60%乙酸丁酯溶液）", 60),
                            ProposedLine("醋酸丁酯", 30),
                            ProposedLine("魔法树脂", 10)], rationale="r")
    checked = generate_candidates(clarify("x", print_type="凹印油墨", substrate="吸收性",
                                          targets={"voc_pct": 75}),
                                  _mats(), model="m1", prompt_version="p3",
                                  snippets=["s1"], proposals=[cand])
    c = checked[0]
    assert c.resolved[0]["code"] == "ACR60-BAC"          # normalisation resolved it
    assert c.resolved[1]["code"] == "BAC"
    assert c.resolved[2]["unregistered"] is True
    assert "魔法树脂" in c.report
    assert c.candidate.provenance["model"] == "m1"       # F-05 provenance


def test_candidate_lines_resolve_through_human_correction():
    corr = Corrections(); corr.add("ACR60", "ACR60-BAC", by="alice")
    cand = Candidate("c", [ProposedLine("ACR60", 100)])
    c = generate_candidates(clarify("x", print_type="凹印油墨", substrate="吸收性",
                                    targets={"voc_pct": 75}), _mats(),
                            proposals=[cand], corrections=corr)[0]
    assert c.resolved[0]["code"] == "ACR60-BAC"


# --- REST flow ---------------------------------------------------------------

def test_rest_ai_flow_from_clarify_to_candidates_and_versioning():
    st = State(materials=_mats(), maturity="D1")
    code, out = dispatch(st, "POST", "/api/ai/clarify", {"text": "凹印油墨",
                                                          "print_type": "凹印油墨"})
    assert code == 200 and out["ready"] is False and out["draft"]["missing"]

    code, out = dispatch(st, "POST", "/api/ai/candidates", {
        "text": "凹印油墨", "print_type": "凹印油墨", "substrate": "吸收性",
        "targets": {"voc_pct": 75},
        "proposals": [{"title": "c", "lines": [
            {"name": "热塑性丙烯酸树脂（60%乙酸丁酯溶液）", "parts": 60},
            {"name": "醋酸丁酯", "parts": 40},
            {"name": "魔法树脂", "parts": 1}]}]})
    assert code == 200 and out["version"] == 1
    assert out["candidates"][0]["unregistered"] is True
    assert "非结论" in out["notice"]

    dispatch(st, "POST", "/api/ai/candidates", {
        "text": "再来一次", "print_type": "凹印油墨", "substrate": "吸收性",
        "targets": {"voc_pct": 75}, "proposals": []})
    code, lst = dispatch(st, "GET", "/api/ai/candidates")
    assert len(lst["versions"]) == 2                     # F-09 versions are kept


def test_rest_correction_applies_to_later_candidate():
    st = State(materials=_mats(), maturity="D1")
    code, _ = dispatch(st, "POST", "/api/ai/correct", {"name": "ACR60", "code": "ACR60-BAC",
                                                        "who": "alice"})
    assert code == 200
    code, out = dispatch(st, "POST", "/api/ai/candidates", {
        "text": "x", "print_type": "凹印油墨", "substrate": "吸收性", "targets": {"voc_pct": 75},
        "proposals": [{"title": "c", "lines": [{"name": "ACR60", "parts": 100}]}]})
    assert out["candidates"][0]["unregistered"] is False


# --- A-04 lifecycle -----------------------------------------------------------

def test_lifecycle_retire_replace_reinstate():
    mats = _mats()
    lc = Lifecycle()
    m = lc.transition(mats, "ACR60-BAC", "replace", who="alice", replaced_by="BAC",
                      reason="换料")
    assert m.status == "replaced" and m.replaced_by == "BAC"
    m = lc.transition(mats, "ACR60-BAC", "reinstate", who="alice")
    assert m.status == "active"
    try:
        lc.transition(mats, "NOPE", "retire", who="alice")
        raise AssertionError("should reject unknown code")
    except ValueError:
        pass
    try:
        lc.transition(mats, "BAC", "retire", who="")
        raise AssertionError("should reject missing who")
    except ValueError:
        pass


def test_retired_material_is_excluded_by_validate():
    st = State(materials=_mats(), maturity="D1")
    code, out = dispatch(st, "POST", "/api/materials/retire", {"code": "BAC", "who": "alice"})
    assert code == 200 and out["status"] == "retired"
    code, v = dispatch(st, "POST", "/api/validate", {"formula": {"name": "f", "solutions": [
        {"title": "s", "lines": [{"material_code": "ACR60-BAC", "parts": 60},
                                 {"material_code": "BAC", "parts": 40}]}]}})
    assert v["coverage_pct"] < 100


# --- G-05 lineage ---------------------------------------------------------------

def test_lineage_trace_from_result_to_formula_and_lots():
    lin = Lineage()
    lin.add_batch(BatchRecord("B-1", "E-1", "F-0001",
                              lots=[LotRecord("L-77", "ACR60-BAC", "某树脂厂")],
                              results=[{"metric": "viscosity", "value": 25}]))
    t = lin.trace_result("B-1", "viscosity")
    assert t["formula_version"] == "F-0001" and t["lots"][0]["lot"] == "L-77"
    assert lin.trace_result("B-1", "nope") is None


# --- H-06 webhook ---------------------------------------------------------------

def test_webhook_emits_through_injected_transport():
    seen = []
    wh = WebhookDispatcher(["http://hook/1"], transport=lambda url, payload: (seen.append((url, payload)) or True))
    out = wh.emit("formula.published", {"id": "F-0001"})
    assert out == [True] and seen[0][1]["event"] == "formula.published"


# --- I-03 benchmark ---------------------------------------------------------------

def test_benchmark_route_reports_ms():
    st = State(materials=[Material(code="M", name="M",
                                   tds={"solids": Tds(1.0), "voc": Tds(0.5)})], maturity="D1")
    code, out = dispatch(st, "POST", "/api/benchmark", {
        "formula": {"solutions": [{"title": "s", "lines": [{"material_code": "M", "parts": 100}]}]},
        "n": 5})
    assert code == 200 and out["ms_per_validate"] > 0

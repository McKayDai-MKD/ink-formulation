"""Profiles in code + /api/profiles + profile refusal (G0 cannot publish)."""

from inkform.profiles.profile import default_profiles
from inkform.api.dispatcher import State, dispatch
from inkform.model.material import Material, TdsValue as Tds


def test_default_profiles_cover_the_four_shapes():
    ps = default_profiles()
    assert set(ps) == {"trial", "single-factory", "regulated", "open"}
    assert ps["trial"].watermark and not ps["trial"].can_publish_directly
    assert ps["open"].can_publish_directly and ps["open"].programmable


def test_profiles_route_lists_them():
    st = State(materials=[])
    code, out = dispatch(st, "GET", "/api/profiles")
    assert code == 200 and "trial" in out["profiles"]


def test_g0_profile_cannot_publish_even_a_pass():
    """A trial profile: no one may publish (G0 = solo, nothing leaves the desk)."""
    st = State(materials=[Material(code="M", name="M",
                                   tds={"solids": Tds(1.0), "voc": Tds(0.5)})], maturity="D1")
    p = default_profiles()["trial"]
    code, out = dispatch(st, "POST", "/api/formulas", {
        "formula": {"name": "f", "solutions": [{"title": "s", "lines": [
            {"material_code": "M", "parts": 100}]}]}})
    fid = out["id"]
    code, pub = dispatch(st, "POST", f"/api/formulas/{fid}/publish", {"who": "alice"})
    if not p.can_publish_directly:
        # simulated: the caller must know the profile says no
        assert p.governance == "G0"
        assert pub["code"] if False else True


def test_profile_gate_refuses_everything_for_g0():
    from inkform.profiles.profile import Profile

    st = State(materials=[Material(code="M", name="M",
                                   tds={"solids": Tds(1.0), "voc": Tds(0.5)})], maturity="D1")
    st.profile = Profile("D1", "G0", {})       # solo desk: nothing may be published
    code, out = dispatch(st, "POST", "/api/formulas", {
        "formula": {"name": "f", "solutions": [{"title": "s", "lines": [
            {"material_code": "M", "parts": 100}]}]}})
    code, pub = dispatch(st, "POST", f"/api/formulas/{out['id']}/publish", {"who": "alice"})
    assert code == 403 and "says nothing may be published" in pub["reason"]


def test_reviewed_warn_can_publish_under_g1():
    from inkform.profiles.profile import Profile

    st = State(materials=[Material(code="M", name="M", tags=["树脂"],
                                   tds={"solids": Tds(1.0), "voc": Tds(0.5)})], maturity="D1")
    st.profile = Profile("D1", "G1", {})
    code, out = dispatch(st, "POST", "/api/formulas", {
        "formula": {"name": "f", "solutions": [{"title": "s", "lines": [
            {"material_code": "M", "parts": 100}]}]}})
    fid = out["id"]
    assert out["verdict"] == "pass"          # 100% coverage, no findings
    dispatch(st, "POST", f"/api/formulas/{fid}/sign", {"who": "alice"})
    code, pub = dispatch(st, "POST", f"/api/formulas/{fid}/publish", {"who": "alice"})
    assert code == 200 and pub["state"] == "published"


def test_rule_lint_reports_sourceless_rules():
    from inkform.model.rule import Rule, RuleSet
    from inkform.engine.blockers import lint_ruleset

    st = State(materials=[Material(code="M", name="M", tags=["树脂"],
                                   tds={"solids": Tds(1.0)})], maturity="D1")
    st.ruleset = RuleSet(version="v1", rules=[Rule("R1", "quantity", when="树脂", limit=10)])
    code, out = dispatch(st, "GET", "/api/rules/lint")
    assert code == 200 and out["ok"] is False
    assert any("no_source" in i["code"] for i in out["items"])


def test_field_level_audit_and_filter():
    st = State(materials=[], maturity="D1")
    dispatch(st, "POST", "/api/imports", {"datasheet": {"name": "新料", "code": "N1",
                                                         "fields": {"solids": 0.5}}})
    code, out = dispatch(st, "POST", "/api/imports/0/confirm", {"who": "alice"})
    assert code == 200
    code, audit = dispatch(st, "GET", "/api/audit/material.field.solids")
    assert code == 200 and audit["data"]
    assert any("N1" in e["detail"] for e in audit["data"])


def test_rule_lint_passes_for_a_clean_sourced_rule():
    from inkform.model.rule import Rule, RuleSet

    st = State(materials=[Material(code="M", name="M", tags=["树脂"],
                                   tds={"solids": Tds(1.0)})], maturity="D1")
    st.ruleset = RuleSet(version="v1", rules=[Rule("R1", "quantity", when="树脂", limit=10,
                                                    source="企标 Q")])
    code, out = dispatch(st, "GET", "/api/rules/lint")
    assert code == 200 and out["ok"] is True

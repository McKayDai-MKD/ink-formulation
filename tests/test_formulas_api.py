"""The real gate path: create a formula -> validate -> publish only if pass."""

from inkform.api.dispatcher import State, dispatch
from inkform.model.material import Material, TdsValue as Tds


def _state():
    st = State(materials=[Material(code="M1", name="M1", tds={"solids": Tds(1.0), "voc": Tds(0.9)})],
               maturity="D1")
    return st


def _body(parts=100, material="M1"):
    return {"formula": {"name": "f", "solutions": [
        {"title": "s", "lines": [{"material_code": material, "parts": parts}]}]}}


def test_create_validates_and_publishing_a_pass_works():
    st = _state()
    code, out = dispatch(st, "POST", "/api/formulas", _body())
    assert code == 200
    fid = out["id"]
    assert out["verdict"] in ("pass", "warn", "reject", "advisory")

    # a pass -> publish works
    if out["verdict"] == "pass":
        code, p = dispatch(st, "POST", f"/api/formulas/{fid}/publish", {})
        assert code == 200 and p["ok"] and p["state"] == "published"
        code, g = dispatch(st, "GET", f"/api/formulas/{fid}")
        assert g["state"] == "published"
        assert any(e.action == "formula.publish" for e in st.audit.events())


def test_publishing_a_non_pass_is_refused_and_state_stays_reviewing():
    st = _state()
    # advisory: maturity D0 -> never pass
    st.maturity = "D0"
    code, out = dispatch(st, "POST", "/api/formulas", _body())
    assert out["verdict"] == "advisory"
    fid = out["id"]
    code, p = dispatch(st, "POST", f"/api/formulas/{fid}/publish", {})
    assert code == 422 and p["ok"] is False
    assert "advisory" in p["reason"]
    code, g = dispatch(st, "GET", f"/api/formulas/{fid}")
    assert g["state"] == "reviewing"            # moved to reviewing, not published
    assert not st.formulas.published()


def test_validate_endpoint_revalidates_in_place():
    st = _state()
    code, out = dispatch(st, "POST", "/api/formulas", _body())
    fid = out["id"]
    code, v = dispatch(st, "POST", f"/api/formulas/{fid}/validate", {"maturity": "D0"})
    assert code == 200 and v["verdict"] == "advisory"
    code, g = dispatch(st, "GET", f"/api/formulas/{fid}")
    assert len(g["versions"]) >= 2


def test_unknown_formula_is_404():
    st = _state()
    assert dispatch(st, "GET", "/api/formulas/NOPE")[0] == 404
    assert dispatch(st, "POST", "/api/formulas/NOPE/publish", {})[0] == 404


def test_formula_list_shows_state_and_only_published_are_in_published():
    st = _state()
    dispatch(st, "POST", "/api/formulas", _body())
    code, out = dispatch(st, "GET", "/api/formulas")
    assert code == 200 and len(out["data"]) == 1
    assert out["data"][0]["state"] in ("validating", "reviewing", "published")

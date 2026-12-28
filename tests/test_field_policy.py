"""E-04: field-level confidentiality per role (not just "price vs not")."""

from inkform.api.dispatcher import State, dispatch
from inkform.api.roles import FIELD_POLICY, redact_tds, visible_fields
from inkform.model.material import Material, TdsValue as Tds


def _st():
    return State(materials=[Material(code="M1", name="M1", tds={
        "solids": Tds(1.0), "density": Tds(1.1), "voc": Tds(0.5), "price": Tds(20.0),
        "source_page": Tds(1)}),], maturity="D1")


def test_viewer_sees_only_solids_and_price_is_hidden_marker():
    st = _st()
    st.role = "viewer"
    code, out = dispatch(st, "GET", "/api/materials")
    tds = out["data"][0]["tds"]
    assert tds["solids"]["value"] == 1.0
    assert "price" not in tds                      # legacy: price is stripped, not marked
    assert tds["density"] == {"hidden": True, "role": "viewer"}

    st.role = "owner"
    code, out = dispatch(st, "GET", "/api/materials")
    tds = out["data"][0]["tds"]
    assert tds["price"]["value"] == 20.0 and tds["density"]["value"] == 1.1


def test_reviewer_sees_more_than_submitter_and_submitter_more_than_viewer():
    v = visible_fields("viewer"); s = visible_fields("submitter"); r = visible_fields("reviewer")
    assert v < s < r
    assert visible_fields("owner") is None
    assert "price" not in v | s | r


def test_redact_tds_strips_price_and_marks_other_hidden():
    out = redact_tds({"solids": 1, "price": 20, "density": 1.1}, "viewer")
    assert out["solids"] == 1
    assert "price" not in out                      # stripped (legacy behaviour)
    assert out["density"]["hidden"] is True        # marked: exists but not allowed
    # owner gets the dict untouched
    assert redact_tds({"solids": 1, "price": 20}, "owner") == {"solids": 1, "price": 20}


def test_policy_is_exposed_by_api():
    st = _st()
    code, out = dispatch(st, "GET", "/api/roles/policy")
    assert code == 200 and out["policy"]["owner"] == "all"
    assert "solids" in out["policy"]["viewer"]


def test_validate_properties_follow_the_role_policy():
    st = _st()
    body = {"formula": {"name": "f", "solutions": [
        {"title": "s", "lines": [{"material_code": "M1", "parts": 100}]}]}}
    st.role = "viewer"
    code, out = dispatch(st, "POST", "/api/validate", body)
    props = out["properties"]
    assert props["solids_pct"] == 100.0
    assert props["cost_per_kg"] == {"hidden": True, "role": "viewer"}

    st.role = "owner"
    code, out2 = dispatch(st, "POST", "/api/validate", body)
    assert "cost_per_kg" in out2["properties"]

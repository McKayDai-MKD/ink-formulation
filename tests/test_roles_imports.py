"""Roles gate, imports REST, dictionary finding."""

from inkform.api.dispatcher import State, dispatch
from inkform.api.roles import PERMISSIONS, can
from inkform.model.material import Material, TdsValue as Tds
from inkform.engine.validate import validate
from inkform.model.dicts import default_dictionaries
from inkform.model.formula import Formula, FormulaLine, FormulaSolution


def _st():
    return State(materials=[Material(code="M1", name="M1", tags=["树脂"],
                                     tds={"solids": Tds(1.0)})], maturity="D1")


def test_only_reviewer_or_owner_approves():
    st = _st()
    code, out = dispatch(st, "POST", "/api/formulas", {"formula": {"name": "f", "solutions": [
        {"title": "s", "lines": [{"material_code": "M1", "parts": 100}]}]}})
    fid = out["id"]
    # 身份来自会话（session_role），请求体里的 role 不可信
    code, r = dispatch(st, "POST", "/api/formulas/approve", {"fid": fid, "who": "bob"},
                       session_role="submitter")
    assert code == 403
    code, r = dispatch(st, "POST", "/api/formulas/approve", {"fid": fid, "who": "bob",
                                                              "role": "submitter"})
    assert code == 401
    code, r = dispatch(st, "POST", "/api/formulas/approve", {"fid": fid, "who": "bob"},
                       session_role="reviewer")
    assert code == 200 and r["signatures"] == ["bob"]
    assert can("reviewer", "approve") and not can("viewer", "approve")


def test_imports_rest_stage_then_confirm_with_name():
    st = _st()
    code, out = dispatch(st, "POST", "/api/imports", {"datasheet": {
        "name": "新树脂", "code": "NEWR", "fields": {"solids": 0.5}, "source_doc": "x.pdf"}})
    assert code == 200 and out["decision"] == "new"
    code, bad = dispatch(st, "POST", "/api/imports/0/confirm", {})
    assert code == 400
    code, ok = dispatch(st, "POST", "/api/imports/0/confirm", {"who": "alice"})
    assert code == 200 and ok["code"] == "NEWR"
    assert any(m.code == "NEWR" for m in st.materials)
    code, lst = dispatch(st, "GET", "/api/imports")
    assert lst["data"][0]["confirmed_by"] == "alice"


def test_unknown_tag_is_a_warning_finding():
    mats = [Material(code="M1", name="M1", tags=["树脂", "奇怪标签"],
                     tds={"solids": Tds(1.0)})]
    f = Formula(solutions=[FormulaSolution("s", [FormulaLine("M1", 100)])])
    r = validate(f, mats, data_maturity="D1", dictionary=default_dictionaries()["tags"])
    assert r.verdict == "warn"
    assert any(x.rule_id.startswith("dict.tag:") for x in r.findings)

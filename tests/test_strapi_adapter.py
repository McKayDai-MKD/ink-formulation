"""Strapi -> inkform adapter: pure conversion logic (no network)."""

import json

from inkform.modules.strapi import StrapiClient, StrapiError


class _FakeStrapi:
    """Stand-in for the HTTP layer: returns canned content-API bodies."""

    def __init__(self, payloads):
        self.payloads = payloads

    def __call__(self, path, params=None, page_size=100):
        return self.payloads.get(path, [])


def _client(payloads):
    c = StrapiClient("http://example")
    c._get = _FakeStrapi(payloads)   # type: ignore[method-assign]
    return c


def test_materials_convert_from_strapi_rows():
    rows = [
        {"code": "XYL", "name": "二甲苯", "supplier": "", "category": "solvent",
         "tags": ["solvent"], "aliases": [], "tds": {"solids": 0.0, "density": 0.86},
         "lifecycle_status": "active"},
        {"code": "ACR60-BAC", "name": "树脂", "tds": {"solids": {"value": 0.6, "unit": "%",
                                                                 "source_page": "p2"}},
         "lifecycle_status": "retired"},
    ]
    mats = _client({"/api/materials": rows}).materials()
    assert [m.code for m in mats] == ["XYL", "ACR60-BAC"]
    assert mats[0].name == "二甲苯"
    assert mats[0].tds["density"].value == 0.86
    assert mats[1].tds["solids"].value == 0.6
    assert mats[1].status == "retired"


def test_ruleset_and_specs_convert():
    rules = [{"rule_id": "R1", "kind": "quantity", "when": "树脂", "limit": 40,
              "severity": "warning", "source": "企标 Q/1"}]
    specs = [{"metric": "voc_pct", "max": 75, "unit": "%",
              "scope_print_type": "凹印油墨", "scope_substrate": "非吸收性",
              "source": "GB 38507-2020 表1"}]
    c = _client({"/api/rules": rules, "/api/specs": specs})
    rs = c.ruleset()
    assert rs.rules[0].rule_id == "R1" and rs.rules[0].limit == 40
    sp = c.specs()[0]
    assert sp.metric == "voc_pct" and sp.max == 75


def test_state_is_ready_for_validation():
    rows = [{"code": "M", "name": "M", "tds": {"solids": 1.0, "density": 1.0, "voc": 0.5}}]
    st = _client({"/api/materials": rows}).state()
    from inkform.engine.validate import validate
    from inkform.model.formula import Formula, FormulaLine, FormulaSolution

    r = validate(Formula(solutions=[FormulaSolution("s", [FormulaLine("M", 100)])]),
                 st.materials, data_maturity="D1")
    assert r.coverage_pct == 100.0


def test_missing_base_url_refuses_loudly():
    try:
        StrapiClient("")
        raise AssertionError("should refuse")
    except StrapiError as e:
        assert "base url" in str(e)


def test_bad_rule_kind_raises_strapi_error():
    c = _client({"/api/rules": [{"rule_id": "R9", "kind": "nonsense"}]})
    try:
        c.ruleset()
        raise AssertionError("should raise")
    except StrapiError as e:
        assert "bad rule" in str(e)

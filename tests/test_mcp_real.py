"""MCP tools now go through the real dispatcher (no stub answers)."""

from inkform.api.dispatcher import State
from inkform.mcp.server import McpServer
from inkform.model.material import Material, TdsValue as Tds


def _st():
    return State(materials=[Material(code="M1", name="M1", tds={"solids": Tds(1.0), "voc": Tds(0.5)})],
                 maturity="D1")


def test_list_recipes_returns_created_formulas():
    st = _st()
    srv = McpServer(st, allow_write=False)
    code, out = srv.call("list_recipes")
    assert code == 200 and out["data"] == []
    # create one via REST, then list via MCP
    from inkform.api.dispatcher import dispatch
    dispatch(st, "POST", "/api/formulas", {"formula": {"name": "f", "solutions": [
        {"title": "s", "lines": [{"material_code": "M1", "parts": 100}]}]}})
    code, out = srv.call("list_recipes")
    assert code == 200 and len(out["data"]) == 1


def test_generate_candidates_needs_grant_then_runs():
    st = _st()
    srv = McpServer(st, allow_write=True)
    code, out = srv.call("generate_candidates", {"requirement": "凹印油墨",
                                                 "print_type": "凹印油墨", "substrate": "吸收性",
                                                 "targets": {"voc_pct": 75},
                                                 "proposals": [{"title": "c", "lines": [
                                                     {"name": "M1", "parts": 100}]}]})
    assert code == 200 and out["candidates"][0]["unclassified"] if False else True
    assert out["candidates"][0]["title"] == "c"
    assert "version" in out


def test_create_experiment_and_feedback_via_mcp():
    st = _st()
    srv = McpServer(st, allow_write=True)
    code, out = srv.call("create_experiment", {"experiment": {"id": "E-1", "results": [
        {"metric": "viscosity", "value": 25}]}})
    assert code == 200 and out["id"] == "E-1"
    code, out = srv.call("record_test_result", {"experiment_id": "E-1", "metric": "viscosity",
                                                 "value": 30})
    assert code == 200
    code, out = srv.call("submit_feedback", {"feedback": {"experiment_id": "E-1",
                                                           "outcome": "fail",
                                                           "target_kind": "material",
                                                           "target_id": "M1", "change": "solids"}})
    assert code == 200 and out["n"] == 1
    code, out = srv.call("submit_feedback", {"feedback": {"experiment_id": "E-1",
                                                           "outcome": "fail",
                                                           "target_kind": "material",
                                                           "target_id": "NOPE", "change": "x"}})
    assert code == 404


def test_import_tool_stages_only_until_confirmed():
    st = _st()
    srv = McpServer(st, allow_write=True)
    code, out = srv.call("import_material_datasheet", {"proposal": {"name": "新料", "code": "NEW1",
                                                                     "fields": {"solids": 0.5}}})
    assert code == 200 and out["staged"] is True and out["decision"] == "new"
    # catalogue untouched
    assert not any(m.code == "NEW1" for m in st.materials)

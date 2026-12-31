"""C-03 run log + A-01 material version history."""

from inkform.api.dispatcher import State, dispatch
from inkform.model.importing import ImportProposal, decide, confirm
from inkform.model.material import Material, TdsValue as Tds


def _st():
    return State(materials=[Material(code="M1", name="M1", tds={"solids": Tds(0.5)})], maturity="D1")


def test_validate_records_a_run_with_hash_and_engine_version():
    st = _st()
    code, v = dispatch(st, "POST", "/api/validate", {"formula": {"name": "r1", "solutions": [
        {"title": "s", "lines": [{"material_code": "M1", "parts": 100}]}]}, "who": "alice"})
    assert code == 200
    code, runs = dispatch(st, "GET", "/api/runs")
    assert code == 200 and len(runs["data"]) == 1
    r = runs["data"][0]
    assert r["who"] == "alice" and r["name"] == "r1" and r["verdict"] == v["verdict"]
    assert len(r["input_hash"]) > 8 and r["engine_version"]
    code, last = dispatch(st, "GET", "/api/runs/last")
    assert last["data"]["name"] == "r1"


def test_run_log_is_bounded():
    st = _st()
    for i in range(210):
        dispatch(st, "POST", "/api/validate", {"formula": {"name": f"r{i}", "solutions": [
            {"title": "s", "lines": [{"material_code": "M1", "parts": 100}]}]}})
    code, runs = dispatch(st, "GET", "/api/runs")
    assert len(runs["data"]) == 200 and runs["data"][-1]["name"] == "r209"


def test_confirm_update_appends_material_history_with_who():
    cat = [Material(code="M1", name="M1", tds={"solids": Tds(0.5)})]
    prop = ImportProposal("M1", fields={"solids": 0.9}, source_doc="tds-v2.pdf", supplier="厂A")
    s = decide(prop, cat)
    assert s.decision == "conflict"
    m = confirm(s, who="bob", catalog=cat)
    assert m.tds["solids"].value == 0.9 and m.tds["solids"].audited_by == "bob"
    # 版本 bump 也会追加一条 kind="tds_version"（field="*"）；字段改动找 solids 那条
    fields = [h for h in m.history if h.get("field") == "solids"]
    assert fields, f"没找到 solids 字段改动: {m.history}"
    assert fields[-1]["from"] == 0.5 and fields[-1]["to"] == 0.9
    assert fields[-1]["by"] == "bob" and fields[-1]["source"] == "tds-v2.pdf"
    assert m.history[-1].get("kind") == "tds_version" and m.tds_version != ""

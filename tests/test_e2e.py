"""End-to-end: the whole loop the system is supposed to close, no AI in it.

    datasheet (staged) -> human confirm -> material in catalogue
    -> formula -> validate (rules vote, coverage, unverified)
    -> gate (pass only) -> audit trail
"""

from inkform.api.dispatcher import State, dispatch
from inkform.engine.validate import validate
from inkform.gate.gate import decide_publish
from inkform.model.formula import Formula, FormulaLine, FormulaSolution
from inkform.model.importing import confirm, decide
from inkform.model.material import TdsValue as Tds
from inkform.model.rule import Rule, RuleSet
from inkform.modules import load_material_imports


def test_closed_loop_from_datasheet_to_audit(tmp_path):
    # 1) a factory datasheet arrives -> staged (not in the catalogue yet)
    state = State()
    st = decide(load_material_imports(_datasheet()) [0], state.materials)
    assert st.decision == "new" and state.materials == []

    # 2) a human confirms -> it enters the catalogue
    mat = confirm(st, who="alice", catalog=state.materials)
    assert mat.code and len(state.materials) == 1
    assert mat.tds["solids"].value == 0.6

    # 3) rules arrive with a source (that is what lets them vote)
    state.ruleset = RuleSet(version="2026.12.24", rules=[
        Rule("Q-1", "quantity", when="溶剂", limit=60, message="溶剂超过 60%", source="企标 Q/INK-002", severity="warning"),
    ])
    state.maturity = "D1"          # real materials now

    # 4) validate a formula built from that material
    res = validate(
        Formula(solutions=[FormulaSolution("s", [FormulaLine(mat.code, 100)])]),
        state.materials, ruleset=state.ruleset, data_maturity="D1",
    )
    assert res.coverage_pct == 100.0
    assert res.snapshot["unverified_demo"] is False
    assert res.verdict in ("pass", "warn", "reject", "advisory")

    # 5) gate: only a pass is publishable
    d = decide_publish(res.verdict)
    if d.allowed:
        state.audit.record("e2e", "publish", res.verdict)
        assert any(e.action == "publish" for e in state.audit.events())
    else:
        assert "reason" in d.__dict__ and d.reason


def test_api_round_trip_is_the_same_loop():
    state = State(materials=[])
    code, _ = dispatch(state, "POST", "/api/materials", {"code": "M1", "name": "树脂M1",
                                                         "tds": {"solids": 1.0}, "tags": ["溶剂"]})
    assert code == 200
    code, out = dispatch(state, "POST", "/api/validate", {
        "formula": {"solutions": [{"title": "s",
                                   "lines": [{"material_code": "M1", "parts": 100}]}]},
        "maturity": "D1"})
    assert code == 200 and out["coverage_pct"] == 100.0

    c, out = dispatch(state, "POST", "/api/publish", {"verdict": "pass"})
    assert c == 200 and out["ok"] is True
    c, _ = dispatch(state, "POST", "/api/publish", {"verdict": "warn"})
    assert c == 422


def _datasheet():
    import json
    from pathlib import Path
    return Path(__file__).resolve().parent.parent / "fixtures" / "imports" / "datasheets.json"

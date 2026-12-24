"""In-memory formula store with the gate attached (the REAL path, not the test one).

A formula record carries:
  id, name, state (from the state machine), verdict, validation (last result),
  versions[] — so "the history" is what the gate lets in.

Publishing goes through `gate.decide_publish` (only a `pass` is publishable),
moves the state along the state machine, and records an audit event. There is
no other way to reach `published`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from inkform.api.dispatcher import State
from inkform.engine.validate import validate
from inkform.gate.gate import AuditLog, decide_publish, transition
from inkform.model.formula import Formula, FormulaLine, FormulaSolution


@dataclass
class FormulaRecord:
    id: str
    name: str
    state: str = "draft"
    verdict: str = ""
    validation: dict = field(default_factory=dict)
    versions: list = field(default_factory=list)


@dataclass
class FormulaStore:
    records: dict = field(default_factory=dict)   # id -> FormulaRecord
    _seq: int = 0

    def next_id(self) -> str:
        self._seq += 1
        return f"F-{self._seq:04d}"

    def get(self, fid: str) -> FormulaRecord | None:
        return self.records.get(fid)

    def list(self) -> list[FormulaRecord]:
        return list(self.records.values())

    def published(self) -> list[FormulaRecord]:
        return [r for r in self.records.values() if r.state == "published"]


def _formula_from_body(body: dict) -> Formula:
    fdata = body.get("formula") or body
    sols = fdata.get("solutions") or []
    return Formula(
        name=fdata.get("name", ""),
        solutions=[
            FormulaSolution(
                title=s.get("title", ""),
                lines=[FormulaLine(material_code=l["material_code"], parts=l["parts"])
                       for l in s.get("lines", [])],
            )
            for s in sols
        ],
    )


def create_formula(state: State, store: FormulaStore, body: dict, *, who: str = "api") -> FormulaRecord:
    """Validate + store a new formula. The verdict is computed here, not taken from the body."""
    formula = _formula_from_body(body)
    res = validate(
        formula,
        state.materials,
        ruleset=state.ruleset,
        specs=body.get("specs"),
        print_type=body.get("print_type", ""),
        substrate=body.get("substrate", ""),
        data_maturity=body.get("maturity", state.maturity),
        coverage_threshold=body.get("coverage_threshold", 60.0),
    )
    rec = FormulaRecord(
        id=store.next_id(),
        name=formula.name,
        state="validating",
        verdict=res.verdict,
        validation={
            "verdict": res.verdict,
            "coverage_pct": res.coverage_pct,
            "unverified": res.unverified,
            "findings": [f.__dict__ for f in res.findings],
            "snapshot": res.snapshot,
            "properties": res.properties,
        },
        versions=[{"n": 1, "verdict": res.verdict}],
    )
    store.records[rec.id] = rec
    state.audit.record(who, "formula.create", f"{rec.id} verdict={res.verdict}")
    return rec


def validate_formula(state: State, store: FormulaStore, body: dict, *, who: str = "api",
                     fid: str = "") -> tuple[int, dict]:
    """Validate a formula; if `fid` is given, re-validate that record in place."""
    formula = _formula_from_body(body)
    res = validate(
        formula,
        state.materials,
        ruleset=state.ruleset,
        specs=body.get("specs"),
        print_type=body.get("print_type", ""),
        substrate=body.get("substrate", ""),
        data_maturity=body.get("maturity", state.maturity),
        coverage_threshold=body.get("coverage_threshold", 60.0),
    )
    out = {
        "verdict": res.verdict,
        "coverage_pct": res.coverage_pct,
        "unverified": res.unverified,
        "findings": [f.__dict__ for f in res.findings],
        "snapshot": res.snapshot,
        "properties": res.properties,
    }
    if fid:
        rec = store.get(fid)
        if rec is None:
            return 404, {"error": "formula not found", "id": fid}
        rec.verdict = res.verdict
        rec.validation = out
        rec.versions.append({"n": len(rec.versions) + 1, "verdict": res.verdict})
        state.audit.record(who, "formula.validate", f"{fid} verdict={res.verdict}")
    return 200, out


def publish_formula(state: State, store: FormulaStore, fid: str, *, who: str = "api") -> tuple[int, dict]:
    """The gate: only a `pass` moves a formula to `published`."""
    rec = store.get(fid)
    if rec is None:
        return 404, {"error": "formula not found", "id": fid}
    if rec.state == "published":
        return 200, {"ok": True, "id": fid, "state": "published"}

    if rec.state in ("draft",):
        # a draft goes through the chain; we jump it to reviewing only via transition
        try:
            rec.state = transition(rec.state, "designing", who=who, log=state.audit)
            rec.state = transition(rec.state, "validating", who=who, log=state.audit)
            rec.state = transition(rec.state, "reviewing", who=who, log=state.audit)
        except ValueError as e:
            return 409, {"ok": False, "reason": str(e)}
    elif rec.state == "validating":
        try:
            rec.state = transition(rec.state, "reviewing", who=who, log=state.audit)
        except ValueError as e:
            return 409, {"ok": False, "reason": str(e)}

    d = decide_publish(rec.verdict)
    if not d.allowed:
        state.audit.record(who, "formula.publish-refused", f"{fid}: {d.reason}")
        return 422, {"ok": False, "id": fid, "verdict": rec.verdict, "reason": d.reason}
    rec.state = transition(rec.state, "published", who=who, log=state.audit)
    state.audit.record(who, "formula.publish", fid)
    return 200, {"ok": True, "id": fid, "state": rec.state, "verdict": rec.verdict}

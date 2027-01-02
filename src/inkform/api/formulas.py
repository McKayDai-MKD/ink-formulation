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
from inkform.engine.blockers import checklist as make_checklist
from inkform.engine.validate import validate
from inkform.gate.gate import AuditLog, decide_publish, transition
from inkform.model.bom import Bom, bom_from_solution, diff as bom_diff
from inkform.model.formula import Formula, FormulaLine, FormulaSolution


@dataclass
class FormulaRecord:
    id: str
    name: str
    state: str = "draft"
    verdict: str = ""
    validation: dict = field(default_factory=dict)
    versions: list = field(default_factory=list)
    formula: dict = field(default_factory=dict)      # the last submitted body
    bom: dict = field(default_factory=dict)          # optional BOM (B-04)
    signatures: list[str] = field(default_factory=list)
    history: list = field(default_factory=list)      # [(n, body, verdict)] for version diff
    parent: str = ""                                 # P2: revise/rollback 的新记录指回原记录
    rev: int = 0                                     # E9: 乐观锁版本号（每次写操作 +1）
    unknown_materials: dict = field(default_factory=dict)   # §#3：建配方时就提示未知料号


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
                lines=[FormulaLine(
                    material_code=l["material_code"], parts=l["parts"],
                    stage=l.get("stage", ""),
                    range_min=l.get("range_min"), range_max=l.get("range_max"),
                ) for l in s.get("lines", [])],
            )
            for s in sols
        ],
    )


def _bom_from_body(body: dict, formula: Formula) -> Bom | None:
    raw = body.get("bom")
    if raw:
        from inkform.model.bom import BomLine

        return Bom(product=raw.get("product", formula.name),
                   version=str(raw.get("version", "1")),
                   lines=[BomLine(material_code=l["material_code"],
                                  qty_per_unit=l.get("qty_per_unit", 0.0),
                                  unit=l.get("unit", "kg")) for l in raw.get("lines", [])])
    return None


def _validate_body(state: State, body: dict):
    formula = _formula_from_body(body)
    coll = getattr(state, "corrections", None)
    res = validate(
        formula,
        state.materials,
        ruleset=state.ruleset,
        specs=body.get("specs") if body.get("specs") is not None else state.specs,
        print_type=body.get("print_type", ""),
        substrate=body.get("substrate", ""),
        data_maturity=body.get("maturity", state.maturity),
        coverage_threshold=body.get("coverage_threshold", 60.0),
        corrections=coll,
        dictionary=(getattr(state, "vocab", None) or {}).get("tags") if getattr(state, "dicts", None) else None,
    )
    return formula, res


def _result_dict(res) -> dict:
    return {
        "verdict": res.verdict,
        "coverage_pct": res.coverage_pct,
        "unverified": res.unverified,
        "findings": [f.__dict__ for f in res.findings],
        "snapshot": res.snapshot,
        "properties": res.properties,
    }


def blocking_items(state: State, rec: FormulaRecord, body: dict | None = None) -> list[dict]:
    """E-02: what still blocks publishing this record."""
    body = body or rec.formula or {}
    formula = _formula_from_body(body)
    val = rec.validation or {}
    from inkform.model.rule import Finding, ValidationResult

    vr = ValidationResult(
        verdict=val.get("verdict", rec.verdict),
        coverage_pct=val.get("coverage_pct", 0.0),
        unverified=val.get("unverified", []),
        findings=[Finding(**f) for f in val.get("findings", [])],
        snapshot=val.get("snapshot", {}),
    )
    bom = _bom_from_body(body, formula)
    if bom is None and rec.bom:
        # rec.bom is a dict of plain dicts (as returned by /bom) — rebuild objects
        from inkform.model.bom import BomLine
        bom = Bom(product=rec.bom.get("product", ""),
                  version=str(rec.bom.get("version", "1")),
                  lines=[BomLine(**l) if isinstance(l, dict) else l
                         for l in rec.bom.get("lines", [])])
    has_bom = bom is not None
    diff = []
    if bom is not None and formula.solutions:
        diff = bom_diff(formula.solutions[0], bom)
    items = make_checklist(
        val.get("verdict", rec.verdict), vr,
        coverage_threshold=body.get("coverage_threshold", 60.0),
        has_bom=has_bom, bom_diff=diff,
        signatures=rec.signatures,
        require_signature=bool(body.get("require_signature", False)),
    )
    return [{"code": i.code, "message": i.message, "fix": i.fix} for i in items]


def build_unknown_materials(state: State, body: dict) -> dict:
    """建配方前先看料号在不在库：返回 {输入值: 建议code}（找不到就 {输入值: ""}）。

    §#3 整改：用错料号不提示、要等 blockers 才 0% coverage —— 这里改成建的时候
    ���抛出「未知料号提示」，但不阻断（软警告）。
    """
    codes = {m.code for m in state.materials}
    alias = {}
    for m in state.materials:
        for a in (getattr(m, "aliases", None) or []):
            alias[a] = m.code
    unknown: dict = {}
    for sol in ((body or {}).get("formula") or {}).get("solutions", []) or []:
        for l in sol.get("lines", []) or []:
            c = l.get("material_code", "")
            if c and c not in codes:
                unknown[c] = alias.get(c, "")
    return unknown


def create_formula(state: State, store: FormulaStore, body: dict, *, who: str = "api") -> FormulaRecord:
    """Validate + store a new formula. The verdict is computed here, not taken from the body."""
    formula, res = _validate_body(state, body)
    rec = FormulaRecord(
        id=store.next_id(),
        name=formula.name,
        state="validating",
        verdict=res.verdict,
        validation=_result_dict(res),
        versions=[{"n": 1, "verdict": res.verdict}],
        formula=body,
        history=[(1, body, res.verdict)],
    )
    rec.unknown_materials = build_unknown_materials(state, body)
    store.records[rec.id] = rec
    state.audit.record(who, "formula.create", f"{rec.id} verdict={res.verdict}")
    return rec


def validate_formula(state: State, store: FormulaStore, body: dict, *, who: str = "api",
                     fid: str = "") -> tuple[int, dict]:
    """Validate a formula; if `fid` is given, re-validate that record in place."""
    formula, res = _validate_body(state, body)
    out = _result_dict(res)
    if fid:
        rec = store.get(fid)
        if rec is None:
            return 404, {"error": "formula not found", "id": fid}
        rec.verdict = res.verdict
        rec.validation = out
        rec.formula = body
        rec.rev = int(getattr(rec, "rev", 0) or 0) + 1
        rec.versions.append({"n": len(rec.versions) + 1, "verdict": res.verdict})
        rec.history.append((len(rec.versions), body, res.verdict))
        state.audit.record(who, "formula.validate", f"{fid} verdict={res.verdict}")
    return 200, out


def compare_versions(store: FormulaStore, fid: str) -> tuple[int, dict]:
    """B-02: line-level diff between two consecutive versions of a formula."""
    rec = store.get(fid)
    if rec is None:
        return 404, {"error": "formula not found", "id": fid}
    hist = rec.history if hasattr(rec, "history") else []
    if len(hist) < 2:
        # B-02: still hand back the full version list so the UI can show
        # "1 个版本" instead of an empty screen
        return 200, {"id": fid, "versions": list(rec.versions or []),
                     "note": "less than two versions", "diff": []}
    a, b = hist[-2][1], hist[-1][1]
    fa, fb = _formula_from_body(a), _formula_from_body(b)
    la = {l.material_code: l.parts for l in fa.solutions[0].lines} if fa.solutions else {}
    lb = {l.material_code: l.parts for l in fb.solutions[0].lines} if fb.solutions else {}
    out = []
    for code in sorted(set(la) | set(lb)):
        x, y = la.get(code), lb.get(code)
        if x is None:
            out.append({"code": code, "change": "added", "from": None, "to": y})
        elif y is None:
            out.append({"code": code, "change": "removed", "from": x, "to": None})
        elif abs(x - y) > 1e-9:
            out.append({"code": code, "change": "changed", "from": x, "to": y})
    return 200, {"id": fid, "versions": list(rec.versions or []),
                 "from_version": len(hist) - 1, "to_version": len(hist),
                 "diff": out, "verdict_from": hist[-2][2], "verdict_to": hist[-1][2]}


def sign_formula(state: State, store: FormulaStore, fid: str, *, who: str = "") -> tuple[int, dict]:
    """Add a human signature (E-02/E-04: review needs a named approver)."""
    if not who:
        return 400, {"ok": False, "reason": "signature needs a name"}
    rec = store.get(fid)
    if rec is None:
        return 404, {"error": "formula not found", "id": fid}
    if who not in rec.signatures:
        rec.signatures.append(who)
    state.audit.record(who, "formula.sign", fid)
    return 200, {"ok": True, "id": fid, "signatures": list(rec.signatures)}


def publish_formula(state: State, store: FormulaStore, fid: str, *, who: str = "api") -> tuple[int, dict]:
    """The gate: only a `pass` moves a formula to `published`."""
    profile = getattr(state, "profile", None)
    if profile is not None and not profile.can_publish_directly:
        state.audit.record(who, "formula.publish-refused", f"{fid}: profile {profile.governance} cannot publish")
        return 403, {"ok": False, "id": fid, "reason": f"profile {profile.data_maturity}/{profile.governance} "
                                                      "says nothing may be published"}
    rec = store.get(fid)
    if rec is None:
        return 404, {"error": "formula not found", "id": fid}
    if rec.state == "published":
        return 200, {"ok": True, "id": fid, "state": "published"}

    if rec.state in ("draft",):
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
    if rec.verdict == "warn" and rec.signatures and getattr(state, "profile", None) is not None:
        # a reviewed warn: a named human signed it -> allowed through
        d = type(d)(True, f"warn approved by {', '.join(rec.signatures)}", "published")
    if not d.allowed:
        state.audit.record(who, "formula.publish-refused", f"{fid}: {d.reason}")
        return 422, {"ok": False, "id": fid, "verdict": rec.verdict, "reason": d.reason,
                     "blockers": blocking_items(state, rec)}
    rec.state = transition(rec.state, "published", who=who, log=state.audit)
    state.audit.record(who, "formula.publish", fid)
    return 200, {"ok": True, "id": fid, "state": rec.state, "verdict": rec.verdict}


# --- D-05 求解器入口：VOC 达标（reduce_solvent 接到 API）----------------------
def reduce_solvent_for_formula(state: State, store: FormulaStore, fid: str,
                               target_voc_g_per_l: float) -> tuple[int, dict]:
    """D-05: how much free solvent must be removed to hit a VOC target (g/L).

    Thin wrapper around engine.compute.reduce_solvent — the engine does the
    maths, this only resolves the stored formula and reports its answer.
    A target below the resin's own-solvent floor comes back as
    removed_fraction=None + floor_g_per_l (honest "not reachable").
    """
    from inkform.engine.compute import reduce_solvent

    rec = store.get(fid)
    if rec is None:
        return 404, {"error": "formula not found", "id": fid}
    formula = _formula_from_body(rec.formula if isinstance(rec.formula, dict) else {})
    by_code = {m.code: m for m in state.materials}
    try:
        out = reduce_solvent(formula, by_code, float(target_voc_g_per_l))
    except (TypeError, ValueError):
        return 400, {"error": "target_voc_g_per_l must be a number"}
    return 200, {"id": fid, "target_voc_g_per_l": float(target_voc_g_per_l), **out}

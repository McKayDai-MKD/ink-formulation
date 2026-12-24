"""Dependency-free REST dispatcher (H-01/H-02).

The dispatcher takes a small in-memory state + a request tuple and returns
(status, body). It is what `mcp` or an HTTP server wraps; tests call it
directly.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from inkform.engine.validate import validate as run_validate
from inkform.gate.gate import AuditLog, decide_publish
from inkform.model.formula import Formula, FormulaLine, FormulaSolution
from inkform.model.material import Material, TdsValue
from inkform.model.rule import Rule, RuleSet


@dataclass
class State:
    materials: list[Material] = field(default_factory=list)
    ruleset: RuleSet = field(default_factory=RuleSet)
    audit: AuditLog = field(default_factory=AuditLog)
    maturity: str = "D0"
    specs: list = field(default_factory=list)          # sourced Spec objects (GB 38507 …)
    _formulas: object = None                           # FormulaStore, set lazily

    @property
    def formulas(self):
        if self._formulas is None:
            from inkform.api.formulas import FormulaStore
            self._formulas = FormulaStore()
        return self._formulas


def _mat_json(m: Material) -> dict:
    return {
        "code": m.code, "name": m.name, "supplier": m.supplier,
        "tags": list(m.tags), "aliases": list(m.aliases),
        "status": m.status,
        "tds": {k: {"value": v.value, "unit": v.unit, "source_page": v.source_page}
                for k, v in m.tds.items()},
        "tds_version": m.tds_version,
    }


def _rule_json(r: Rule) -> dict:
    return {"rule_id": r.rule_id, "kind": r.kind, "when": r.when, "then": r.then,
            "message": r.message, "source": r.source, "version": r.version,
            "severity": r.severity, "limit": r.limit}


def _rule_from_json(d: dict) -> Rule:
    return Rule(rule_id=d["rule_id"], kind=d["kind"], when=d.get("when", ""),
                then=d.get("then", ""), message=d.get("message", ""),
                source=d.get("source", ""), version=d.get("version", ""),
                severity=d.get("severity", "warning"), limit=d.get("limit"))


def _mat_from_json(d: dict) -> Material:
    tds = {k: TdsValue(v.get("value") if isinstance(v, dict) else v)
           for k, v in (d.get("tds") or {}).items()}
    return Material(code=d["code"], name=d.get("name", d["code"]),
                    supplier=d.get("supplier", ""), tags=d.get("tags", []),
                    aliases=d.get("aliases", []), tds=tds)


def dispatch(state: State, method: str, path: str, body: dict | None = None):
    """Route one request. Returns (status_code, payload)."""
    method = (method or "GET").upper()
    body = body or {}

    if method == "GET" and path == "/api/materials":
        return 200, {"data": [_mat_json(m) for m in state.materials]}

    if method == "GET" and path.startswith("/api/materials/"):
        code = path.split("/api/materials/", 1)[1].strip("/")
        m = next((x for x in state.materials if x.code == code), None)
        if m is None:
            return 404, {"error": "material not found", "code": code}
        return 200, {"data": _mat_json(m)}

    if method == "GET" and path == "/api/rules":
        return 200, {"data": [_rule_json(r) for r in state.ruleset.rules],
                     "version": state.ruleset.version}

    if method == "GET" and path == "/api/ruleset/version":
        return 200, {"version": state.ruleset.version}

    if method == "GET" and path == "/api/audit":
        return 200, {"data": [e.__dict__ for e in state.audit.events()]}

    # --- formulas: the gate lives on THIS path ----------------------------
    if method == "POST" and path == "/api/formulas":
        from inkform.api.formulas import create_formula
        rec = create_formula(state, state.formulas, body, who=str(body.get("who", "api")))
        return 200, {"id": rec.id, "state": rec.state, "verdict": rec.verdict,
                     "validation": rec.validation}

    if method == "GET" and path == "/api/formulas":
        return 200, {"data": [{"id": r.id, "name": r.name, "state": r.state,
                               "verdict": r.verdict} for r in state.formulas.list()]}

    if method == "GET" and path.startswith("/api/formulas/"):
        fid = path.split("/api/formulas/", 1)[1].strip("/")
        rec = state.formulas.get(fid)
        if rec is None:
            return 404, {"error": "formula not found", "id": fid}
        return 200, {"id": rec.id, "name": rec.name, "state": rec.state,
                     "verdict": rec.verdict, "validation": rec.validation,
                     "versions": rec.versions}

    if method == "POST" and path.startswith("/api/formulas/") and path.endswith("/publish"):
        from inkform.api.formulas import publish_formula
        fid = path.split("/api/formulas/", 1)[1].rsplit("/publish", 1)[0].strip("/")
        return publish_formula(state, state.formulas, fid, who=str(body.get("who", "api")))

    if method == "POST" and path.startswith("/api/formulas/") and path.endswith("/validate"):
        from inkform.api.formulas import validate_formula
        fid = path.split("/api/formulas/", 1)[1].rsplit("/validate", 1)[0].strip("/")
        return validate_formula(state, state.formulas, body, who=str(body.get("who", "api")), fid=fid)

    if method == "POST" and path == "/api/validate":
        fdata = body.get("formula") or {}
        sols = fdata.get("solutions") or []
        formula = Formula(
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
        res = run_validate(
            formula, state.materials,
            ruleset=state.ruleset,
            data_maturity=body.get("maturity", state.maturity),
            coverage_threshold=body.get("coverage_threshold", 60.0),
        )
        return 200, {
            "verdict": res.verdict,
            "coverage_pct": res.coverage_pct,
            "unverified": res.unverified,
            "findings": [f.__dict__ for f in res.findings],
            "snapshot": res.snapshot,
            "properties": res.properties,
        }

    if method == "POST" and path == "/api/publish":
        d = decide_publish(str(body.get("verdict", "")))
        if not d.allowed:
            state.audit.record("api", "publish-refused", d.reason)
            return 422, {"ok": False, "reason": d.reason}
        state.audit.record("api", "publish", "pass")
        return 200, {"ok": True, "state": d.state}

    if method == "POST" and path == "/api/rules":
        # replace the ruleset (a new version)
        rules = [_rule_from_json(r) for r in body.get("rules", [])]
        state.ruleset = RuleSet(version=str(body.get("version", "")), rules=rules)
        state.audit.record("api", "ruleset", state.ruleset.version)
        return 200, {"ok": True, "version": state.ruleset.version, "count": len(rules)}

    if method == "POST" and path == "/api/materials":
        m = _mat_from_json(body)
        state.materials.append(m)
        state.audit.record("api", "material", m.code)
        return 200, {"ok": True, "code": m.code}

    return 404, {"error": "not found", "path": path}

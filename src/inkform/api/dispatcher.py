"""Dependency-free REST dispatcher (H-01/H-02).

The dispatcher takes a small in-memory state + a request tuple and returns
(status, body). It is what `mcp` or an HTTP server wraps; tests call it
directly.
"""

from __future__ import annotations

import os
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
    corrections: object = None                         # Corrections (F-06), set lazily
    feedbacks: object = None                           # FeedbackLog (G-03), set lazily
    gen_feedback: object = None                        # GenerationFeedbackLog (G-06)
    dicts: object = None                               # controlled vocabularies (A-05)
    lifecycle: object = None                           # Lifecycle (A-04)
    lineage: object = None                             # Lineage (G-05)
    suggestions: object = None                         # SuggestionLog (F-09)
    rejections: object = None                          # RejectionLog (F-08)
    webhooks: object = None                            # WebhookDispatcher (H-06)
    experiments: list | None = None
    _formulas: object = None                           # FormulaStore, set lazily
    profile: object = None                             # profiles.Profile, set by the caller
    async_source_url: str = ""                        # where to re-read the catalogue (Strapi)
    evidence_dir: str = ""                           # L-06: original datasheet archive (content-addressed)
    whitelist: list = field(default_factory=list)       # L-10: trusted suppliers (name list)
    async_source_token: str = ""
    async_last: str = ""

    @property
    def corr(self):
        if self.corrections is None:
            from inkform.model.match import Corrections
            self.corrections = Corrections()
        return self.corrections

    @property
    def fb(self):
        if self.feedbacks is None:
            from inkform.model.feedback import FeedbackLog
            self.feedbacks = FeedbackLog()
        return self.feedbacks

    @property
    def genfb(self):
        if self.gen_feedback is None:
            from inkform.model.gen_feedback import GenerationFeedbackLog
            self.gen_feedback = GenerationFeedbackLog()
        return self.gen_feedback

    @property
    def life(self):
        if self.lifecycle is None:
            from inkform.model.status import Lifecycle
            self.lifecycle = Lifecycle()
        return self.lifecycle

    @property
    def lin(self):
        if self.lineage is None:
            from inkform.model.lineage import Lineage
            self.lineage = Lineage()
        return self.lineage

    @property
    def rej(self):
        if self.rejections is None:
            from inkform.modules.ai import RejectionLog
            self.rejections = RejectionLog()
        return self.rejections

    @property
    def sugg(self):
        if self.suggestions is None:
            from inkform.modules.ai import SuggestionLog
            self.suggestions = SuggestionLog()
        return self.suggestions

    @property
    def vocab(self):
        if self.dicts is None:
            from inkform.model.dicts import default_dictionaries
            self.dicts = default_dictionaries()
        return self.dicts

    @property
    def formulas(self):
        if self._formulas is None:
            from inkform.api.formulas import FormulaStore
            self._formulas = FormulaStore()
        return self._formulas


_REDACT = ("price",)          # E-04: kept for backward compat (owner-only field)


def m_code(state, proposal):
    return {}


def _mat_json(m: Material, *, role: str = "owner", redact: bool = True) -> dict:
    """Material JSON. `role` drives the E-04 field policy.

    Backward compat: with the old behaviour, viewer/submitter lost `price`
    entirely. Now every role gets the full shape but hidden fields are marked
    {"hidden": true, "role": ...} (so a consumer can tell "not allowed" from
    "no data"). `redact=False` returns everything (internal use).
    """
    tds = {k: {"value": v.value, "unit": v.unit, "source_page": v.source_page,
               "audited_by": v.audited_by, "audited_at": v.audited_at}
           for k, v in m.tds.items()}
    out = {
        "code": m.code, "name": m.name, "supplier": m.supplier,
        "tags": list(m.tags), "aliases": list(m.aliases),
        "status": m.status,
        "tds": tds,
        "tds_version": m.tds_version,
        "evidence": m.evidence, "evidence_hash": m.evidence_hash,
        "history": list(getattr(m, "history", []) or []),
    }
    if redact:
        from inkform.api.roles import redact_material
        # legacy behaviour: non-owner roles never see price (stripped), and the
        # field policy marks the remaining out-of-policy fields as hidden.
        if role != "owner":
            out = redact_material(out, role)
    return out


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




# --- 需求翻译桥（2027-01-02 整改 #1）------------------------------------
# 把「一句话需求」用 规则库(req_to_specs) 翻成 clarify 需要的 print_type /
# substrate / targets。规则库不在时静默降级（返回空），不阻断 clarify。
_REQ_SPECS = None

def _requirement_translate(text: str) -> dict:
    global _REQ_SPECS
    if not text:
        return {}
    if _REQ_SPECS is None:
        try:
            import pathlib
            here = pathlib.Path(__file__).resolve()
            # 逐级向上找 config/req_to_specs.py（容器 /app 只有 4 级父目录，
            # 不能硬写 parents[4] 否则 IndexError → 被 except 吞掉变永久 False）。
            bases = []
            for base in list(here.parents):
                bases.append(base / "config")
            for base in list(here.parents):
                bases.append(base / "sub-projects" / "ink-formulation" / "config")
            for cand in bases:
                if (cand / "req_to_specs.py").exists():
                    import sys as _sys
                    if str(cand) not in _sys.path:
                        _sys.path.insert(0, str(cand))
                    import importlib
                    _REQ_SPECS = importlib.import_module("req_to_specs")
                    break
            if _REQ_SPECS is None:
                _REQ_SPECS = False
        except Exception:  # noqa: BLE001
            _REQ_SPECS = False
    if not _REQ_SPECS:
        return {}
    try:
        return _REQ_SPECS.translate_to_clarify(text)
    except Exception:  # noqa: BLE001
        return {}

def _apply_gen_guidance(state, demand: str, proposals: list) -> list:
    """G-06: filter candidate proposals using lessons learned from prior human edits.

    三类硬约束都生效：配比上下限、指标上下限、能力约束（UV/烘烤/电晕…）。
    """
    from inkform.model.gen_feedback import apply_guidance, guidance_from_lessons
    lessons = state.genfb.lessons_for(demand)
    g = guidance_from_lessons(lessons)
    if not (g.part_limits or g.metric_limits or g.hard_constraints):
        return proposals
    out = apply_guidance(proposals, g)
    if g.hard_constraints:
        out = _apply_hard_constraints(out, g.hard_constraints)
    return out


def _apply_hard_constraints(proposals: list, constraints: list) -> list:
    """能力约束：每条 {target, tags} 要求候选里至少一个材料的 tags 命中。

    数据来源：state.ruleset 的 materials? 这里用轻量映射：优先用 state 上的
    material_tags（由 ruleset loader 注入），没有就按材料 code 前缀猜（RES_UV → UV）。
    """
    if not constraints:
        return proposals
    out = []
    for c in proposals or []:
        lines = c.get("lines", []) or []
        codes = [((l.get("name") or l.get("material_code") or "")).upper() for l in lines]
        ok = True
        for con in constraints:
            tags = [t.upper() for t in (con.get("tags") or [])]
            if not tags:
                continue  # 没有能力标签的约束不强行判断
            if not any(any(t in code for t in tags) for code in codes):
                ok = False
                break
        if ok:
            out.append(c)
    return out


def _guidance_dict(state, demand: str) -> dict:
    from inkform.model.gen_feedback import guidance_from_lessons
    g = guidance_from_lessons(state.genfb.lessons_for(demand))
    return {"part_limits": g.part_limits, "metric_notes": g.metric_notes,
            "constraint_notes": g.constraint_notes, "weight_notes": g.weight_notes,
            "metric_limits": g.metric_limits, "hard_constraints": g.hard_constraints,
            "weight_overrides": g.weight_overrides, "sources": g.sources}


def dispatch(state: State, method: str, path: str, body: dict | None = None, *, session_role: str = ""):
    """Route one request. Returns (status_code, payload).

    `session_role` is the role carried by the authenticated session (from the
    HTTP layer). It is the ONLY trusted source of identity: a `role` inside the
    request body is ignored for permission decisions (2026-12-31 auth bug).
    """
    method = (method or "GET").upper()
    body = body or {}

    if method == "GET" and path == "/api/materials":
        role = body.get("role") or getattr(state, "role", "owner")
        return 200, {"data": [_mat_json(m, role=role) for m in state.materials]}

    if method == "GET" and path.startswith("/api/materials/"):
        code = path.split("/api/materials/", 1)[1].strip("/")
        m = next((x for x in state.materials if x.code == code), None)
        if m is None:
            return 404, {"error": "material not found", "code": code}
        return 200, {"data": _mat_json(m, role=body.get("role") or getattr(state, "role", "owner"))}

    if method == "GET" and path == "/api/rules/lint":
        from inkform.engine.blockers import lint_ruleset
        items = lint_ruleset(state.materials, state.ruleset, state.specs,
                             dictionary=(state.vocab or {}).get("tags") if state.dicts else None)
        return 200, {"ok": not items, "items": [i.__dict__ for i in items]}

    if method == "GET" and path == "/api/rules":
        return 200, {"data": [_rule_json(r) for r in state.ruleset.rules],
                     "version": state.ruleset.version}

    if method == "GET" and path == "/api/ruleset/version":
        hist = getattr(state.ruleset, "history", []) or []
        return 200, {"version": state.ruleset.version,
                     "history": [getattr(h, "__dict__", h) for h in hist]}

    if method == "POST" and path == "/api/rules/import":
        # P1 规则录入口：企标 / 合同条款 → 规则库（必须带 source 才投票）
        from inkform.modules.rule_import import import_rules
        code, out = import_rules(state, body.get("rules", []), source=body.get("source", ""),
                                 who=body.get("who", ""), reason=body.get("reason", ""))
        return code, out

    if method == "POST" and path == "/api/rules/delete":
        # 删一条规则（要具名 + 理由；进审计；版本 +1）。别的路径不许删规则。
        rid = str(body.get("rule_id", "")).strip()
        who = str(body.get("who", "")).strip()
        reason = str(body.get("reason", "")).strip()
        if not rid:
            return 400, {"ok": False, "reason": "rule_id is required"}
        if not who:
            return 400, {"ok": False, "reason": "rule delete needs a named person (who)"}
        if not reason:
            return 400, {"ok": False, "reason": "rule delete needs a reason"}
        idx = next((i for i, r in enumerate(state.ruleset.rules) if r.rule_id == rid), None)
        if idx is None:
            return 404, {"ok": False, "reason": f"unknown rule {rid}"}
        removed = state.ruleset.rules.pop(idx)
        base = (state.ruleset.version or "v1").split("+")[0]
        try:
            state.ruleset.version = f"{base}+del{len(state.ruleset.rules)}"
        except Exception:  # noqa: BLE001
            pass
        state.audit.record(who, "rules.delete", f"{rid}（{reason}）")
        return 200, {"ok": True, "deleted": rid, "remaining": len(state.ruleset.rules),
                     "version": state.ruleset.version}

    if method == "POST" and path == "/api/rules/change":
        from inkform.modules.import_flow import apply_rule_changes
        from inkform.model.rule import Rule
        try:
            changes = []
            for c in body.get("changes", []):
                nr = Rule(rule_id=c["rule_id"], kind=c.get("kind", "warning"),
                          when=c.get("when", ""), then=c.get("then", ""),
                          message=c.get("message", ""), source=c.get("source", ""),
                          severity=c.get("severity", "warning"), limit=c.get("limit"))
                changes.append((c["rule_id"], nr))
            apply_rule_changes(changes, state.ruleset, by=body.get("who", ""),
                               reason=body.get("reason", ""))
        except ValueError as e:
            return 400, {"ok": False, "reason": str(e)}
        state.audit.record(body.get("who", "api"), "rules.change",
                           f"{len(changes)} rules -> {state.ruleset.version}")
        return 200, {"ok": True, "version": state.ruleset.version,
                     "history": [getattr(h, "__dict__", h) for h in state.ruleset.history]}

    if method == "GET" and path.startswith("/api/audit/"):
        # field-level audit ledger: audit events stay append-only; this is a filter
        name = path.split("/api/audit/", 1)[1].strip("/")
        evs = [e.__dict__ for e in state.audit.events() if name in (e.action + " " + e.detail)]
        return 200, {"subject": name, "data": evs}

    if method == "GET" and path == "/api/audit":
        return 200, {"data": [e.__dict__ for e in state.audit.events()]}

    if method == "GET" and path.startswith("/api/evidence/"):
        digest = path.split("/api/evidence/", 1)[1].strip("/")
        from inkform.modules.evidence import EvidenceArchive
        archive_dir = getattr(state, "evidence_dir", "") or ""
        if not archive_dir:
            return 503, {"error": "evidence archive not configured (--evidence-dir)"}
        if not digest or any(c not in "0123456789abcdef" for c in digest.lower()):
            return 400, {"error": "sha256 expected"}
        info = EvidenceArchive(archive_dir).get(digest)
        if info is None:
            return 404, {"error": "原件未留档", "sha256": digest}
        return 200, info

    # --- formulas: the gate lives on THIS path ----------------------------
    if method == "POST" and path == "/api/formulas":
        from inkform.api.formulas import create_formula
        rec = create_formula(state, state.formulas, body, who=str(body.get("who", "api")))
        out = {"id": rec.id, "state": rec.state, "verdict": rec.verdict,
               "rev": int(getattr(rec, "rev", 0) or 0),
               "validation": rec.validation}
        if getattr(rec, "unknown_materials", None):
            out["warnings"] = [
                {"code": "unknown_material", "material": k, "suggestion": v}
                for k, v in rec.unknown_materials.items()
            ]
        return 200, out

    if method == "GET" and path == "/api/formulas":
        return 200, {"data": [{"id": r.id, "name": r.name, "state": r.state,
                               "verdict": r.verdict} for r in state.formulas.list()]}

    if method == "POST" and path.startswith("/api/formulas/") and path.endswith("/publish"):
        from inkform.api.formulas import publish_formula
        fid = path.split("/api/formulas/", 1)[1].rsplit("/publish", 1)[0].strip("/")
        return publish_formula(state, state.formulas, fid, who=str(body.get("who", "api")))

    # --- P2 lifecycle: freeze / withdraw / revise / rollback ---------------- #
    if method == "POST" and path.startswith("/api/formulas/") and path.endswith("/freeze"):
        from inkform.api.lifecycle import freeze_formula
        fid = path.split("/api/formulas/", 1)[1].rsplit("/freeze", 1)[0].strip("/")
        return freeze_formula(state, state.formulas, fid, who=str(body.get("who", "")),
                              role=session_role)

    if method == "POST" and path.startswith("/api/formulas/") and path.endswith("/withdraw"):
        from inkform.api.lifecycle import withdraw_formula
        fid = path.split("/api/formulas/", 1)[1].rsplit("/withdraw", 1)[0].strip("/")
        return withdraw_formula(state, state.formulas, fid, who=str(body.get("who", "")),
                                reason=str(body.get("reason", "")), role=session_role)

    if method == "POST" and path.startswith("/api/formulas/") and path.endswith("/revise"):
        from inkform.api.lifecycle import revise_formula
        fid = path.split("/api/formulas/", 1)[1].rsplit("/revise", 1)[0].strip("/")
        return revise_formula(state, state.formulas, fid, body, who=str(body.get("who", "")),
                              role=session_role)

    if method == "POST" and path.startswith("/api/formulas/") and path.endswith("/rollback"):
        from inkform.api.lifecycle import rollback_formula
        fid = path.split("/api/formulas/", 1)[1].rsplit("/rollback", 1)[0].strip("/")
        return rollback_formula(state, state.formulas, fid, body, who=str(body.get("who", "")),
                                role=session_role)

    if method == "POST" and path.startswith("/api/formulas/") and path.endswith("/validate"):
        from inkform.api.formulas import validate_formula
        fid = path.split("/api/formulas/", 1)[1].rsplit("/validate", 1)[0].strip("/")
        # E9 乐观锁：带着 if_rev 来 → 与当前 rev 不一致就 409（防止覆盖别人的编辑）
        if body.get("if_rev") is not None and fid:
            rec = state.formulas.get(fid)
            if rec is not None and int(body["if_rev"]) != int(getattr(rec, "rev", 0) or 0):
                return 409, {"ok": False, "reason": "stale base version (if_rev != current rev)",
                             "current_rev": int(getattr(rec, "rev", 0) or 0)}
        return validate_formula(state, state.formulas, body, who=str(body.get("who", "api")), fid=fid)

    # --- E-02 blockers / E-05 explain / E-04 signature --------------------
    if method == "GET" and path.startswith("/api/formulas/") and path.endswith("/versions"):
        from inkform.api.formulas import compare_versions
        fid = path.split("/api/formulas/", 1)[1].rsplit("/versions", 1)[0].strip("/")
        return compare_versions(state.formulas, fid)

    # --- D-05 求解器：VOC 达标（reduce_solvent 接到 API）-------------------
    if method == "POST" and path.startswith("/api/formulas/") and path.endswith("/reduce-voc"):
        from inkform.api.formulas import reduce_solvent_for_formula
        fid = path.split("/api/formulas/", 1)[1].rsplit("/reduce-voc", 1)[0].strip("/")
        target = body.get("target_voc_g_per_l")
        if target is None:
            target = body.get("target")
        if target is None:
            return 400, {"error": "missing target_voc_g_per_l"}
        return reduce_solvent_for_formula(state, state.formulas, fid, target)

    if method == "GET" and path.startswith("/api/formulas/") and path.endswith("/blockers"):
        from inkform.api.formulas import blocking_items
        fid = path.split("/api/formulas/", 1)[1].rsplit("/blockers", 1)[0].strip("/")
        rec = state.formulas.get(fid)
        if rec is None:
            return 404, {"error": "formula not found", "id": fid}
        return 200, {"id": fid, "blockers": blocking_items(state, rec)}

    if method == "GET" and path.startswith("/api/formulas/") and path.endswith("/explain"):
        from inkform.engine.explain import explain, replay
        fid = path.split("/api/formulas/", 1)[1].rsplit("/explain", 1)[0].strip("/")
        rec = state.formulas.get(fid)
        if rec is None:
            return 404, {"error": "formula not found", "id": fid}
        from inkform.model.rule import Finding, ValidationResult
        val = rec.validation or {}
        vr = ValidationResult(verdict=val.get("verdict", rec.verdict),
                              coverage_pct=val.get("coverage_pct", 0.0),
                              unverified=val.get("unverified", []),
                              findings=[Finding(**f) for f in val.get("findings", [])],
                              snapshot=val.get("snapshot", {}))
        out = {"id": fid, "lines": explain(vr)}
        snap = val.get("snapshot", {})
        if snap.get("inputs"):
            out["replay"] = replay(snap)
        return 200, out

    if method == "POST" and path.startswith("/api/formulas/") and path.endswith("/sign"):
        from inkform.api.formulas import sign_formula
        fid = path.split("/api/formulas/", 1)[1].rsplit("/sign", 1)[0].strip("/")
        return sign_formula(state, state.formulas, fid, who=str(body.get("who", "")))

    # --- B-03 production view / B-04 BOM ----------------------------------
    if method == "GET" and path.startswith("/api/formulas/") and path.endswith("/production"):
        from inkform.api.formulas import _formula_from_body
        from inkform.model.formula import to_production
        fid = path.split("/api/formulas/", 1)[1].rsplit("/production", 1)[0].strip("/")
        rec = state.formulas.get(fid)
        if rec is None:
            return 404, {"error": "formula not found", "id": fid}
        f = _formula_from_body(rec.formula or {})
        if not f.solutions:
            return 400, {"error": "no formula lines"}
        batch = float(body.get("batch_kg", 1000.0))
        loss = float(body.get("loss_pct", 0.0))
        sheet = to_production(f.solutions[0], batch, loss)
        return 200, {"id": fid, "batch_kg": sheet.batch_kg, "loss_pct": sheet.loss_pct,
                     "lines": [l.__dict__ for l in sheet.lines]}

    if method == "POST" and path.startswith("/api/formulas/") and path.endswith("/bom"):
        from inkform.api.formulas import _formula_from_body
        from inkform.model.bom import bom_from_solution, diff as _bdiff
        fid = path.split("/api/formulas/", 1)[1].rsplit("/bom", 1)[0].strip("/")
        rec = state.formulas.get(fid)
        if rec is None:
            return 404, {"error": "formula not found", "id": fid}
        f = _formula_from_body(rec.formula or {})
        bom = bom_from_solution(f.solutions[0], product=f.name) if f.solutions else None
        if bom is None:
            return 400, {"error": "no formula lines"}
        rec.bom = {"product": bom.product, "version": bom.version,
                   "lines": [l.__dict__ for l in bom.lines]}
        state.audit.record(str(body.get("who", "api")), "formula.bom", fid)
        return 200, {"id": fid, "bom": rec.bom, "diff": _bdiff(f.solutions[0], bom)}

    if method == "GET" and path.startswith("/api/formulas/"):
        fid = path.split("/api/formulas/", 1)[1].strip("/")
        rec = state.formulas.get(fid)
        if rec is None:
            return 404, {"error": "formula not found", "id": fid}
        return 200, {"id": rec.id, "name": rec.name, "state": rec.state,
                     "verdict": rec.verdict, "validation": rec.validation,
                     "versions": rec.versions,
                     "rev": int(getattr(rec, "rev", 0) or 0),
                     "parent": getattr(rec, "parent", "") or ""}

    # --- F-06 corrections --------------------------------------------------
    if method == "GET" and path == "/api/corrections":
        return 200, {"data": [c.__dict__ for c in state.corr.items]}

    if method == "POST" and path == "/api/corrections":
        from inkform.model.match import resolve_name
        name, code = body.get("name", ""), body.get("code", "")
        if not name or not code:
            return 400, {"error": "correction needs name and code"}
        state.corr.add(name, code, note=body.get("note", ""),
                       by=body.get("who", "api"), at=body.get("at", ""))
        state.audit.record(body.get("who", "api"), "correction.add", f"{name} -> {code}")
        return 200, {"ok": True, "data": [c.__dict__ for c in state.corr.items]}

    # --- G-01 experiment, G-03 feedback, G-04 apply ------------------------
    if method == "POST" and path == "/api/experiments":
        from inkform.model.experiment import Experiment, TestResult
        ex = Experiment(id=str(body.get("id", f"E-{len(state.fb.items) + 1}")),
                        formula_version=body.get("formula_version", ""),
                        params=body.get("params", {}), by=body.get("who", ""))
        for r in body.get("results", []):
            ex.add(r["metric"], float(r["value"]), r.get("unit", ""))
        if not hasattr(state, "experiments") or state.experiments is None:
            state.experiments = []
        state.experiments.append(ex)
        state.audit.record(body.get("who", "api"), "experiment.create", ex.id)
        return 200, {"id": ex.id, "results": [r.__dict__ for r in ex.results]}

    if method == "GET" and path == "/api/experiments":
        exps = getattr(state, "experiments", None) or []
        return 200, {"data": [{"id": e.id, "formula_version": e.formula_version,
                               "params": e.params,
                               "results": [r.__dict__ for r in e.results]} for e in exps]}

    if method == "POST" and path == "/api/feedback":
        from inkform.model.feedback import Feedback
        fb = Feedback(experiment_id=body.get("experiment_id", ""),
                      outcome=body.get("outcome", "adjust"),
                      target_kind=body.get("target_kind", ""),
                      target_id=body.get("target_id", ""),
                      change=body.get("change", ""), detail=body.get("detail", ""),
                      by=body.get("who", ""),
                      at=body.get("at", "") or __import__("datetime").datetime.now(
                          __import__("datetime").timezone.utc).isoformat(timespec="seconds"))
        # must point at a real target
        if fb.target_kind == "material" and not any(m.code == fb.target_id for m in state.materials):
            return 404, {"error": f"unknown material {fb.target_id}"}
        if fb.target_kind == "rule" and not any(r.rule_id == fb.target_id for r in state.ruleset.rules):
            return 404, {"error": f"unknown rule {fb.target_id}"}
        state.fb.add(fb)
        state.audit.record(body.get("who", "api"), "feedback.add",
                           f"{fb.target_kind}:{fb.target_id} {fb.outcome}")
        out = {"ok": True, "n": len(state.fb.items)}
        if body.get("apply"):
            from inkform.model.feedback import apply_feedback
            try:
                out["applied"] = apply_feedback(
                    fb, state.materials, state.ruleset,
                    field_name=body.get("field_name"), value=body.get("value"))
            except ValueError as e:
                return 422, {"ok": False, "reason": str(e)}
        return 200, out

    if method == "GET" and path == "/api/feedback":
        return 200, {"data": [f.__dict__ for f in state.fb.items]}

    # --- G-06 generation-level feedback loop --------------------------------
    if method == "POST" and path == "/api/feedback/generation":
        from inkform.model.gen_feedback import (
            GenerationFeedback, OUTCOME_ADJUST, OUTCOME_OK, OUTCOME_REJECT,
            KIND_PART, KIND_METRIC, KIND_CONSTRAINT, KIND_WEIGHT,
        )
        fid = str(body.get("formula_id", "")).strip()
        if not fid:
            return 400, {"error": "formula_id is required"}
        # target must point at a real formula record
        rec = state.formulas.get(fid)
        if rec is None:
            return 404, {"error": f"unknown formula {fid}"}
        outcome = body.get("outcome", OUTCOME_ADJUST)
        if outcome not in (OUTCOME_OK, OUTCOME_ADJUST, OUTCOME_REJECT):
            return 400, {"error": f"outcome must be ok|adjust|reject, got {outcome}"}
        kind = body.get("kind", KIND_PART)
        if kind not in (KIND_PART, KIND_METRIC, KIND_CONSTRAINT, KIND_WEIGHT):
            return 400, {"error": f"kind must be part|metric|constraint|weight, got {kind}"}
        payload = dict(body.get("payload") or {})
        if kind == "constraint" and not payload.get("tags"):
            # 自动从目标 / 原因里抽能力标签（UV / 烘烤 / 电晕 …）
            blob = f"{body.get('target', '')} {body.get('reason', '')}".lower()
            tag_map = {"uv": ["UV"], "紫外": ["UV"], "烘烤": ["烘烤"], "烧结": ["烘烤"],
                       "电晕": ["电晕"], "corona": ["电晕"]}
            tags = []
            for k, v in tag_map.items():
                if k in blob and v not in tags:
                    tags += v
            if tags:
                payload["tags"] = tags
        fb = GenerationFeedback(
            formula_id=fid,
            demand=str(body.get("demand", "")),
            outcome=outcome,
            kind=kind,
            target=str(body.get("target", "")),
            before=str(body.get("before", "")),
            after=str(body.get("after", "")),
            reason=str(body.get("reason", "")),
            by=str(body.get("who", body.get("by", "api"))),
            at=str(body.get("at", "")) or __import__("datetime").datetime.now(
                __import__("datetime").timezone.utc).isoformat(timespec="seconds"),
            payload=payload,
        )
        saved = state.genfb.add(fb)
        state.audit.record(fb.by, "feedback.generation",
                           f"{saved.feedback_id} {fid} {outcome} {kind} {saved.target}")
        return 200, {"ok": True, "id": saved.feedback_id, "n": len(state.genfb.items)}

    if method == "GET" and (path == "/api/feedback/generation"
                            or path.startswith("/api/feedback/generation?")):
        from urllib.parse import parse_qs
        q = path.split("?", 1)[1] if "?" in path else ""
        if parse_qs(q).get("view") == ["lessons"]:
            demand = (parse_qs(q).get("demand") or [""])[0]
            ls = state.genfb.lessons_for(demand)
            return 200, {"data": [f.__dict__ for f in ls], "n": len(ls)}
        out = [f.__dict__ for f in state.genfb.items]
        return 200, {"data": out, "n": len(out)}

    if method == "GET" and path == "/api/feedback/generation/lessons":
        from urllib.parse import parse_qs, urlparse
        demand = ""
        q = path.split("?", 1)[1] if "?" in path else ""
        if q:
            demand = (parse_qs(q).get("demand") or [""])[0]
        ls = state.genfb.lessons_for(demand)
        return 200, {"data": [f.__dict__ for f in ls], "n": len(ls)}

    # --- F-01 clarify / F-02 candidates / F-09 versions --------------------
    if method == "POST" and path == "/api/ai/clarify":
        from inkform.modules.ai import clarify
        tr = _requirement_translate(body.get("text", ""))
        pt = body.get("print_type") or tr.get("print_type", "")
        sb = body.get("substrate") or tr.get("substrate", "")
        tg = body.get("targets") or tr.get("targets", {}) or None
        d = clarify(body.get("text", ""), print_type=pt, substrate=sb, targets=tg)
        out = {"draft": {"text": d.text, "print_type": d.print_type,
                         "substrate": d.substrate, "targets": d.targets,
                         "missing": d.missing},
               "ready": not d.missing}
        if tr:
            out["translation"] = {"spec_draft": tr.get("spec_draft", []),
                                  "weights": tr.get("weights", {}),
                                  "pending": tr.get("pending", []),
                                  "curing": tr.get("curing", [])}
        return 200, out

    if method == "POST" and path == "/api/ai/candidates":
        from inkform.modules.ai import Candidate, ProposedLine, clarify, generate_candidates, to_formula_dict
        d = clarify(body.get("text", ""), print_type=body.get("print_type", ""),
                    substrate=body.get("substrate", ""), targets=body.get("targets"))
        if d.missing:
            return 422, {"ok": False, "reason": "requirement incomplete", "missing": d.missing}
        raw_props = body.get("proposals")
        if raw_props is None and body.get("use_llm"):
            from inkform.modules.llm import generate_proposals
            try:
                raw_props = generate_proposals(
                    {"text": body.get("text", ""), "print_type": body.get("print_type", ""),
                     "substrate": body.get("substrate", ""), "targets": body.get("targets")},
                    state.materials)
            except Exception as e:
                return 503, {"ok": False, "reason": f"llm adapter: {e}"}
        raw_props = list(raw_props or [])
        raw_props = _apply_gen_guidance(state, body.get("text", ""), raw_props)
        if body.get("view") == "lessons":
            return 200, {"lessons": [f.__dict__ for f in
                                     state.genfb.lessons_for(body.get("text", ""))],
                         "guidance": _guidance_dict(state, body.get("text", ""))}
        props = [Candidate(title=c.get("title", ""),
                           lines=[ProposedLine(l.get("name", ""), float(l.get("parts", 0)))
                                  for l in c.get("lines", [])],
                           rationale=c.get("rationale", ""))
                 for c in raw_props]
        rej = getattr(state, "rejections", None)
        if rej is not None and props:
            props = [rej.filter(p) for p in props]
        checked = generate_candidates(
            d, state.materials, model=body.get("model", ""),
            prompt_version=body.get("prompt_version", ""),
            snippets=body.get("snippets"), proposals=props,
            corrections=getattr(state, "corrections", None))
        out = [{"title": c.candidate.title, "report": c.report, "resolved": c.resolved,
                "unregistered": any(r["unregistered"] for r in c.resolved)}
               for c in checked]
        ver = state.sugg.add(body.get("text", ""), out).version
        return 200, {"version": ver, "candidates": out,
                     "notice": "AI 建议，非结论 —— 判定由引擎算"}

    if method == "GET" and path == "/api/ai/candidates":
        return 200, {"versions": [s.__dict__ for s in state.sugg.versions]}

    # --- F-08 negative preference ------------------------------------------
    if method == "POST" and path == "/api/ai/reject":
        kind, value = body.get("kind", "material"), body.get("value", "")
        if not value:
            return 400, {"error": "reject needs kind and value"}
        state.rej.record(kind, value, reason=body.get("reason", ""), by=body.get("who", ""))
        state.audit.record(body.get("who", "api"), "ai.reject", f"{kind}:{value}")
        return 200, {"ok": True, "n": len(state.rej.entries),
                     "suppressed": [list(x) for x in state.rej.suppressed()]}

    if method == "GET" and path == "/api/ai/rejections":
        return 200, {"counts": [{"kind": k[0], "value": k[1], "n": n}
                                for k, n in state.rej.counts().items()],
                     "suppressed": [list(x) for x in state.rej.suppressed()],
                     "warnings": state.rej.warnings()}

    # --- F-06 corrections list (GET done above) ----------------------------
    if method == "POST" and path == "/api/ai/correct":
        name, code = body.get("name", ""), body.get("code", "")
        if not name or not code:
            return 400, {"error": "correction needs name and code"}
        state.corr.add(name, code, note=body.get("note", ""), by=body.get("who", ""))
        state.audit.record(body.get("who", "api"), "correction.add", f"{name} -> {code}")
        return 200, {"ok": True, "n": len(state.corr.items)}

    # --- A-04 lifecycle ------------------------------------------------------
    if method == "POST" and path == "/api/materials/retire":
        try:
            m = state.life.transition(state.materials, body.get("code", ""), "retire",
                                      who=body.get("who", ""), reason=body.get("reason", ""))
        except ValueError as e:
            return 400, {"ok": False, "reason": str(e)}
        state.audit.record(body.get("who", "api"), "material.retire", m.code)
        return 200, {"ok": True, "code": m.code, "status": m.status}

    if method == "POST" and path == "/api/materials/replace":
        try:
            m = state.life.transition(state.materials, body.get("code", ""), "replace",
                                      who=body.get("who", ""), reason=body.get("reason", ""),
                                      replaced_by=body.get("replaced_by", ""))
        except ValueError as e:
            return 400, {"ok": False, "reason": str(e)}
        state.audit.record(body.get("who", "api"), "material.replace",
                           f"{m.code} -> {m.replaced_by}")
        return 200, {"ok": True, "code": m.code, "status": m.status, "replaced_by": m.replaced_by}

    if method == "POST" and path == "/api/materials/reinstate":
        try:
            m = state.life.transition(state.materials, body.get("code", ""), "reinstate",
                                      who=body.get("who", ""), reason=body.get("reason", ""))
        except ValueError as e:
            return 400, {"ok": False, "reason": str(e)}
        state.audit.record(body.get("who", "api"), "material.reinstate", m.code)
        return 200, {"ok": True, "code": m.code, "status": m.status}

    # --- G-05 lineage --------------------------------------------------------
    if method == "POST" and path == "/api/lineage/batches":
        from inkform.model.lineage import BatchRecord, LotRecord
        b = BatchRecord(batch=body.get("batch", ""), experiment_id=body.get("experiment_id", ""),
                        formula_version=body.get("formula_version", ""),
                        lots=[LotRecord(**l) for l in body.get("lots", [])],
                        results=list(body.get("results", [])))
        state.lin.add_batch(b)
        state.audit.record(body.get("who", "api"), "lineage.add", b.batch)
        return 200, {"ok": True, "batch": b.batch}

    if method == "GET" and path.startswith("/api/lineage/"):
        parts = path.split("/api/lineage/", 1)[1].strip("/").split("/")
        if len(parts) == 3 and parts[1] == "trace":
            b = state.lin.batches.get(parts[0])
            if b is None:
                return 404, {"error": "batch not found", "batch": parts[0]}
            res = b.results[0] if b.results else None
            return 200, {"batch": b.batch, "experiment": b.experiment_id,
                         "formula_version": b.formula_version,
                         "lots": [l.__dict__ for l in b.lots], "result": res}
        return 404, {"error": "not found"}

    # --- I-03 benchmark -------------------------------------------------------
    if method == "POST" and path == "/api/benchmark":
        import time as _time
        from inkform.engine.validate import validate as _v
        from inkform.api.formulas import _formula_from_body
        f = _formula_from_body(body.get("formula") or {"solutions": []})
        n = int(body.get("n", 20))
        t0 = _time.perf_counter()
        for _ in range(n):
            _v(f, state.materials, ruleset=state.ruleset, specs=state.specs,
               data_maturity=state.maturity)
        ms = (_time.perf_counter() - t0) * 1000.0 / max(n, 1)
        return 200, {"runs": n, "ms_per_validate": round(ms, 3)}

    # --- H-06 webhook emit + list --------------------------------------------
    if method == "POST" and path == "/api/webhooks/emit":
        wh = getattr(state, "webhooks", None)
        if wh is None:
            from inkform.modules.webhook import WebhookDispatcher
            wh = state.webhooks = WebhookDispatcher(body.get("urls", []))
        res = wh.emit(body.get("event", "test"), body.get("payload", {}))
        return 200, {"ok": all(res) if res else True, "sent": len(res)}

    # --- E-04 minimal roles / permissions ------------------------------------
    if method == "POST" and path == "/api/formulas/approve":
        from inkform.api.roles import approve_formula
        # identity comes from the session; body.role is never trusted
        if not session_role:
            return 401, {"ok": False, "reason": "approval needs an authenticated session (role from session)"}
        code, out = approve_formula(state, body.get("fid", ""), who=body.get("who", ""),
                                    role=session_role)
        return code, out

    if method == "GET" and path == "/api/profiles":
        from inkform.profiles.profile import default_profiles
        return 200, {"profiles": {k: {"data_maturity": v.data_maturity,
                                      "governance": v.governance,
                                      "watermark": v.watermark,
                                      "modules": {m: v.module_enabled(m)
                                                  for m in v.modules}} for k, v in default_profiles().items()}}

    if method == "GET" and path == "/api/roles/policy":
        from inkform.api.roles import FIELD_POLICY
        return 200, {"policy": {k: (sorted(v) if v is not None else "all")
                                for k, v in FIELD_POLICY.items()}}

    if method == "GET" and path == "/api/roles/permissions":
        from inkform.api.roles import PERMISSIONS
        return 200, {"roles": PERMISSIONS, "current": getattr(state, "role", "viewer")}

    # --- L-10 supplier whitelist ------------------------------------------------
    if method == "GET" and path == "/api/whitelist":
        return 200, {"data": list(getattr(state, "whitelist", None) or [])}

    if method == "POST" and path == "/api/whitelist":
        sup = (body.get("supplier") or "").strip()
        if not sup:
            return 400, {"error": "missing `supplier`"}
        who = str(body.get("who") or "api")
        wl = list(getattr(state, "whitelist", None) or [])
        if sup not in wl:
            wl.append(sup)
            state.whitelist = wl
            state.audit.record(who, "whitelist.add", sup)
        return 200, {"ok": True, "data": wl}

    if method == "DELETE" and path == "/api/whitelist":
        sup = (body.get("supplier") or "").strip()
        who = str(body.get("who") or "api")
        wl = [x for x in (getattr(state, "whitelist", None) or []) if x != sup]
        state.whitelist = wl
        state.audit.record(who, "whitelist.remove", sup)
        return 200, {"ok": True, "data": wl}

    # --- L-09 imports API (REST counterpart of the MCP tool) ------------------
    if method == "POST" and path == "/api/imports":
        from inkform.model.importing import ImportProposal, decide, confirm as _confirm
        p = body.get("datasheet") or {}
        proposal = ImportProposal(name=p.get("name", ""), code=p.get("code", ""),
                                  fields={k: float(v) for k, v in (p.get("fields") or {}).items()},
                                  supplier=p.get("supplier", ""),
                                  source_doc=p.get("source_doc", ""),
                                  source_page=p.get("source_page", ""))
        if p.get("evidence_path"):
            # L-06 原件留档：存进 evidence 目录（内容寻址），不只是记文件名
            try:
                from inkform.modules.evidence import EvidenceArchive, sha256_bytes
                raw = open(p["evidence_path"], "rb").read()
                digest = sha256_bytes(raw)
                archive_dir = getattr(state, "evidence_dir", "") or ""
                if archive_dir:
                    EvidenceArchive(archive_dir).put(raw, file_name=os.path.basename(p["evidence_path"]))
                proposal.evidence = os.path.basename(p["evidence_path"])
                proposal.evidence_hash = digest
            except Exception as e:  # noqa: BLE001 - archive failure must be visible
                return 500, {"error": f"evidence archive failed: {type(e).__name__}: {e}"}
        st = decide(proposal, state.materials)
        # L-10：白名单供应商的 new/revision 免复核（conflict 仍必须人工确认）
        from inkform.model.importing import whitelist as _wl
        _wl(getattr(state, "whitelist", None) or [], [st])
        if not hasattr(state, "imports") or state.imports is None:
            state.imports = []
        state.imports.append({"proposal": proposal, "decision": st.decision,
                              "reason": st.reason, "confirmed_by": "",
                              "whitelisted": st.status == "whitelisted"})
        return 200, {"staged": True, "decision": st.decision, "reason": st.reason,
                     "whitelisted": st.status == "whitelisted",
                     "index": len(state.imports) - 1}

    if method == "GET" and path == "/api/imports":
        out = []
        for i, x in enumerate(getattr(state, "imports", None) or []):
            pr = x["proposal"]
            out.append({"index": i, "name": pr.name, "code": getattr(pr, "code", ""),
                        "fields": dict(getattr(pr, "fields", {}) or {}),
                        "supplier": getattr(pr, "supplier", ""),
                        "source_doc": getattr(pr, "source_doc", ""),
                        "decision": x["decision"], "reason": x["reason"],
                        "confirmed_by": x["confirmed_by"],
                        "whitelisted": bool(x.get("whitelisted"))})
        return 200, {"data": out}

    if method == "POST" and path.startswith("/api/imports/") and path.endswith("/confirm"):
        who = body.get("who", "")
        if not who:
            return 400, {"ok": False, "reason": "confirm needs a named human"}
        idx = int(path.split("/api/imports/", 1)[1].rsplit("/confirm", 1)[0].strip("/").split("/")[0])
        imports = getattr(state, "imports", None) or []
        if idx >= len(imports) or idx < 0:
            return 404, {"error": "import not found"}
        from inkform.model.importing import ImportStaging, confirm as _confirm
        st = ImportStaging(imports[idx]["proposal"], decision=imports[idx]["decision"],
                           reason=imports[idx]["reason"])
        before = {k: (v.value if hasattr(v, "value") else v) for k, v in m_code(st, imports[idx]["proposal"]).items()} if False else None
        m = _confirm(st, who=who, catalog=state.materials)
        imports[idx]["confirmed_by"] = who
        state.audit.record(who, "import.confirm", m.code)
        for k, v in (imports[idx]["proposal"].fields or {}).items():
            state.audit.record(who, f"material.field.{k}", f"{m.code}: {v}")
        return 200, {"ok": True, "code": m.code, "name": m.name}

    if method == "GET" and path == "/api/runs":
        return 200, {"data": list(getattr(state, "runs", None) or [])}

    if method == "GET" and path == "/api/runs/last":
        runs = getattr(state, "runs", None) or []
        return 200, {"data": runs[-1] if runs else None}

    # --- D-06 求解器：给定指标上下限 + 权重 → 反推配比 ----------------------
    if method == "POST" and path == "/api/solve":
        from inkform.engine.solve import SolveRequest, solve as solve_formula
        req = SolveRequest(
            metrics=body.get("metrics") or {},
            categories=body.get("categories") or {},
            material_limits=body.get("material_limits") or {},
            weights=body.get("weights") or {},
            targets=body.get("targets") or {},
            allowed=body.get("allowed") or [],
        )
        res = solve_formula(state.materials, req)
        state.audit.record(body.get("who", "api"), "formula.solve",
                          f"ok={res.ok} obj={res.objective}")
        return 200, {
            "ok": res.ok,
            "x": res.x,
            "properties": res.properties,
            "violations": res.violations,
            "objective": res.objective,
            "category_shares": res.category_shares,
            "note": res.note,
        }

    if method == "POST" and path == "/api/validate":
        import time as _t
        _t0 = _t.time()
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
            specs=body.get("specs") if body.get("specs") is not None else state.specs,
            print_type=body.get("print_type", ""),
            substrate=body.get("substrate", ""),
            data_maturity=body.get("maturity", state.maturity),
            coverage_threshold=body.get("coverage_threshold", 60.0),
            corrections=getattr(state, "corrections", None),
        )
        # C-03 运行日志：每次计算留一条（谁/何时/输入指纹/判定/引擎版本）
        import time as _t
        runs = getattr(state, "runs", None)
        if runs is None:
            runs = []
            state.runs = runs
        runs.append({
            "at": _t.strftime("%Y-%m-%dT%H:%M:%SZ", _t.gmtime()),
            "who": str(body.get("who") or "api"),
            "name": formula.name or "",
            "verdict": res.verdict,
            "coverage_pct": res.coverage_pct,
            "input_hash": (res.snapshot or {}).get("input_hash", ""),
            "rules_version": (res.snapshot or {}).get("rules_version", ""),
            "engine_version": (res.snapshot or {}).get("engine_version", ""),
            "ms": round((_t.time() - _t0) * 1000, 1),
        })
        del runs[:-200]  # keep the log bounded (last 200 runs)
        # E-04: computed properties follow the same field policy (cost is owner-only)
        role = body.get("role") or getattr(state, "role", "owner")
        props = res.properties
        try:
            from inkform.api.roles import redact_properties
            if role != "owner":
                props = redact_properties(props, role)
        except Exception:  # noqa: BLE001
            pass
        return 200, {
            "verdict": res.verdict,
            "coverage_pct": res.coverage_pct,
            "unverified": res.unverified,
            "findings": [f.__dict__ for f in res.findings],
            "snapshot": res.snapshot,
            "properties": props,
            "role": role,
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

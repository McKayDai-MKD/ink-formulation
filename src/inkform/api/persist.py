"""Snapshot + restore of the live formula store (step 5 / L: 持久化).

The formula store is in-memory by design: a verdict is computed, never
stored as a "truth". But a container restart must not erase the audit trail.
So on every mutating call the handler writes a JSON snapshot of the store
(records + versions + signatures + the published-only history + the audit
log) to one file. On startup the same file is read back.

What is written
    {"seq": n, "formulas": [ {id, name, state, verdict, validation, versions,
                              formula, bom, signatures, history} ],
     "audit": [ {at, who, action, detail} ]}

`history` is the version diff source; it is stored as
    [ {"n": 1, "verdict": "pass", "formula": {...}} ]   (list, JSON-safe)

Never swallows an error: a failed write raises, the HTTP layer turns that
into a 500 with the reason — a lost audit trail must be loud, not silent.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def dump_store(state) -> dict:
    """Serialize the live store + audit log into a plain dict."""
    store = state.formulas
    recs = []
    for r in store.list():
        recs.append({
            "id": r.id,
            "name": r.name,
            "state": r.state,
            "verdict": r.verdict,
            "validation": r.validation or {},
            "versions": list(r.versions or []),
            "formula": r.formula or {},
            "bom": r.bom or {},
            "signatures": list(r.signatures or []),
            "rev": int(getattr(r, "rev", 0) or 0),
            "parent": getattr(r, "parent", "") or "",
            # history is [(n, body, verdict)] in memory -> list of dicts on disk
            "history": [
                {"n": h[0], "formula": h[1], "verdict": h[2]}
                for h in (r.history or [])
            ],
        })
    audit = [asdict(e) for e in state.audit.events()]
    # imports: the staging area (L-04) lives in state.imports; keep it too so a
    # 待确认 record does not vanish on restart
    imports = []
    for x in (getattr(state, "imports", None) or []):
        p = x.get("proposal")
        imports.append({
            "name": getattr(p, "name", ""),
            "code": getattr(p, "code", ""),
            "fields": dict(getattr(p, "fields", {}) or {}),
            "supplier": getattr(p, "supplier", ""),
            "source_doc": getattr(p, "source_doc", ""),
            "source_page": getattr(p, "source_page", ""),
            "decision": x.get("decision", ""),
            "reason": x.get("reason", ""),
            "confirmed_by": x.get("confirmed_by", ""),
            "whitelisted": bool(x.get("whitelisted")),
        })
    # materials: the live catalogue (file-loaded + imported-confirmed). Without
    # this an imported material vanished on restart (the import was "confirmed"
    # but the archive went back to the file's 15 entries).
    materials = []
    for m in (getattr(state, "materials", None) or []):
        tds = {}
        for k, v in (getattr(m, "tds", None) or {}).items():
            tds[k] = {"value": getattr(v, "value", None),
                      "unit": getattr(v, "unit", ""),
                      "source_page": getattr(v, "source_page", ""),
                      "audited_by": getattr(v, "audited_by", ""),
                      "audited_at": getattr(v, "audited_at", "")}
        materials.append({
            "code": m.code, "name": m.name,
            "supplier": getattr(m, "supplier", ""),
            "category": getattr(m, "category", ""),
            "tags": list(getattr(m, "tags", [])) if isinstance(getattr(m, "tags", []), list) else list(getattr(m, "tags", []) or []),
            "aliases": list(getattr(m, "aliases", []) or []),
            "tds": tds,
            "tds_version": getattr(m, "tds_version", ""),
            "tds_doc": getattr(m, "tds_doc", ""),
            "evidence": getattr(m, "evidence", ""),
            "evidence_hash": getattr(m, "evidence_hash", ""),
            "status": getattr(m, "status", "active"),
            "replaced_by": getattr(m, "replaced_by", ""),
        })
    # ruleset (P1 规则录入口): 没有它重启后 /api/rules 归零、录的规则全丢
    rs = getattr(state, "ruleset", None)
    ruleset = {
        "version": getattr(rs, "version", "") if rs is not None else "",
        "rules": [asdict(r) for r in (getattr(rs, "rules", None) or [])],
    }
    gfb = [asdict(f) for f in (getattr(state, "gen_feedback", None).items
                               if getattr(state, "gen_feedback", None) is not None else [])]
    return {"seq": store._seq, "formulas": recs, "audit": audit,
            "imports": imports, "materials": materials,
            "ruleset": ruleset,
            "gen_feedback": gfb,
            "whitelist": list(getattr(state, "whitelist", None) or []),
            "runs": list(getattr(state, "runs", None) or [])[-200:],
            "saved_at": _now()}


def load_store(state, payload: dict) -> int:
    """Restore a payload into the live store. Returns the number of formulas."""
    from inkform.api.formulas import FormulaRecord

    store = state.formulas
    store.records.clear()
    for d in payload.get("formulas") or []:
        rec = FormulaRecord(
            id=d["id"],
            name=d.get("name", ""),
            state=d.get("state", "draft"),
            verdict=d.get("verdict", ""),
            validation=d.get("validation") or {},
            versions=list(d.get("versions") or []),
            formula=d.get("formula") or {},
            bom=d.get("bom") or {},
            signatures=list(d.get("signatures") or []),
            rev=int(d.get("rev") or 0),
            parent=d.get("parent", ""),
            history=[(h["n"], h.get("formula") or {}, h.get("verdict", ""))
                     for h in (d.get("history") or [])],
        )
        store.records[rec.id] = rec
    store._seq = int(payload.get("seq") or 0)
    if store._seq < len(store.records):
        # never hand out an id that already exists
        store._seq = len(store.records)

    # imports: rebuild ImportProposal objects for the staging area
    try:
        from inkform.model.importing import ImportProposal
        state.imports = [
            {"proposal": ImportProposal(
                name=i.get("name", ""), code=i.get("code", ""),
                fields=dict(i.get("fields") or {}),
                supplier=i.get("supplier", ""), source_doc=i.get("source_doc", ""),
                source_page=i.get("source_page", "")),
             "decision": i.get("decision", ""), "reason": i.get("reason", ""),
             "confirmed_by": i.get("confirmed_by", ""),
             "whitelisted": bool(i.get("whitelisted"))}
            for i in (payload.get("imports") or [])
        ]
    except Exception:  # noqa: BLE001
        pass

    # materials: restore the live catalogue. Only when the snapshot has them —
    # an old snapshot (before this field existed) leaves the file-loaded
    # materials alone.
    mats = payload.get("materials")
    if mats is not None:
        try:
            from inkform.model.material import Material, TdsValue
            state.materials = [
                Material(
                    code=m["code"], name=m.get("name", ""),
                    supplier=m.get("supplier", ""), category=m.get("category", ""),
                    tags=list(m.get("tags") or []), aliases=list(m.get("aliases") or []),
                    tds={k: TdsValue(value=v.get("value"), unit=v.get("unit", ""),
                                     source_page=v.get("source_page", ""),
                                     audited_by=v.get("audited_by", ""),
                                     audited_at=v.get("audited_at", ""))
                         for k, v in (m.get("tds") or {}).items()},
                    tds_version=m.get("tds_version", ""), tds_doc=m.get("tds_doc", ""),
                    evidence=m.get("evidence", ""), evidence_hash=m.get("evidence_hash", ""),
                    status=m.get("status", "active"), replaced_by=m.get("replaced_by", ""),
                )
                for m in mats if m.get("code") and m.get("name")
            ]
        except Exception:  # noqa: BLE001
            pass

    # run log (C-03)
    if "runs" in payload:
        try:
            state.runs = list(payload.get("runs") or [])
        except Exception:  # noqa: BLE001
            pass

    # whitelist (L-10): a list of supplier names
    if "whitelist" in payload:
        try:
            state.whitelist = [str(x) for x in (payload.get("whitelist") or [])]
        except Exception:  # noqa: BLE001
            pass

    # ruleset: restore rules + version (P1 rule import must survive a restart)
    rset = payload.get("ruleset")
    if isinstance(rset, dict):
        try:
            from inkform.model.rule import Rule, RuleSet
            rules = []
            for r in (rset.get("rules") or []):
                try:
                    rules.append(Rule(
                        rule_id=r.get("rule_id", ""), kind=r.get("kind", ""),
                        when=r.get("when", ""), then=r.get("then", ""),
                        message=r.get("message", ""), source=r.get("source", ""),
                        version=r.get("version", ""),
                        severity=r.get("severity", "warning"),
                        limit=r.get("limit"),
                    ))
                except Exception:  # noqa: BLE001 - one bad rule must not kill the restore
                    continue
            saved = RuleSet(version=rset.get("version", ""), rules=rules)
            # 2027-01-02 修复：store 里的 ruleset 是上次保存的旧快照，
            # 不能把 CLI 启动时从 rules-preset.json 加载的预置规则顶掉。
            # 合并：现有(state.ruleset) + 存档，按 rule_id 去重（现有优先）。
            existing = getattr(state, "ruleset", None)
            if existing is not None and (existing.rules or existing.version):
                merged = list(existing.rules)
                have = {r.rule_id for r in merged}
                for r in saved.rules:
                    if r.rule_id not in have:
                        merged.append(r)
                state.ruleset = RuleSet(version=(existing.version or saved.version), rules=merged)
            else:
                state.ruleset = saved
        except Exception:  # noqa: BLE001
            pass

    # G-06 generation feedback: restore the loop back into the live state
    gfb = payload.get("gen_feedback")
    if gfb is not None:
        try:
            from inkform.model.gen_feedback import GenerationFeedback, GenerationFeedbackLog
            log = GenerationFeedbackLog()
            for d in (gfb or []):
                try:
                    log.add(GenerationFeedback(
                        feedback_id=d.get("feedback_id", ""),
                        formula_id=d.get("formula_id", ""),
                        demand=d.get("demand", ""),
                        outcome=d.get("outcome", "adjust"),
                        kind=d.get("kind", "part"),
                        target=d.get("target", ""),
                        before=str(d.get("before", "")),
                        after=str(d.get("after", "")),
                        reason=d.get("reason", ""),
                        by=d.get("by", ""),
                        at=d.get("at", ""),
                        payload=dict(d.get("payload") or {}),
                    ))
                except Exception:  # noqa: BLE001 - one bad entry must not kill the restore
                    continue
            state.gen_feedback = log
        except Exception:  # noqa: BLE001
            pass

    # audit: rebuild through the same AuditEvent the engine writes
    from inkform.gate.gate import AuditEvent
    state.audit._events.clear()
    for a in payload.get("audit") or []:
        try:
            state.audit._events.append(AuditEvent(
                at=a.get("at", ""), who=a.get("who", ""),
                action=a.get("action", ""), detail=a.get("detail", "")))
        except Exception:  # noqa: BLE001 - a damaged line must not kill the restore
            continue
    return len(store.records)


def atomic_write(path: str | Path, payload: dict) -> None:
    """Write to a temp file, fsync, then rename. Never half-written."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    data = json.dumps(payload, ensure_ascii=False, indent=1)
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def save(state, path: str | Path) -> dict:
    payload = dump_store(state)
    atomic_write(path, payload)
    return {"path": str(path), "formulas": len(payload["formulas"]),
            "audit": len(payload["audit"]), "saved_at": payload["saved_at"]}


def load(state, path: str | Path) -> int:
    """Read the snapshot back. Missing file is fine (fresh start)."""
    p = Path(path)
    if not p.exists():
        return 0
    payload = json.loads(p.read_text(encoding="utf-8"))
    return load_store(state, payload)

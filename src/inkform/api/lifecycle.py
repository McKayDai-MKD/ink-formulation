# -*- coding: utf-8 -*-
"""P2 · 状态走全：freeze / withdraw / revise / rollback（12-31 流程走查暴露的缺口）。

状态机七态（gate.STATES）本来就在，但 frozen / retired 是死状态——没有任何接口能走到。
这个模块把四条迁移补成接口，每条都要「具名的人 + 理由」，并写进审计（只增）。

    POST /api/formulas/{id}/freeze    published → frozen      上产线锁定
    POST /api/formulas/{id}/withdraw  published/reviewing/frozen → retired  撤回/作废
    POST /api/formulas/{id}/revise    published → 新 draft    改版（旧版锁定）
    POST /api/formulas/{id}/rollback  任一 → draft           回滚（新版本号）

这四条都是"人拍板"的动作：who 必填（电子记录最低要求），审计记 formula.freeze 等。
"""
from __future__ import annotations

from inkform.gate.gate import transition

_NON_RETIRABLE = ("draft", "designing", "validating", "retired")


def _gone(rec) -> bool:
    return rec is None


def _is_retirable(state_name: str) -> bool:
    """撤回：reviewing / published / frozen 可以；其余（含已 retired）不行。"""
    return state_name in ("reviewing", "published", "frozen")


def freeze_formula(state, store, fid: str, *, who: str = "", role: str = "") -> tuple[int, dict]:
    """上产线锁定：只允许 published → frozen。"""
    if not who:
        return 400, {"ok": False, "reason": "freeze needs a named person (who)"}
    if role and role not in ("reviewer", "owner"):
        return 403, {"ok": False, "reason": f"role {role!r} cannot freeze a formula"}
    rec = store.get(fid)
    if rec is None:
        return 404, {"error": "formula not found", "id": fid}
    if rec.state == "frozen":
        return 200, {"ok": True, "id": fid, "state": "frozen"}
    if rec.state != "published":
        return 409, {"ok": False, "id": fid, "reason": f"only a published formula can be frozen (now: {rec.state})"}
    rec.state = transition(rec.state, "frozen", who=who, log=state.audit)
    state.audit.record(who, "formula.freeze", fid)
    return 200, {"ok": True, "id": fid, "state": "frozen"}


def withdraw_formula(state, store, fid: str, *, who: str = "", reason: str = "",
                     role: str = "") -> tuple[int, dict]:
    """撤回 / 作废：published / reviewing / frozen → retired。必须给人名 + 理由。"""
    if not who:
        return 400, {"ok": False, "reason": "withdraw needs a named person (who)"}
    if not reason:
        return 400, {"ok": False, "reason": "withdraw needs a reason"}
    if role and role not in ("reviewer", "owner"):
        return 403, {"ok": False, "reason": f"role {role!r} cannot withdraw a formula"}
    rec = store.get(fid)
    if rec is None:
        return 404, {"error": "formula not found", "id": fid}
    if not _is_retirable(rec.state):
        return 409, {"ok": False, "id": fid,
                     "reason": f"a {rec.state} formula has nothing to withdraw"}
    rec.state = transition(rec.state, "retired", who=who, log=state.audit)
    state.audit.record(who, "formula.withdraw", f"{fid}: {reason}")
    return 200, {"ok": True, "id": fid, "state": "retired", "reason": reason}


def revise_formula(state, store, fid: str, body: dict, *, who: str = "",
                   role: str = "") -> tuple[int, dict]:
    """改版：已发布配方开一张新草稿（旧版锁定为 published，新稿是新记录 F-xxxx）。"""
    if not who:
        return 400, {"ok": False, "reason": "revise needs a named person (who)"}
    if role and role not in ("reviewer", "owner"):
        return 403, {"ok": False, "reason": f"role {role!r} cannot revise a formula"}
    rec = store.get(fid)
    if rec is None:
        return 404, {"error": "formula not found", "id": fid}
    if rec.state != "published":
        return 409, {"ok": False, "id": fid,
                     "reason": f"only a published formula can be revised (now: {rec.state})"}
    new_body = body.get("formula") if isinstance(body.get("formula"), dict) else body
    if not new_body or not new_body.get("solutions"):
        return 400, {"ok": False, "reason": "revise needs a formula body (formula.solutions)"}

    from inkform.api.formulas import FormulaRecord, create_formula

    new_rec = create_formula(state, store, new_body, who=who)
    new_rec.parent = fid
    state.audit.record(who, "formula.revise", f"{fid} -> {new_rec.id}")
    return 200, {"ok": True, "id": new_rec.id, "state": new_rec.state,
                 "revises": fid, "parent": fid}


def rollback_formula(state, store, fid: str, body: dict, *, who: str = "",
                     role: str = "") -> tuple[int, dict]:
    """回滚：回到某个历史版本，开一张新草稿（新版本号），旧记录不动。"""
    if not who:
        return 400, {"ok": False, "reason": "rollback needs a named person (who)"}
    if role and role not in ("reviewer", "owner"):
        return 403, {"ok": False, "reason": f"role {role!r} cannot roll back a formula"}
    rec = store.get(fid)
    if rec is None:
        return 404, {"error": "formula not found", "id": fid}
    hist = rec.history or []
    if not hist:
        return 409, {"ok": False, "id": fid, "reason": "no version history to roll back to"}
    to_v = body.get("to_version")
    if to_v is None:
        to_v = hist[0][0] if isinstance(hist[0], (list, tuple)) else 0
    try:
        to_v = int(to_v)
    except (TypeError, ValueError):
        return 400, {"ok": False, "reason": "to_version must be an integer"}
    snap = next((h for h in hist if isinstance(h, (list, tuple)) and int(h[0]) == to_v), None)
    if snap is None:
        return 404, {"ok": False, "id": fid, "reason": f"version {to_v} not found"}

    body_snapshot = snap[1] if len(snap) > 1 else {}
    from inkform.api.formulas import create_formula

    new_rec = create_formula(state, store, body_snapshot, who=who)
    new_rec.parent = fid
    state.audit.record(who, "formula.rollback", f"{fid} -> v{to_v} as {new_rec.id}")
    return 200, {"ok": True, "id": new_rec.id, "state": new_rec.state,
                 "rolled_back_to": to_v, "from": fid}

"""Minimal roles & permissions (E-04).

Not a full RBAC: four roles, a static permission map, and one gate — only a
`reviewer` or `owner` may approve a formula (a `submitter` cannot approve
their own work).
"""

from __future__ import annotations

PERMISSIONS = {
    "viewer": ["read"],
    "submitter": ["read", "create", "validate"],
    "reviewer": ["read", "validate", "approve", "sign"],
    "owner": ["read", "create", "validate", "approve", "sign", "manage"],
}


def can(role: str, action: str) -> bool:
    return action in PERMISSIONS.get(role, [])


def approve_formula(state, fid: str, *, who: str = "", role: str = "") -> tuple[int, dict]:
    from inkform.api.formulas import sign_formula

    if not who:
        return 400, {"ok": False, "reason": "approval needs a named person"}
    if not can(role, "approve"):
        return 403, {"ok": False, "reason": f"role {role!r} cannot approve"}
    state.role = role
    code, out = sign_formula(state, state.formulas, fid, who=who)
    if code == 200:
        state.audit.record(who, "formula.approve", fid)
        out["approved_by_role"] = role
    return code, out

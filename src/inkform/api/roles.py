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


# ---------------------------------------------------------------------------
# E-04 field-level confidentiality (per role; not just "price vs not")
# ---------------------------------------------------------------------------

# Which TDS fields a role may see. Owner sees all. Everything not listed here
# is stripped from the material JSON *and* replaced by a marker so the caller
# knows something exists but is hidden (not "the field is missing").
FIELD_POLICY = {
    "owner": None,                                   # None = all fields
    "reviewer": {"solids", "density", "voc", "viscosity", "source_page"},
    "submitter": {"solids", "voc"},
    "viewer": {"solids"},
}


def visible_fields(role: str) -> set[str] | None:
    """None = every field visible (owner); else the allowed TDS keys."""
    return FIELD_POLICY.get(role, FIELD_POLICY["viewer"])


# Legacy behaviour kept: `price` is *removed* for non-owner roles (not marked)
# — a downstream consumer must not be able to tell it exists. Other fields
# outside the policy are marked hidden so the caller can tell "not allowed"
# from "no data".
_STRIP = ("price",)


def redact_tds(tds: dict, role: str) -> dict:
    """Return the TDS dict filtered for `role`.

    - `price` is stripped for every non-owner role (backward compat).
    - any other field not in the role's policy becomes {"hidden": true, "role": ...}.
    """
    allow = visible_fields(role)
    if allow is None:
        return dict(tds)
    out = {}
    for k, v in tds.items():
        if k in _STRIP:
            continue
        if k in allow:
            out[k] = v
        else:
            out[k] = {"hidden": True, "role": role}
    return out


def redact_material(mat_dict: dict, role: str) -> dict:
    """Apply field policy to a material JSON (already built by the caller)."""
    d = dict(mat_dict)
    d["tds"] = redact_tds(d.get("tds") or {}, role)
    return d


# ---------------------------------------------------------------------------
# E-04 (part 2): the same policy applies to computed properties
# ---------------------------------------------------------------------------

# Which computed properties each role may see (cost is like price: owner only).
PROPERTY_POLICY = {
    "owner": None,
    "reviewer": {"solids_pct", "density", "voc_g_per_l", "voc_pct", "cannot_compute"},
    "submitter": {"solids_pct", "density", "voc_g_per_l", "voc_pct", "cannot_compute"},
    "viewer": {"solids_pct", "voc_pct", "cannot_compute"},
}


def redact_properties(props: dict, role: str) -> dict:
    """Filter the `properties` dict by role; hidden keys are marked, not dropped."""
    allow = PROPERTY_POLICY.get(role, PROPERTY_POLICY["viewer"])
    if allow is None:
        return dict(props or {})
    out = {}
    for k, v in (props or {}).items():
        if k in allow:
            out[k] = v
        else:
            out[k] = {"hidden": True, "role": role}
    return out

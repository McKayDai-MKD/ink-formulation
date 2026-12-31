"""Factory datasheet import: stage -> confirm (never straight into the catalogue).

L-03/L-04/L-05 in the requirement list. Two rules:

1. **导入不直连档案** — an imported datasheet lands in a staging record; only an
   explicit human confirm writes it to the catalogue.
2. **新料 / 改版 / 冲突要能分清** — before writing decide whether it is a new
   material, a revision of an existing one, or a conflict that needs a human.

This module has no LLM in it: extraction is a separate concern (the AI layer); a
`proposed` field dict is what the extractor is expected to produce.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from inkform.model.material import Material, normalize_name


@dataclass
class ImportProposal:
    """What an extractor (human or AI) proposes for one datasheet."""

    name: str
    code: str = ""                                # optional factory code (from the template)
    fields: dict = field(default_factory=dict)   # {"solids": 0.45, "voc": 0.4, ...}
    supplier: str = ""
    source_doc: str = ""
    source_page: str = ""
    # confidence per field: {"solids": 0.93} — an extractor should fill this
    confidence: dict = field(default_factory=dict)
    evidence: str = ""                 # A-02/L-06: original file name kept (no file, name only)
    evidence_hash: str = ""            # A-02/L-06: sha256 of the original file if archived


@dataclass
class ImportStaging:
    """One datasheet waiting for a human decision. Nothing is written yet."""

    proposal: ImportProposal
    status: str = "pending"        # pending | confirmed | rejected
    decision: str = ""             # new | revision | conflict | rejected
    reason: str = ""
    confirmed_by: str = ""


# ---------------------------------------------------------------------------
# L-10: supplier whitelist (「已认证的老供应商可走免复核白名单」)
# ---------------------------------------------------------------------------

def whitelist(suppliers: list[str] | tuple[str, ...] | set[str],
              requests: list[ImportStaging] | list[ImportProposal] | None = None):
    """A named supplier is trusted: stage their routine records as auto-confirm.

    A whitelisted supplier's `new` and `revision` records get reason="whitelist:
    <supplier>"; `conflict` is NEVER auto-confirmed (a changed value on an
    existing material still needs a human — that is the whole point of 冲突复核).
    """
    names = {normalize_name(s) for s in (suppliers or []) if s}
    out = []
    for x in (requests or []):
        st = x if isinstance(x, ImportStaging) else ImportStaging(x, decision="new")
        sup = getattr(st.proposal, "supplier", "") or ""
        if normalize_name(sup) in names and st.decision in ("new", "revision"):
            st.reason = f"whitelist: {sup}"
            st.status = "whitelisted"
        out.append(st)
    return out


def is_whitelisted(staging: ImportStaging, suppliers: list[str] | tuple[str, ...] | set[str]) -> bool:
    names = {normalize_name(s) for s in (suppliers or []) if s}
    return normalize_name(getattr(staging.proposal, "supplier", "") or "") in names


def decide(proposal: ImportProposal, existing: list[Material]) -> ImportStaging:
    """Classify an import against the catalogue.

    - material name not in catalogue  -> new
    - material exists, values equal   -> no-op (still needs confirm? -> revision with no change)
    - material exists, values differ  -> conflict
    """
    index = {normalize_name(m.name): m for m in existing}
    for m in existing:
        for a in m.aliases:
            index.setdefault(normalize_name(a), m)

    mat = index.get(normalize_name(proposal.name))
    if mat is None:
        return ImportStaging(proposal, decision="new")

    changed = []
    for k, v in proposal.fields.items():
        tds = mat.tds.get(k)
        if tds is None:
            # the catalogue does not have this field yet -> it is an addition,
            # not a conflict (first import of a new property)
            continue
        cur = tds.value
        if abs(float(cur) - float(v)) > 1e-9:
            changed.append(k)
    if changed:
        return ImportStaging(proposal, decision="conflict",
                             reason="differs from the catalogue on: " + ", ".join(sorted(changed)))
    return ImportStaging(proposal, decision="revision", reason="no change")


def confirm(staging: ImportStaging, *, who: str, catalog: list[Material]) -> Material:
    """Human confirmed -> write a new material or update the existing one.

    Only call this for a staging record a human has looked at. It returns the
    material, and it records who confirmed it.
    """
    if not who:
        raise ValueError("confirm() needs a human: `who` is required")
    if staging.status == "confirmed":
        raise ValueError("already confirmed")

    index = {normalize_name(m.name): m for m in catalog}
    existing = index.get(normalize_name(staging.proposal.name))

    if existing is None:
        from inkform.model.material import TdsValue

        tds = {k: TdsValue(float(v), source_page=staging.proposal.source_page,
                           audited_by=who, audited_at=_now())
               for k, v in staging.proposal.fields.items()}
        code = (staging.proposal.code or "").strip() or _suggest_code(staging.proposal.name, catalog)
        m = Material(code=code,
                     name=staging.proposal.name,
                     supplier=staging.proposal.supplier,
                     tds=tds,
                     tds_doc=staging.proposal.source_doc,
                     tds_version=staging.proposal.source_doc or "imported",
                     evidence=staging.proposal.evidence or "",
                     evidence_hash=staging.proposal.evidence_hash or "")
        catalog.append(m)
        staging.status = "confirmed"
        staging.confirmed_by = who
        return m

    # an existing material: only after a human confirmed the conflict.
    # A field the catalogue already has is updated; a field it never had is added
    # (an addition is not a conflict — see decide()).
    from inkform.model.material import TdsValue

    for k, v in staging.proposal.fields.items():
        old_tv = existing.tds.get(k)
        old_val = old_tv.value if old_tv is not None else None
        existing.tds[k] = TdsValue(float(v), source_page=staging.proposal.source_page,
                                   audited_by=who, audited_at=_now())
        # A-01: keep who changed what (value before -> after) on the material
        if old_val is not None and abs(float(old_val) - float(v)) > 1e-9:
            if not hasattr(existing, "history") or existing.history is None:
                existing.history = []
            existing.history.append({
                "field": k, "from": old_val, "to": float(v), "by": who,
                "at": _now(), "source": staging.proposal.source_doc or "",
            })
        existing.evidence = staging.proposal.evidence or existing.evidence
        existing.evidence_hash = staging.proposal.evidence_hash or existing.evidence_hash
    # A-01 / E6: 每次确认改版都 bump tds_version（可追溯「这条判定依据哪版 TDS」）
    prev_ver = existing.tds_version or "imported"
    existing.tds_version = prev_ver + "+" + (staging.proposal.source_doc or "import")
    if not hasattr(existing, "history") or existing.history is None:
        existing.history = []
    existing.history.append({
        "field": "*", "from": prev_ver, "to": existing.tds_version, "by": who,
        "at": _now(), "source": staging.proposal.source_doc or "", "kind": "tds_version",
    })
    staging.status = "confirmed"
    staging.confirmed_by = who
    return existing


def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _suggest_code(name: str, catalog: list[Material]) -> str:
    """A deterministic placeholder code; the real code comes from the factory."""
    used = {m.code for m in catalog}
    base = "MAT-" + normalize_name(name)[:12].upper()
    code = base
    n = 1
    while code in used:
        n += 1
        code = f"{base}-{n}"
    return code

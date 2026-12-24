"""Import flow: datasheet -> staging -> human confirm -> catalogue (CLI helper).

`decide` classifies (new / revision / conflict); `confirm` writes and records
who did it. Nothing reaches the catalogue without a named human.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from inkform.model.importing import ImportProposal, ImportStaging, confirm, decide
from inkform.model.material import Material


@dataclass
class ImportReport:
    staged: list[ImportStaging] = field(default_factory=list)

    def by_decision(self, d: str) -> list[ImportStaging]:
        return [s for s in self.staged if s.decision == d]


def stage_all(proposals: list[ImportProposal], catalogue: list[Material]) -> ImportReport:
    return ImportReport([decide(p, catalogue) for p in proposals])


def confirm_decision(report: ImportReport, decision: str, *, who: str,
                     catalogue: list[Material]) -> list[Material]:
    """Confirm all staged records with the given decision (new/revision/conflict).

    A conflict must be confirmed deliberately; `new` and `revision` are routine.
    """
    out: list[Material] = []
    for st in report.by_decision(decision):
        out.append(confirm(st, who=who, catalog=catalogue))
    return out


def load_materials_from_research(path: "str | Path") -> list[Material]:
    """Build the Material list from data/materials-researched.json.

    These are *researched typical values* (see the file's _sources), not a
    factory TDS — so the result is a D1 *candidate* catalogue: switching
    --maturity D1 on it means "I accept these numbers as my baseline".
    """
    import json
    from pathlib import Path

    from inkform.model.material import Material, TdsValue

    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    out = []
    for m in raw.get("materials", []):
        tds = {k: TdsValue(float(v)) for k, v in (m.get("tds") or {}).items()}
        out.append(Material(code=m["code"], name=m["name"], aliases=m.get("aliases", []),
                            tags=m.get("tags", []), category=m.get("category", ""),
                            supplier=m.get("supplier", ""), tds=tds,
                            tds_doc=str(m.get("tds_note", ""))))
    return out


def stage_and_confirm(report: ImportReport, *, who: str, catalogue: list[Material],
                      corrections=None, only: str = "all") -> list[Material]:
    """Confirm staged records, applying F-06 alias corrections first.

    If a correction maps this proposal's name to an existing material code,
    the proposal is treated as a revision of that material (not a new one).
    """
    if not who:
        raise ValueError("confirm needs a named human")
    out: list[Material] = []
    for st in report.staged:
        if only != "all" and st.decision != only:
            continue
        p = st.proposal
        if corrections is not None:
            c = corrections.look(p.name)
            if c is not None:
                hit = next((m for m in catalogue if m.code == c.code), None)
                if hit is not None and hit.name != p.name:
                    p.aliases = list(dict.fromkeys([*hit.aliases, p.name]))
                    p.name = hit.name
                    p.code = hit.code
                    st.decision = "revision"
                    st.reason = "mapped by correction"
        out.append(confirm(st, who=who, catalog=catalogue))
    return out

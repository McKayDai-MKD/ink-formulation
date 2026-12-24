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

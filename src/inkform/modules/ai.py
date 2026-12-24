"""AI collaboration layer — F-01..F-09, contract side.

**Deliberately model-free.** This module defines what an AI layer is allowed
to say and how its output is checked; it never calls a model itself. A model
is an external worker that has to produce exactly these shapes.

Rules enforced here:

* the AI's output is a *submission*, never a verdict (F-03);
* every line it proposes must resolve to a material code — otherwise it is
  marked unregistered and cannot take part in the calculation (F-02/F-04);
* every candidate carries its provenance (model, prompt version, knowledge
  snippets) so a suggestion can be replayed (F-05);
* a human's correction (name -> code) is remembered and applies next time
  (F-06);
* suggestions are versioned, never overwritten (F-09).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from inkform.model.match import Corrections, resolve_name
from inkform.model.material import Material, build_index, normalize_name


# ---------------------------------------------------------------------------
# F-01 requirement clarification
# ---------------------------------------------------------------------------


@dataclass
class RequirementDraft:
    """What the AI thinks the requirement is (a submission, not a spec)."""

    text: str = ""
    print_type: str = ""
    substrate: str = ""
    targets: dict[str, float] = field(default_factory=dict)   # {"voc_pct": 75}
    missing: list[str] = field(default_factory=list)          # questions to ask


REQUIRED_FIELDS = ("print_type", "substrate")


def clarify(requirement: str, *, print_type: str = "", substrate: str = "",
            targets: dict | None = None) -> RequirementDraft:
    """Turn a one-line requirement into a structured draft + a to-confirm list.

    It does NOT fill gaps: anything absent goes into `missing`. The workflow
    must ask a human (or the next AI turn) before the draft can be used.
    """
    draft = RequirementDraft(text=requirement, print_type=print_type,
                             substrate=substrate, targets=dict(targets or {}))
    if not print_type.strip():
        draft.missing.append("print_type: 印刷方式（凹印/柔印/…）")
    if not substrate.strip():
        draft.missing.append("substrate: 承印物（吸收性/非吸收性）")
    if not draft.targets:
        draft.missing.append("targets: 至少一个量化指标（VOC / 固含 / 成本 …）")
    return draft


# ---------------------------------------------------------------------------
# F-02 / F-04 candidate formulas
# ---------------------------------------------------------------------------


@dataclass
class ProposedLine:
    name: str                       # what the AI wrote
    parts: float
    resolved_code: str = ""         # filled by the checker, NOT by the AI
    unregistered: bool = False


@dataclass
class Candidate:
    title: str
    lines: list[ProposedLine] = field(default_factory=list)
    rationale: str = ""
    provenance: dict = field(default_factory=dict)   # F-05: model/prompt/snippets


@dataclass
class CheckedCandidate:
    candidate: Candidate
    resolved: list[dict] = field(default_factory=list)   # [{name, code, unregistered}]
    report: str = ""                                      # one line for humans


def generate_candidates(requirement: RequirementDraft, catalogue: list[Material],
                        *, model: str = "", prompt_version: str = "",
                        snippets: list[str] | None = None,
                        proposals: list[Candidate] | None = None,
                        corrections: Corrections | None = None) -> list[CheckedCandidate]:
    """Accept what a model proposed and check it (F-02 + F-04).

    `proposals` is the model's output — this function does not invent any.
    Every proposed name is resolved against the catalogue (and a human
    correction). Any line that cannot be resolved is marked `unregistered`
    and is excluded from the candidate used for calculation.
    """
    index = build_index(catalogue)
    prov = {"model": model, "prompt_version": prompt_version,
            "snippets": list(snippets or [])}
    out: list[CheckedCandidate] = []
    for c in proposals or []:
        c.provenance = {**prov, **c.provenance}
        resolved = []
        for pl in c.lines:
            mat = resolve_name(pl.name, index, corrections)
            if mat is None:
                pl.unregistered = True
                pl.resolved_code = ""
                resolved.append({"name": pl.name, "code": "", "unregistered": True})
            else:
                pl.resolved_code = mat.code
                pl.unregistered = False
                resolved.append({"name": pl.name, "code": mat.code, "unregistered": False})
        bad = [r["name"] for r in resolved if r["unregistered"]]
        report = ("all lines resolved" if not bad
                  else "unregistered lines (excluded): " + ", ".join(bad))
        out.append(CheckedCandidate(candidate=c, resolved=resolved, report=report))
    return out


def to_formula_dict(candidate: Candidate) -> dict:
    """The checked candidate -> a formula body the engine will re-validate.

    Only resolved lines enter. The result is advisory until a human (or the
    gate) sees it — the AI's own verdict is not part of this dict.
    """
    return {
        "name": candidate.title,
        "solutions": [{
            "title": candidate.title,
            "lines": [{"material_code": l.resolved_code, "parts": l.parts}
                      for l in candidate.lines if l.resolved_code],
        }],
        "advisory_only": True,
    }


# ---------------------------------------------------------------------------
# F-09 versioned suggestions
# ---------------------------------------------------------------------------


@dataclass
class SuggestionSet:
    version: int
    requirement: str
    candidates: list[dict] = field(default_factory=list)   # serialisable checked candidates
    created_at: str = ""


@dataclass
class SuggestionLog:
    versions: list[SuggestionSet] = field(default_factory=list)

    def next_version(self) -> int:
        return len(self.versions) + 1

    def add(self, requirement: str, candidates: list[dict], created_at: str = "") -> SuggestionSet:
        s = SuggestionSet(self.next_version(), requirement, candidates, created_at)
        self.versions.append(s)
        return s


# ---------------------------------------------------------------------------
# F-08 negative preference (what the AI keeps getting wrong)
# ---------------------------------------------------------------------------


@dataclass
class RejectionLog:
    """What the AI proposed and a human rejected, with the reason.

    Not "AI learns by itself": it is a recordable ledger. When a kind of
    suggestion has been rejected often enough, the next candidate is
    *suppressed* (dropped before it reaches a human), and a warning is
    available for review. So bad habits stop being repeated.
    """

    entries: list[dict] = field(default_factory=list)   # [{kind, value, reason, by}]

    def record(self, kind: str, value: str, *, reason: str = "", by: str = "") -> None:
        self.entries.append({"kind": kind, "value": value, "reason": reason, "by": by})

    def counts(self) -> dict[tuple[str, str], int]:
        c: dict[tuple[str, str], int] = {}
        for e in self.entries:
            k = (e["kind"], e["value"])
            c[k] = c.get(k, 0) + 1
        return c

    def suppressed(self, threshold: int = 2) -> set[tuple[str, str]]:
        return {k for k, n in self.counts().items() if n >= threshold}

    def filter(self, candidate: Candidate, *, threshold: int = 2) -> Candidate:
        """Drop lines whose (material name or code) has been rejected thresh times."""
        sup = self.suppressed(threshold)
        if not sup:
            return candidate
        dead = {v for (k, v) in sup if k in ("material", "name")}
        keep = [l for l in candidate.lines
                if l.name not in dead and l.resolved_code not in dead]
        return Candidate(candidate.title, keep, candidate.rationale, candidate.provenance)

    def warnings(self, threshold: int = 2) -> list[str]:
        return [f"AI 建议的 {v!r} 已被否决 {n} 次（{k}）——已抑制"
                for (k, v), n in self.counts().items() if n >= threshold]

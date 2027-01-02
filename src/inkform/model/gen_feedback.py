"""Generation-level feedback loop (G-06): a human's edit to an *AI-generated*
formula is recorded as a lesson and fed back into the next generation.

The existing G-03 feedback (model/feedback.py) is aimed at a material code or
a rule ("this TDS value is off", "this rule is too strict").  It cannot record
what happens at the *generation* layer: "for this demand, you suggested 60%
resin; the human cut it to 55%, and said the moisture resistance was too low".

This module adds that missing layer:

    propose (demand) ──► candidate formula ──► human confirms & edits
                                                        │
                                                        ▼
                                          GenerationFeedback (a *lesson*)
                                                        │
                                                        ▼
                                lessons_for(demand) ──► constrain + prioritise
                                                        the next generation

Hard rules (kept identical to the rest of the system):
  * a feedback must point at a real target (a formula id or a material/rule);
  * a lesson is *data*, never a verdict — it can only nudge generation, the
    engine still computes and decides (F-03);
  * lessons are append-only and carry who / when / the demand they came from,
    so a suggestion can always be replayed against the lessons that were
    active when it was made;
  * not a lesson: "this worked" (outcome=ok) is kept for statistics but does
    not alter generation.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# outcome: ok = confirmed as-is; adjust = human edited something; reject = thrown away
OUTCOME_OK = "ok"
OUTCOME_ADJUST = "adjust"
OUTCOME_REJECT = "reject"

# what the human changed / what the lesson is about
KIND_PART = "part"            # a line's ratio changed ("resin 60 -> 55")
KIND_METRIC = "metric"        # a property was off ("viscosity too high")
KIND_CONSTRAINT = "constraint"  # a requirement was missing ("add UV requirement")
KIND_WEIGHT = "weight"        # a priority was wrong ("cost matters more")


@dataclass
class GenerationFeedback:
    """One human correction on one generated formula."""

    feedback_id: str = ""
    formula_id: str = ""              # which formula this is about
    demand: str = ""                  # the natural-language demand that produced it
    outcome: str = OUTCOME_ADJUST     # ok | adjust | reject
    kind: str = KIND_PART             # part | metric | constraint | weight
    target: str = ""                  # material code / metric name / constraint name
    before: str = ""                  # what the system proposed
    after: str = ""                   # what the human accepted
    reason: str = ""                  # why the human changed it
    by: str = ""
    at: str = ""
    payload: dict = field(default_factory=dict)   # e.g. {"tags": ["UV"]} for constraints


@dataclass
class GenerationFeedbackLog:
    items: list[GenerationFeedback] = field(default_factory=list)
    _seq: int = 0

    def next_id(self) -> str:
        self._seq += 1
        return f"GF-{self._seq:04d}"

    def add(self, fb: GenerationFeedback) -> GenerationFeedback:
        if not fb.feedback_id:
            fb.feedback_id = self.next_id()
        self.items.append(fb)
        return fb

    def for_formula(self, formula_id: str) -> list[GenerationFeedback]:
        return [f for f in self.items if f.formula_id == formula_id]

    def lessons(self) -> list[GenerationFeedback]:
        """Only the entries that can actually change behaviour: an `adjust` or
        a `reject` with a reason. `ok` entries are kept for statistics."""
        return [f for f in self.items
                if f.outcome in (OUTCOME_ADJUST, OUTCOME_REJECT)
                and (f.reason or f.after or f.before)]

    def lessons_for(self, demand: str = "", *, limit: int = 20) -> list[GenerationFeedback]:
        """Lessons to apply to the next generation of `demand`.

        Matching: exact (or substring) demand match first, then all — the
        most recent `limit` entries. A demand-less read returns everything
        relevant (useful for a cross-demand hint like a repeated part cut).
        """
        d = (demand or "").strip()
        ls = self.lessons()
        if d:
            exact = [f for f in ls if f.demand.strip() == d]
            partial = [f for f in ls if f.demand.strip() and d in f.demand or
                       (f.demand.strip() and f.demand.strip() in d)]
        else:
            exact, partial = [], []
        merged = []
        for f in exact + partial + ls:
            if f not in merged:
                merged.append(f)
        return merged[-limit:]


# ---------------------------------------------------------------------------
# how lessons change generation  (the "feed back" half)
# ---------------------------------------------------------------------------


@dataclass
class GenerationGuidance:
    """What the next generation should do differently, derived from lessons."""

    part_limits: dict = field(default_factory=dict)   # material_code -> {"max": x, "min": y}
    metric_notes: list[str] = field(default_factory=list)
    constraint_notes: list[str] = field(default_factory=list)
    weight_notes: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    # 三类硬教训（已升级为可强制执行）：
    metric_limits: dict = field(default_factory=dict)     # metric -> {"max": x, "min": y}
    hard_constraints: list = field(default_factory=list)  # [{"target": "UV固化", "tags": ["UV"]}]
    weight_overrides: dict = field(default_factory=dict)  # metric -> {"set": x} | {"delta": d}


def guidance_from_lessons(lessons: list[GenerationFeedback]) -> GenerationGuidance:
    """Turn a list of lessons into concrete generation guidance.

    Only unambiguous, repeatable signals become hard guidance:
      * a `part` lesson where the human cut a material -> a max limit;
      * a `part` lesson where the human raised a material -> a min limit;
    Everything else becomes a note (human-readable, not enforced).
    """
    g = GenerationGuidance()
    for f in lessons:
        g.sources.append(f.feedback_id)
        if f.kind == KIND_PART and f.target:
            lim = g.part_limits.setdefault(f.target, {})
            try:
                b = float(f.before)
                a = float(f.after)
            except (TypeError, ValueError):
                b = a = None
            if a is not None and b is not None:
                if a < b:
                    lim["max"] = min(lim.get("max", a), a)
                elif a > b:
                    lim["min"] = max(lim.get("min", a), a)
            continue
        note = f"{f.target}: {f.before} -> {f.after}（{f.reason or '人工确认'}）"
        if f.kind == KIND_METRIC and f.target:
            lim = g.metric_limits.setdefault(f.target, {})
            try:
                b = float(f.before)
                a = float(f.after)
            except (TypeError, ValueError):
                b = a = None
            if a is not None and b is not None:
                if a < b:
                    lim["max"] = min(lim.get("max", a), a)
                elif a > b:
                    lim["min"] = max(lim.get("min", a), a)
            g.metric_notes.append(note)
        elif f.kind == KIND_CONSTRAINT and f.target:
            tags = (f.payload or {}).get("tags") or []
            if not any((c.get("target") if isinstance(c, dict) else c) == f.target
                       for c in g.hard_constraints):
                g.hard_constraints.append({"target": f.target, "tags": list(tags)})
            g.constraint_notes.append(note)
        elif f.kind == KIND_WEIGHT and f.target:
            ov = g.weight_overrides.setdefault(f.target, {})
            try:
                a = float(f.after)
            except (TypeError, ValueError):
                a = None
            if a is not None:
                ov["set"] = max(0.0, min(1.0, a))
            else:
                try:
                    d = float(f.after)
                except (TypeError, ValueError):
                    d = None
                if d is not None:
                    ov["delta"] = ov.get("delta", 0.0) + d
            g.weight_notes.append(note)
    return g


def apply_guidance(proposals: list[dict], guidance: GenerationGuidance) -> list[dict]:
    """Filter/annotate proposed candidates using the guidance.

    `proposals` is a list of candidate dicts shaped like
        {"title": ..., "lines": [{"name": ..., "parts": ...}, ...], ...}
    A candidate that violates a part limit is *dropped*; the returned list
    has `guidance_applied` notes so the caller can show what was enforced.
    """
    out: list[dict] = []
    for c in proposals or []:
        lines = c.get("lines", []) or []
        bad = []
        for l in lines:
            code = l.get("name", "")
            lim = guidance.part_limits.get(code)
            if not lim:
                continue
            parts = l.get("parts", 0)
            if "max" in lim and parts > lim["max"]:
                bad.append(f"{code} {parts} > {lim['max']}")
            if "min" in lim and parts < lim["min"]:
                bad.append(f"{code} {parts} < {lim['min']}")
        if bad:
            continue
        # 指标上限：候选若自带 computed（proposals 里带 properties），按它过滤
        prop = c.get("properties") or {}
        bad_m = []
        for mname, lim in (guidance.metric_limits or {}).items():
            v = prop.get(mname)
            if v is None:
                continue
            if "max" in lim and v > lim["max"]:
                bad_m.append(f"{mname} {v} > {lim['max']}")
            if "min" in lim and v < lim["min"]:
                bad_m.append(f"{mname} {v} < {lim['min']}")
        if bad_m:
            continue
        # 能力约束（UV/烘烤/电晕）：至少一个材料的 code 含该标签
        codes = [((l.get("name") or l.get("material_code") or "")).upper()
                 for l in lines]
        ok = True
        for con in (guidance.hard_constraints or []):
            if isinstance(con, str):
                tags = [con.upper()]
            else:
                tags = [t.upper() for t in (con.get("tags") or [])]
            if not tags:
                continue
            if not any(any(t in code for t in tags) for code in codes):
                ok = False
                break
        if not ok:
            continue
        cc = dict(c)
        cc["guidance_applied"] = list(guidance.sources)
        out.append(cc)
    return out

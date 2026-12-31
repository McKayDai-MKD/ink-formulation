"""Experiment / trial feedback -> the archive changes (G-03/G-04, F-07).

One direction only, but that direction is what makes the system get better:
a trial result must be written down against a *specific* material code or
rule id. A feedback without a target is rejected — that is the rule.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from inkform.model.material import TdsValue, normalize_name
from inkform.model.rule import Rule, RuleSet

# What the feedback says.
OK = "ok"
FAIL = "fail"
ADJUST = "adjust"

# What it points at.
TARGET_MATERIAL = "material"
TARGET_RULE = "rule"


@dataclass
class Feedback:
    experiment_id: str
    outcome: str                 # ok | fail | adjust
    target_kind: str             # material | rule
    target_id: str               # a material_code or a rule_id
    change: str = ""             # what should change
    detail: str = ""
    by: str = ""
    at: str = ""


@dataclass
class FeedbackLog:
    items: list[Feedback] = field(default_factory=list)

    def add(self, fb: Feedback) -> None:
        self.items.append(fb)

    def unresolved(self) -> list[Feedback]:
        return [f for f in self.items if not f.change]


def apply_feedback(fb: Feedback, materials: list, ruleset: RuleSet,
                   *, field_name: str | None = None, value: float | None = None) -> str:
    """Apply a human feedback to the archive (material TDS or rule).

    Returns a one-line description of what changed. Refuses if the target
    does not exist — a feedback must point at a real object.
    """
    if fb.target_kind == TARGET_MATERIAL:
        mat = next((m for m in materials if m.code == fb.target_id), None)
        if mat is None:
            raise ValueError(f"feedback points at an unknown material: {fb.target_id}")
        if not field_name or value is None:
            raise ValueError("material feedback needs field_name and value")
        old_tv = mat.tds.get(field_name)
        old_val = old_tv.value if old_tv is not None else None
        mat.tds[field_name] = TdsValue(float(value), audited_by=fb.by, audited_at=fb.at)
        # A-01 / E6: 反馈改档案也要写版本历史（who / from / to / source）
        if not hasattr(mat, "history") or mat.history is None:
            mat.history = []
        mat.history.append({
            "field": field_name, "from": old_val, "to": float(value),
            "by": fb.by or "", "at": fb.at or "", "source": fb.experiment_id or "",
            "kind": "feedback",
        })
        prev_ver = mat.tds_version or "imported"
        mat.tds_version = prev_ver + "+fb"
        return f"{mat.code}.{field_name} = {value}"

    if fb.target_kind == TARGET_RULE:
        rule = next((r for r in ruleset.rules if r.rule_id == fb.target_id), None)
        if rule is None:
            raise ValueError(f"feedback points at an unknown rule: {fb.target_id}")
        if not fb.change:
            raise ValueError("rule feedback needs `change`")
        # a rule change produces a new version — rules are frozen dataclasses,
        # so the caller substitutes the rule; we just say what to do
        return f"rule {rule.rule_id}: {fb.change}"

    raise ValueError(f"unknown feedback target kind: {fb.target_kind}")

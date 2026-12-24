"""Rule trial / dry run (C-04).

Before a rule is enabled it has to be tried against the real catalogue and
ruleset: it must (a) not reference a tag/material that does not exist and
(b) not make the sample formulas collide with an existing rule in an
obviously wrong way.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from inkform.model.formula import Formula
from inkform.model.material import Material
from inkform.model.rule import Rule, RuleSet, Spec
from inkform.model.rule_load import rules_from_property_rules


@dataclass
class TrialResult:
    ok: bool
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def trial_rule(rule: Rule, materials: list[Material],
               samples: list[Formula] | None = None) -> TrialResult:
    """Dry-run one rule: does it point at anything that exists?"""
    res = TrialResult(ok=True)
    tags = {t for m in materials for t in (m.tags or [])}
    codes = {m.code for m in materials}

    tokens: list[str] = []
    if rule.kind in ("mutual_exclusion", "dependency", "ratio", "quantity"):
        tokens = [rule.when, rule.then]
    for tok in tokens:
        tok = (tok or "").strip()
        if tok and tok not in tags and tok not in codes:
            res.problems.append(f"tag/code {tok!r} 不在物料库里")
    if rule.kind in ("ratio", "quantity") and rule.limit is None:
        res.problems.append("该规则需要 limit")
    if not rule.source.strip():
        res.warnings.append("没有 source —— 写入库也只是一条不投票的规则")
    if samples:
        for s in samples:
            for sol in s.solutions:
                hit = [l for l in sol.lines if l.material_code in codes]
                if not hit:
                    continue
                # run the rule alone through validate's rule machinery
                rs = RuleSet(version="trial", rules=[rule])
                from inkform.engine.validate import validate  # local import: avoid cycle

                r = validate(Formula(name=s.name, solutions=[sol]), materials,
                             ruleset=rs, data_maturity="D2")
                for f in r.findings:
                    if f.rule_id == rule.rule_id and f.severity == "blocker":
                        res.warnings.append(f"就会把 {s.name} 判成 blocker")
                        break
    res.ok = not res.problems
    return res


# ---------------------------------------------------------------------------
# C-02 / C-04: conditional rule expression parsing (a small, explicit grammar)
# ---------------------------------------------------------------------------


@dataclass
class Condition:
    lhs: str                     # a computed metric: solids_pct, voc_pct, cost_per_kg, density
    op: str                      # <= >= < > ==
    value: float
    then_metric: str = ""        # optional: another metric to compare
    then_op: str = ""
    then_value: float | None = None
    raw: str = ""


def parse_condition(expr: str) -> Condition:
    """Parse a conditional rule's `when`: e.g. 'voc_pct > 75' or 'solids_pct < 30'."""
    import re

    s = (expr or "").strip()
    m = re.match(r"^([a-z_][a-z0-9_]*)\s*(<=|>=|==|<|>)\s*(-?[0-9.]+)$", s)
    if not m:
        raise ValueError(f"cannot parse condition: {expr!r} (expected e.g. 'voc_pct > 75')")
    return Condition(lhs=m.group(1), op=m.group(2), value=float(m.group(3)), raw=s)


def eval_condition(cond: Condition, props: dict) -> bool | None:
    """True / False, or None when the metric cannot be computed (never guess)."""
    val = props.get(cond.lhs)
    if val is None:
        return None
    v = float(val)
    return {
        "<": v < cond.value, "<=": v <= cond.value,
        ">": v > cond.value, ">=": v >= cond.value, "==": v == cond.value,
    }[cond.op]

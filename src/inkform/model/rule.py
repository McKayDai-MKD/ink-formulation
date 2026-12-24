"""Spec + Rule — ARCHITECTURE.md §4.

A rule carries its source (national / enterprise / contract clause) and a
version. A finding without a source is not allowed to vote.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Spec:
    metric: str                 # e.g. "voc_g_per_l"
    min: float | None = None
    max: float | None = None
    unit: str = ""
    scope_substrate: str = ""
    scope_print_type: str = ""
    source: str = ""            # e.g. "GB 38507-2020 表1" — REQUIRED
    rule_version: str = ""


# Rule kinds (the six from the property-rule library).
RULE_KINDS = (
    "mutual_exclusion",   # two tags / materials must not co-occur
    "dependency",         # if A then B must be present
    "conditional",        # if A then a numeric condition must hold
    "ratio",              # a category's share of the formula must be within range
    "quantity",           # a tag / category's usage (share) must not exceed a limit
    "no_upper_limit",     # a line has no declared upper bound -> flag
)


@dataclass(frozen=True)
class Rule:
    rule_id: str
    kind: str                   # one of RULE_KINDS
    when: str = ""              # condition expression (tag / code / category)
    then: str = ""              # consequence / requirement
    message: str = ""
    source: str = ""            # where the rule comes from (clause) — REQUIRED to vote
    version: str = ""
    severity: str = "warning"   # warning | blocker
    limit: float | None = None  # numeric limit for ratio / quantity

    def __post_init__(self) -> None:
        if self.kind not in RULE_KINDS:
            raise ValueError(f"unknown rule kind {self.kind!r}; expected one of {RULE_KINDS}")


@dataclass
class RuleChange:
    """One rule edit: what changed and why (B-02 / C-03 style history)."""

    rule_id: str
    old: str = ""
    new: str = ""
    by: str = ""
    reason: str = ""
    at: str = ""


@dataclass
class RuleSet:
    """A versioned bundle of rules. Changing any rule produces a new version."""

    version: str = ""
    rules: list[Rule] = field(default_factory=list)

    def ids(self) -> list[str]:
        return [r.rule_id for r in self.rules]

    def voters(self) -> list[Rule]:
        """Only rules that carry a source are allowed to produce a finding."""
        return [r for r in self.rules if r.source.strip()]


@dataclass
class Finding:
    rule_id: str
    severity: str               # info | warning | blocker
    message: str
    actual: float | None = None
    limit: float | None = None
    rank: int = 0               # which (rank, pct) the finding applies to, if any
    source: str = ""            # where this finding's rule came from (clause)


@dataclass
class ValidationResult:
    verdict: str = "advisory"   # pass | warn | reject | advisory
    coverage_pct: float = 0.0
    unverified: list[dict] = field(default_factory=list)   # [{metric, reason}]
    findings: list[Finding] = field(default_factory=list)
    snapshot: dict = field(default_factory=dict)
    properties: dict = field(default_factory=dict)   # computed: solids/voc/cost..., when available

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


@dataclass(frozen=True)
class Rule:
    rule_id: str
    kind: str                   # mutual_exclusion | dependency | conditional | ratio | quantity | no_upper_limit
    when: str = ""
    then: str = ""
    message: str = ""
    source: str = ""            # where the rule comes from
    version: str = ""


@dataclass
class Finding:
    rule_id: str
    severity: str               # info | warning | blocker
    message: str
    actual: float | None = None
    limit: float | None = None


@dataclass
class ValidationResult:
    verdict: str = "advisory"   # pass | warn | reject | advisory
    coverage_pct: float = 0.0
    unverified: list[dict] = field(default_factory=list)   # [{metric, reason}]
    findings: list[Finding] = field(default_factory=list)
    snapshot: dict = field(default_factory=dict)

"""Constraints. These are the rules that get a formulation rejected — before
anybody runs a drawdown, not after.

Kept separate from the engine on purpose: the arithmetic doesn't change when a
regulation does, and regulations change constantly.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .engine import Properties
from .model import Category, Formula


@dataclass
class Limits:
    """Everything an approved formulation must satisfy."""

    voc_g_per_l: float = 420.0
    # GB 38507-2020 solvent-borne limits are lower than this; a per-project
    # value is always passed in. Defaults here are deliberately lenient.
    max_solvent_share: float = 0.65
    max_cost_per_kg: float | None = None
    min_solids_pct: float | None = None
    banned_codes: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str  # "blocker" | "warning"
    message: str
    actual: float | str | None = None
    limit: float | str | None = None


def validate(formula: Formula, props: Properties, limits: Limits) -> list[Finding]:
    """Return every failed constraint. An empty list means the formulation passes."""
    findings: list[Finding] = []

    if props.voc_g_per_l > limits.voc_g_per_l:
        findings.append(
            Finding(
                rule="voc_limit",
                severity="blocker",
                message=(
                    f"VOC {props.voc_g_per_l:.0f} g/L exceeds the limit of "
                    f"{limits.voc_g_per_l:.0f} g/L"
                ),
                actual=round(props.voc_g_per_l, 1),
                limit=limits.voc_g_per_l,
            )
        )

    solvent_share = props.category_shares.get(Category.SOLVENT.value, 0.0)
    if solvent_share > limits.max_solvent_share:
        findings.append(
            Finding(
                rule="solvent_share",
                severity="warning",
                message=(
                    f"solvent is {solvent_share * 100:.1f}% of the batch, above the "
                    f"{limits.max_solvent_share * 100:.0f}% guideline — expect poor "
                    "build and slow drying"
                ),
                actual=round(solvent_share * 100, 1),
                limit=round(limits.max_solvent_share * 100, 1),
            )
        )

    if limits.max_cost_per_kg is not None and props.cost_per_kg > limits.max_cost_per_kg:
        findings.append(
            Finding(
                rule="cost_ceiling",
                severity="blocker",
                message=(
                    f"cost {props.cost_per_kg:.2f} CNY/kg is above the ceiling of "
                    f"{limits.max_cost_per_kg:.2f}"
                ),
                actual=round(props.cost_per_kg, 2),
                limit=limits.max_cost_per_kg,
            )
        )

    if limits.min_solids_pct is not None and props.solids_pct < limits.min_solids_pct:
        findings.append(
            Finding(
                rule="min_solids",
                severity="blocker",
                message=(
                    f"solids {props.solids_pct:.1f}% below the minimum of "
                    f"{limits.min_solids_pct:.1f}% — coverage will be too thin"
                ),
                actual=round(props.solids_pct, 1),
                limit=limits.min_solids_pct,
            )
        )

    used = {ln.material.code for ln in formula.lines}
    for code in limits.banned_codes:
        if code in used:
            findings.append(
                Finding(
                    rule="banned_material",
                    severity="blocker",
                    message=f"material {code!r} is on the restricted list for this project",
                    actual=code,
                    limit="not permitted",
                )
            )

    return findings


def summarise(findings: list[Finding]) -> str:
    """A single line a human can act on."""
    blockers = [f for f in findings if f.severity == "blocker"]
    if not blockers:
        return "passes" if not findings else "passes with warnings"
    if len(blockers) == 1:
        return blockers[0].message
    return f"{len(blockers)} blocking issues, first: {blockers[0].message}"

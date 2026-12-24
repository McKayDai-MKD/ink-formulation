"""Formula — ARCHITECTURE.md §4.

Hard constraint: a formula line references a material CODE. A free-text
material name cannot enter a formula; it must first be resolved to a code
(and when it cannot, it is marked 'unregistered' and does not take part in
the calculation).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class FormulaLine:
    material_code: str
    parts: float
    unit: str = "%"
    stage: str = ""
    range_min: float | None = None
    range_max: float | None = None

    def __post_init__(self) -> None:
        if not self.material_code:
            raise ValueError("formula line needs a material_code (not a free-text name)")


@dataclass
class FormulaSolution:
    title: str
    lines: list[FormulaLine] = field(default_factory=list)

    def total_parts(self) -> float:
        return round(sum(l.parts for l in self.lines), 6)


@dataclass
class Formula:
    name: str = ""
    solutions: list[FormulaSolution] = field(default_factory=list)
    status: str = "draft"

    def codes(self) -> set[str]:
        return {l.material_code for s in self.solutions for l in s.lines}


@dataclass
class UnregisteredLine:
    """A line whose material name could not be resolved to a code.

    It is NOT part of the formula; it is reported so that coverage can be
    computed honestly instead of silently dropping it.
    """

    material_name: str
    parts: float = 0.0
    solution: str = ""

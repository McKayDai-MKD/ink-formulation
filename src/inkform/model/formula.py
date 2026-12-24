"""Formula — ARCHITECTURE.md §4.

Hard constraint: a formula line references a material CODE. A free-text
material name cannot enter a formula; it must first be resolved to a code
(and when it cannot, it is marked 'unregistered' and does not take part in
the calculation).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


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
        if self.parts is None or float(self.parts) < 0:
            raise ValueError("formula line needs a non-negative parts value")
        if self.range_min is not None and self.range_max is not None and self.range_min > self.range_max:
            raise ValueError(f"range_min {self.range_min} > range_max {self.range_max}")


@dataclass
class FormulaSolution:
    title: str
    lines: list[FormulaLine] = field(default_factory=list)

    def total_parts(self) -> float:
        return round(sum(l.parts for l in self.lines), 6)

    def normalized(self) -> "FormulaSolution":
        """Same formula rescaled so that parts sum to exactly 100."""
        total = self.total_parts()
        if total <= 0:
            return self
        return FormulaSolution(
            title=self.title,
            lines=[FormulaLine(**{**l.__dict__, "parts": round(l.parts * 100.0 / total, 6)})
                   for l in self.lines],
        )


@dataclass
class ProcessStep:
    stage: str                      # 预混 / 分散 / 研磨 / 调漆 / 过滤
    params: dict[str, Any] = field(default_factory=dict)
    note: str = ""


@dataclass
class Formula:
    name: str = ""
    solutions: list[FormulaSolution] = field(default_factory=list)
    status: str = "draft"
    process: list[ProcessStep] = field(default_factory=list)
    # optional sub-recipes (premixes): code -> FormulaSolution
    premixes: dict[str, FormulaSolution] = field(default_factory=dict)

    def codes(self) -> set[str]:
        return {l.material_code for s in self.solutions for l in s.lines}

    def expand(self) -> "Formula":
        """Inline every premix into the solutions (flattening one level)."""
        if not self.premixes:
            return self
        out = []
        for sol in self.solutions:
            lines = []
            for l in sol.lines:
                if l.material_code in self.premixes:
                    sub = self.premixes[l.material_code]
                    for s in sub.lines:
                        lines.append(FormulaLine(
                            material_code=s.material_code,
                            parts=round(l.parts * s.parts / 100.0, 6),
                            unit=l.unit, stage=l.stage or s.stage))
                else:
                    lines.append(l)
            out.append(FormulaSolution(sol.title, lines))
        return Formula(name=self.name, solutions=out, status=self.status, process=self.process)


@dataclass
class UnregisteredLine:
    """A line whose material name could not be resolved to a code.

    It is NOT part of the formula; it is reported so that coverage can be
    computed honestly instead of silently dropping it.
    """

    material_name: str
    parts: float = 0.0
    solution: str = ""


# ---------------------------------------------------------------------------
# R&D vs production view (B-03)
# ---------------------------------------------------------------------------


@dataclass
class ProductionLine:
    material_code: str
    kg: float
    kg_with_loss: float


@dataclass
class ProductionSheet:
    batch_kg: float
    loss_pct: float
    lines: list[ProductionLine] = field(default_factory=list)

    def by_code(self) -> dict[str, ProductionLine]:
        return {l.material_code: l for l in self.lines}


def to_production(solution: FormulaSolution, batch_kg: float, loss_pct: float = 0.0) -> ProductionSheet:
    """R&D view (parts, relative) -> production view (kg for a batch, with loss).

    `loss_pct` is the extra charge needed to compensate process loss: each
    line is charged `share * batch * (1 + loss_pct/100)`.
    """
    if batch_kg <= 0:
        raise ValueError("batch_kg must be > 0")
    if loss_pct < 0:
        raise ValueError("loss_pct must be >= 0")
    norm = solution.normalized()
    total = norm.total_parts() or 100.0
    factor = batch_kg * (1.0 + loss_pct / 100.0)
    lines = [
        ProductionLine(
            material_code=l.material_code,
            kg=round(l.parts / total * batch_kg, 4),
            kg_with_loss=round(l.parts / total * factor, 4),
        )
        for l in norm.lines
    ]
    return ProductionSheet(batch_kg=batch_kg, loss_pct=loss_pct, lines=lines)

"""Data model for ink formulations.

A formulation is a list of (material, parts-by-weight) lines. Everything else —
solids, VOC, density, cost — is derived, never stored. Derived values that can
disagree with their inputs are a bug waiting to happen.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Category(str, Enum):
    SOLVENT = "solvent"
    RESIN = "resin"
    PIGMENT = "pigment"
    ADDITIVE = "additive"

    @property
    def label_zh(self) -> str:
        return {
            "solvent": "溶剂",
            "resin": "树脂",
            "pigment": "颜料",
            "additive": "助剂",
        }[self.value]


@dataclass(frozen=True)
class Material:
    """One raw material.

    `solids` is the non-volatile fraction (0–1). A solvent has 0. A 50% acrylic
    resin solution has 0.5. Titanium dioxide has 1.0.

    `voc_exempt` marks materials whose volatiles are not VOC — water being the
    obvious case. Everything else that isn't solid counts as VOC.
    """

    code: str
    name: str
    name_zh: str
    category: Category
    solids: float
    density: float  # g/cm³
    price: float  # CNY per kg
    voc_exempt: bool = False

    def __post_init__(self) -> None:
        if not 0.0 <= self.solids <= 1.0:
            raise ValueError(f"{self.code}: solids must be 0..1, got {self.solids}")
        if not 0.5 <= self.density <= 6.0:
            raise ValueError(f"{self.code}: density {self.density} outside plausible range")
        if self.price < 0:
            raise ValueError(f"{self.code}: negative price")

    @property
    def volatile_fraction(self) -> float:
        """What evaporates, and therefore what counts toward VOC."""
        if self.voc_exempt:
            return 0.0
        return 1.0 - self.solids


@dataclass
class Line:
    """One line of a formulation: a material and how many parts by weight."""

    material: Material
    parts: float

    def __post_init__(self) -> None:
        if self.parts <= 0:
            raise ValueError(f"{self.material.code}: parts must be > 0")


@dataclass
class Formula:
    name: str
    lines: list[Line] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.lines:
            raise ValueError("a formulation needs at least one line")
        codes = [ln.material.code for ln in self.lines]
        dupes = {c for c in codes if codes.count(c) > 1}
        if dupes:
            raise ValueError(f"duplicate materials: {sorted(dupes)}")

    @property
    def total_parts(self) -> float:
        return sum(ln.parts for ln in self.lines)

    def shares(self) -> dict[Category, float]:
        """Weight fraction per category, summing to 1."""
        total = self.total_parts
        out: dict[Category, float] = {c: 0.0 for c in Category}
        for ln in self.lines:
            out[ln.material.category] += ln.parts / total
        return out

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "lines": [
                {"code": ln.material.code, "parts": ln.parts} for ln in self.lines
            ],
        }

    @classmethod
    def from_dict(cls, data: dict, catalogue: dict[str, Material]) -> "Formula":
        lines: list[Line] = []
        for item in data.get("lines", []):
            code = item.get("code")
            if code not in catalogue:
                raise ValueError(f"unknown material code: {code!r}")
            lines.append(Line(catalogue[code], float(item["parts"])))
        return cls(name=data.get("name", "untitled"), lines=lines)

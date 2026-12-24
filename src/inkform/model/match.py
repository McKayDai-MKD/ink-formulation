"""Name matching: resolve a free-text material name to a material code.

Used by the AI correction loop (F-06/F-07) — when a model writes
"热塑性丙烯酸树脂（60%二甲苯溶液）" and the catalogue says
"热塑性丙烯酸树脂（60% 二甲苯溶液）", normalisation alone resolves it; when
normalisation is not enough, an explicit alias/correction makes it resolve.

Also the home of the coverage helper: how much of a formula (by parts) could
actually be resolved to a known material.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from inkform.model.material import Material, normalize_name, resolve


@dataclass
class Correction:
    """A human-confirmed mapping: this name (after normalisation) is this code."""

    name: str
    code: str
    note: str = ""
    by: str = ""
    at: str = ""


@dataclass
class Corrections:
    """Alias/correction memory — what gets applied to future imports and to AI output."""

    items: list[Correction] = field(default_factory=list)

    def add(self, name: str, code: str, *, note: str = "", by: str = "", at: str = "") -> None:
        self.items.append(Correction(name=name, code=code, note=note, by=by, at=at))

    def look(self, name: str) -> Correction | None:
        key = normalize_name(name)
        for c in reversed(self.items):
            if normalize_name(c.name) == key:
                return c
        return None

    def __len__(self) -> int:
        return len(self.items)


def resolve_name(name: str, index: dict[str, Material], corrections: Corrections | None = None):
    """Name -> Material, after alias normalisation and human corrections.

    Order: catalogue alias match first; then a correction; then None.
    """
    mat = resolve(name, index)
    if mat is not None:
        return mat
    if corrections is not None:
        c = corrections.look(name)
        if c is not None:
            return index.get(c.code) or index.get(normalize_name(c.code))
    return None


def coverage(parts: dict[str, float], index: dict[str, Material],
             corrections: Corrections | None = None) -> tuple[float, list[str]]:
    """Share of the formula (by parts) that resolves to a known material.

    Returns (coverage_pct, unresolved_names).
    """
    known = 0.0
    unresolved: list[str] = []
    total = sum(parts.values())
    for name, p in parts.items():
        if resolve_name(name, index, corrections) is not None:
            known += p
        else:
            unresolved.append(name)
    if total <= 0:
        return 0.0, unresolved
    return round(known / total * 100.0, 1), unresolved

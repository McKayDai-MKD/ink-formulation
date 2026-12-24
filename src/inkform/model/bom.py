"""Formula <-> BOM mapping (B-04) and a minimal BOM record.

A formula is what the lab writes; a BOM is what purchasing/production sees:
every formula line must map to exactly one BOM line (same material code, a
declared line structure). Publishing is blocked when the BOM does not match.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from inkform.model.formula import FormulaSolution


@dataclass
class BomLine:
    material_code: str
    qty_per_unit: float = 0.0      # qty per 1 unit of finished product
    unit: str = "kg"
    note: str = ""


@dataclass
class Bom:
    product: str
    version: str = ""
    lines: list[BomLine] = field(default_factory=list)

    def codes(self) -> set[str]:
        return {l.material_code for l in self.lines}


def bom_from_solution(solution: FormulaSolution, product: str = "", version: str = "1") -> Bom:
    """Derive a BOM (1 kg finished product basis) from a formula solution."""
    norm = solution.normalized()
    return Bom(
        product=product,
        version=version,
        lines=[BomLine(material_code=l.material_code, qty_per_unit=round(l.parts / 100.0, 6))
               for l in norm.lines],
    )


def diff(solution: FormulaSolution, bom: Bom) -> list[str]:
    """Blocking items when formula and BOM disagree (B-04)."""
    out: list[str] = []
    f_codes = {l.material_code for l in solution.lines}
    b_codes = bom.codes()
    for c in sorted(f_codes - b_codes):
        out.append(f"配方里的 {c} 在 BOM 中没有对应行")
    for c in sorted(b_codes - f_codes):
        out.append(f"BOM 里的 {c} 在配方中没有对应行")
    for bl in bom.lines:
        fl = next((l for l in solution.lines if l.material_code == bl.material_code), None)
        if fl is None:
            continue
        want = round(fl.parts / (solution.total_parts() or 100.0), 6)
        if abs(want - bl.qty_per_unit) > 1e-3:
            out.append(f"{bl.material_code} 的 BOM 用量 {bl.qty_per_unit} 与配方占比 {want} 不一致")
    return out

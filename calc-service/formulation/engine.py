"""The calculation core: parts by weight in, physical properties out.

All arithmetic is done in grams and cubic centimetres. A formulation of 100
parts is treated as 100 g, which is arbitrary but keeps the numbers readable —
every output is intensive (per kg, per litre, percentage), so the batch size
cancels out.

The interesting one is VOC. It is not a weight percentage: it is grams of
volatile per litre of *liquid paint*, which is why density has to be computed
first. Two formulations with identical solvent weight fractions can differ by
150 g/L of VOC purely because one uses a heavier resin.
"""

from __future__ import annotations

from dataclasses import dataclass

from .model import Category, Formula


@dataclass(frozen=True)
class Properties:
    total_parts: float
    solids_pct: float  # non-volatile, by weight, %
    density: float  # g/cm³ of the wet paint
    voc_g_per_l: float  # grams of volatile per litre of wet paint
    voc_pct: float  # volatile, by weight, %
    cost_per_kg: float  # CNY per kg of wet paint
    cost_per_l: float  # CNY per litre
    category_shares: dict[str, float]

    def to_dict(self) -> dict:
        return {
            "total_parts": round(self.total_parts, 3),
            "solids_pct": round(self.solids_pct, 2),
            "density": round(self.density, 4),
            "voc_g_per_l": round(self.voc_g_per_l, 1),
            "voc_pct": round(self.voc_pct, 2),
            "cost_per_kg": round(self.cost_per_kg, 2),
            "cost_per_l": round(self.cost_per_l, 2),
            "category_shares_pct": {
                k: round(v * 100, 2) for k, v in self.category_shares.items()
            },
        }


def calculate(formula: Formula) -> Properties:
    """Compute every derived property of a formulation."""
    total = formula.total_parts

    # Mass of each line in grams (parts are grams).
    mass = [ln.parts for ln in formula.lines]

    solids_g = sum(ln.parts * ln.material.solids for ln in formula.lines)
    volatile_g = sum(ln.parts * ln.material.volatile_fraction for ln in formula.lines)

    # Volume: sum of mass / density. Ignores volume contraction on mixing,
    # which is real but small (<2%) for solvent-borne systems at these ratios.
    volume_cm3 = sum(ln.parts / ln.material.density for ln in formula.lines)

    cost = sum(ln.parts * ln.material.price for ln in formula.lines)

    density = total / volume_cm3 if volume_cm3 > 0 else 0.0

    return Properties(
        total_parts=total,
        solids_pct=solids_g / total * 100.0,
        density=density,
        voc_g_per_l=volatile_g / volume_cm3 * 1000.0 if volume_cm3 > 0 else 0.0,
        voc_pct=volatile_g / total * 100.0,
        cost_per_kg=cost / total,
        # cost is a weighted sum of (grams x CNY/kg), so cost/total is already
        # CNY/kg. Per litre is that times density — not divided by volume.
        cost_per_l=(cost / total) * density if total > 0 else 0.0,
        category_shares={c.value: v for c, v in formula.shares().items()},
    )


def solvent_reduction_to_target(formula: Formula, target_g_per_l: float) -> dict:
    """How much free solvent to remove to reach a VOC limit.

    Note what this function does **not** do: it does not add thinner. Adding
    solvent to a solvent-borne system *raises* VOC g/L toward the pure-solvent
    value (density x 1000), because the added volatile grows the numerator and
    the denominator at the same rate. Dilution only lowers VOC when the diluent
    is non-volatile or VOC-exempt (water).

    So the honest answer is: strip solvent, or move to a higher-solids resin.

    Solved in closed form. With `a` = non-solvent volatiles and `b` = non-solvent
    volume, VOC as a function of remaining solvent mass s is

        1000 * (a + s) / (b + s/rho_s)

    which is monotonic in s, so setting it equal to the target gives one root.
    """
    props = calculate(formula)

    free_solvent = [
        ln
        for ln in formula.lines
        if ln.material.category == Category.SOLVENT and not ln.material.voc_exempt
    ]
    solvent_mass = sum(ln.parts for ln in free_solvent)
    solvent_vol = sum(ln.parts / ln.material.density for ln in free_solvent)

    total = props.total_parts
    volatile_g = props.voc_pct / 100.0 * total
    volume_cm3 = total / props.density

    a = volatile_g - solvent_mass  # volatile mass that isn't free solvent
    b = volume_cm3 - solvent_vol  # volume that isn't free solvent

    # Floor: strip every drop of free solvent. Whatever the resin itself carries
    # stays, and that sets the lowest VOC this formulation can reach.
    floor_voc = (a / b * 1000.0) if b > 0 else 0.0

    base = {
        "current_g_per_l": round(props.voc_g_per_l, 1),
        "target_g_per_l": target_g_per_l,
        "floor_g_per_l": round(floor_voc, 1),
        "free_solvent_parts": round(solvent_mass, 2),
    }

    if props.voc_g_per_l <= target_g_per_l:
        return {**base, "needed": False, "remove_parts": 0.0,
                "note": "already within the limit"}

    if floor_voc > target_g_per_l:
        return {
            **base,
            "needed": True,
            "remove_parts": None,
            "note": (
                "unreachable by removing free solvent — even at zero free solvent "
                f"VOC stays at {floor_voc:.0f} g/L, because the resin solution itself "
                "carries volatiles. Reformulate on a higher-solids resin."
            ),
            # Linear extrapolation, crude on purpose: it tells you roughly how far
            # off you are, not what a specific resin will achieve. Most resin
            # solutions top out well below this number.
            "suggested_min_solids_pct_rough": round(
                props.solids_pct * props.voc_g_per_l / target_g_per_l, 1
            ),
        }

    rho_s = solvent_mass / solvent_vol if solvent_vol > 0 else 0.9
    t = target_g_per_l / 1000.0
    denom = 1.0 - t / rho_s
    s_target = ((t * b - a) / denom) if abs(denom) > 1e-9 else 0.0
    s_target = max(0.0, min(solvent_mass, s_target))

    solids_mass = props.solids_pct / 100.0 * total
    new_total = total - (solvent_mass - s_target)

    return {
        **base,
        "needed": True,
        "remove_parts": round(solvent_mass - s_target, 2),
        "solvent_after_parts": round(s_target, 2),
        "solids_pct_after": round(solids_mass / new_total * 100.0, 2) if new_total > 0 else 0.0,
        "note": "grams of free solvent to remove per 100 g of the original formulation",
    }

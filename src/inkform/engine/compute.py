"""Deterministic properties: solids / density / VOC / cost from TDS values.

Only what the catalogue can support. A material without the needed TDS value is
reported as 'cannot compute', never guessed.

VOC is per litre, not per kilogram: it needs density first, and density is
volume-weighted while solids / VOC / cost are mass-weighted. Below the floor a
resin's own solvent sets, the answer is 'not reachable', not a number.
"""

from __future__ import annotations

from inkform.model.material import Material


def _tds(material: Material, key: str) -> float | None:
    v = material.tds.get(key)
    return v.value if v is not None else None


def compute_properties(formula, materials_by_code: dict[str, Material]) -> dict:
    """Return a dict of computed properties + a list of what could not be computed.

    formula.lines[].parts are interpreted as mass parts (share of total).
    """
    lines = formula.solutions[0].lines if formula.solutions else []
    total_parts = sum(l.parts for l in lines)
    cannot: list[dict] = []

    if total_parts <= 0:
        return {"solids_pct": None, "density": None, "voc_g_per_l": None,
                "cost_per_kg": None, "cannot_compute": [{"metric": "*", "reason": "no parts"}]}

    solids_mass = 0.0
    mass = 0.0
    volume = 0.0
    voc_mass = 0.0
    cost = 0.0

    missing_solids = []
    missing_density = []
    missing_voc = []
    missing_price = []

    for i, l in enumerate(lines):
        mat = materials_by_code.get(l.material_code)
        if mat is None:
            cannot.append({"metric": f"line[{i}]", "reason": f"unknown material {l.material_code}"})
            continue
        w = l.parts / total_parts          # mass fraction
        mass += w

        s = _tds(mat, "solids")
        if s is None:
            missing_solids.append(mat.code)
        else:
            solids_mass += w * s

        d = _tds(mat, "density")
        if d is None:
            missing_density.append(mat.code)
        else:
            volume += w / d

        v = _tds(mat, "voc")
        if v is None:
            missing_voc.append(mat.code)
        else:
            voc_mass += w * v

        p = _tds(mat, "price")
        if p is None:
            missing_price.append(mat.code)
        else:
            cost += w * p

    out: dict = {}
    if missing_solids:
        out["solids_pct"] = None
        cannot.append({"metric": "solids_pct", "reason": "no TDS solids for " + ",".join(missing_solids)})
    else:
        out["solids_pct"] = round(solids_mass * 100.0, 2)

    if missing_density or volume <= 0:
        out["density"] = None
        cannot.append({"metric": "density", "reason": "no TDS density for " + ",".join(missing_density)})
    else:
        out["density"] = round(1.0 / volume, 4)   # mean density = total mass / total volume

    if missing_voc or missing_density or out["density"] is None:
        out["voc_g_per_l"] = None
        if missing_voc:
            cannot.append({"metric": "voc_g_per_l", "reason": "no TDS voc for " + ",".join(missing_voc)})
    else:
        # VOC mass fraction -> g per litre: (voc mass per 1 g formula) / (volume per 1 g) * 1000
        out["voc_g_per_l"] = round((voc_mass / volume) * 1000.0, 1)

    if missing_price:
        out["cost_per_kg"] = None
        cannot.append({"metric": "cost_per_kg", "reason": "no price for " + ",".join(missing_price)})
    else:
        out["cost_per_kg"] = round(cost, 2)

    # VOC as mass fraction (GB 38507-2020 uses mass %, NOT g/L)
    if missing_voc:
        out["voc_pct"] = None
    else:
        # mass-weighted share of VOC: sum(w_i * voc_i) of the whole formula
        out["voc_pct"] = round(voc_mass * 100.0, 2)

    out["cannot_compute"] = cannot
    return out


def reduce_solvent(formula, materials_by_code: dict[str, Material], target_voc_g_per_l: float):
    """How much solvent could be removed to reach a VOC target?

    Returns {"removed_fraction": x} when a solution exists, else
    {"removed_fraction": None, "floor_g_per_l": f} — the floor a resin's own
    solvent sets. Never invents a dilution that does not work.
    """
    props = compute_properties(formula, materials_by_code)
    current = props.get("voc_g_per_l")
    if current is None:
        return {"removed_fraction": None, "reason": "cannot compute VOC", "floor_g_per_l": None}
    if current <= target_voc_g_per_l:
        return {"removed_fraction": 0.0, "floor_g_per_l": current}

    # Binary search over the fraction of free (VOC-contributing) mass removed.
    lines = formula.solutions[0].lines
    total = sum(l.parts for l in lines)

    def voc_after(frac: float) -> float | None:
        """VOC when a `frac` share of the formula's free (VOC-bearing) mass is removed.

        Each line keeps (1 - frac) of its own parts: an even strip of the
        volatile part only — the non-volatile (solids) mass is untouched.
        """
        mass = 0.0
        vol = 0.0
        vm = 0.0
        for l in lines:
            mat = materials_by_code.get(l.material_code)
            if mat is None:
                return None
            d = _tds(mat, "density")
            v = _tds(mat, "voc")
            s = _tds(mat, "solids")
            if d is None or v is None or s is None:
                return None
            w_full = l.parts / total
            # keep the non-volatile part, drop `frac` of the volatile part
            w = w_full * ((1.0 - frac) * (1.0 - s) + s)
            mass += w
            vol += w / d
            vm += w * v
        if mass <= 1e-12:
            # 全挥发分被去光（例如纯溶剂配方）：没有不挥发物、也没有挥发物，VOC 就是 0。
            # 这是「无配方」的极限，不是「算不了」——floor 应报 0 而���是 cannot compute。
            return 0.0
        if vol <= 0:
            return None
        return (vm / vol) * 1000.0

    lo, hi = 0.0, 1.0
    floor = voc_after(1.0)
    if floor is None:
        return {"removed_fraction": None, "reason": "cannot compute", "floor_g_per_l": None}
    if floor > target_voc_g_per_l + 1e-9:
        return {"removed_fraction": None, "floor_g_per_l": round(floor, 1)}
    for _ in range(60):
        mid = (lo + hi) / 2
        v = voc_after(mid)
        if v is None:
            break
        if v > target_voc_g_per_l:
            lo = mid
        else:
            hi = mid
    return {"removed_fraction": round(hi, 4), "floor_g_per_l": round(floor, 1)}

"""Deterministic properties: what the TDS can support, nothing guessed."""

from inkform.engine.compute import compute_properties, reduce_solvent
from inkform.model.formula import Formula, FormulaLine, FormulaSolution
from inkform.model.material import Material, TdsValue as Tds


def _mat(code, solids=None, density=None, voc=None, price=None):
    tds = {}
    if solids is not None: tds["solids"] = Tds(solids)
    if density is not None: tds["density"] = Tds(density)
    if voc is not None: tds["voc"] = Tds(voc)
    if price is not None: tds["price"] = Tds(price)
    return Material(code=code, name=code, tds=tds)


def _f(*pairs):
    return Formula(solutions=[FormulaSolution("s", [FormulaLine(c, p) for c, p in pairs])])


def test_computes_solids_density_voc_cost_when_tds_complete():
    mats = {
        "R": _mat("R", solids=0.6, density=1.0, voc=0.4, price=20),
        "S": _mat("S", solids=0.0, density=0.88, voc=1.0, price=5),
    }
    p = compute_properties(_f(("R", 50), ("S", 50)), mats)
    # mass: 1.0; solids 0.3 -> 30%; volume .5/1.0 + .5/.88 = 1.068 -> density .9363
    assert p["solids_pct"] == 30.0
    assert p["density"] == round(1.0 / (0.5 / 1.0 + 0.5 / 0.88), 4)
    assert p["cost_per_kg"] == 12.5
    assert p["voc_g_per_l"] is not None and p["voc_g_per_l"] > 0


def test_missing_tds_is_reported_not_guessed():
    mats = {"R": _mat("R", solids=0.6)}          # no density / voc / price
    p = compute_properties(_f(("R", 100),), mats)
    assert p["solids_pct"] == 60.0
    assert p["density"] is None and p["voc_g_per_l"] is None and p["cost_per_kg"] is None
    reasons = {c["metric"] for c in p["cannot_compute"]}
    assert {"density", "voc_g_per_l", "cost_per_kg"} <= reasons


def test_reduce_solvent_says_impossible_when_below_floor():
    # pure resin at 50% solids in xylene: even stripping all free solvent,
    # the resin's own solvent keeps VOC above zero
    mats = {"R": _mat("R", solids=0.5, density=1.0, voc=0.5)}
    r = reduce_solvent(_f(("R", 100),), mats, target_voc_g_per_l=0.0)
    assert r["removed_fraction"] is None
    assert r["floor_g_per_l"] is not None and r["floor_g_per_l"] > 0


def test_reduce_solvent_finds_a_fraction_when_reachable():
    # a 60% solids resin + enough volatile solvent: stripping part of the
    # solvent can bring VOC down to a target above the resin's floor
    mats = {
        "R": _mat("R", solids=0.6, density=1.0, voc=0.4),
        "S": _mat("S", solids=0.0, density=0.88, voc=1.0),
    }
    r = reduce_solvent(_f(("R", 50), ("S", 50)), mats, target_voc_g_per_l=450.0)
    assert r["removed_fraction"] is not None and 0 < r["removed_fraction"] < 1
    # and below the floor it says impossible
    r2 = reduce_solvent(_f(("R", 50), ("S", 50)), mats, target_voc_g_per_l=120.0)
    assert r2["removed_fraction"] is None and r2["floor_g_per_l"] is not None

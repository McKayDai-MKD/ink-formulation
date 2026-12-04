"""Tests for the calculation core.

The numbers here are hand-checked against the definitions, not against the
implementation's current output — otherwise the tests only prove the code is
self-consistent, which is the one thing that doesn't need proving.
"""

from __future__ import annotations

import pytest

from formulation import (
    Category,
    Formula,
    Limits,
    Line,
    Material,
    calculate,
    solvent_reduction_to_target,
    summarise,
    validate,
)

XYL = Material("XYL", "Xylene", "二甲苯", Category.SOLVENT, 0.0, 0.864, 7.8)
ACR50 = Material(
    "ACR50", "Acrylic 50%", "丙烯酸树脂", Category.RESIN, 0.5, 1.040, 21.5
)
TIO2 = Material("TIO2", "Titanium dioxide", "钛白粉", Category.PIGMENT, 1.0, 4.100, 18.5)
WATER = Material(
    "WATER", "Water", "水", Category.SOLVENT, 0.0, 1.000, 0.5, voc_exempt=True
)


def test_pure_solvent_voc_equals_density():
    """100% solvent: VOC g/L must equal density * 1000. No calculation shortcuts."""
    f = Formula("neat solvent", [Line(XYL, 100.0)])
    p = calculate(f)
    assert p.voc_g_per_l == pytest.approx(864.0, abs=1.0)
    assert p.solids_pct == pytest.approx(0.0, abs=1e-9)
    assert p.density == pytest.approx(0.864, abs=1e-4)


def test_solids_and_volatiles_partition():
    """Solids% + volatiles% must be exactly 100 for a non-exempt system."""
    f = Formula("resin only", [Line(ACR50, 100.0)])
    p = calculate(f)
    assert p.solids_pct == pytest.approx(50.0, abs=1e-9)
    assert p.voc_pct == pytest.approx(50.0, abs=1e-9)
    assert p.solids_pct + p.voc_pct == pytest.approx(100.0, abs=1e-9)


def test_water_does_not_count_as_voc():
    """A water-borne system can be 100% volatile and still have zero VOC."""
    f = Formula("water only", [Line(WATER, 100.0)])
    p = calculate(f)
    assert p.voc_pct == pytest.approx(0.0, abs=1e-9)
    assert p.voc_g_per_l == pytest.approx(0.0, abs=1e-9)


def test_cost_is_mass_weighted():
    f = Formula("half and half", [Line(XYL, 50.0), Line(ACR50, 50.0)])
    p = calculate(f)
    assert p.cost_per_kg == pytest.approx((7.8 + 21.5) / 2, abs=1e-6)


def test_density_is_volume_weighted_not_mass_weighted():
    """Mixing 50/50 by weight gives a density *below* the arithmetic mean here,
    because the light solvent contributes more volume than the heavy resin."""
    f = Formula("half and half", [Line(XYL, 50.0), Line(ACR50, 50.0)])
    p = calculate(f)
    naive = (0.864 + 1.040) / 2
    assert p.density < naive
    expected = 100.0 / (50.0 / 0.864 + 50.0 / 1.040)
    assert p.density == pytest.approx(expected, abs=1e-6)


def test_pigment_raises_density_and_lowers_voc_per_litre():
    """Adding TiO2 at the same solvent load dilutes VOC per litre because the
    batch gets denser. This is the whole reason VOC is measured per litre."""
    base = Formula("clear", [Line(ACR50, 60.0), Line(XYL, 40.0)])
    pigmented = Formula(
        "white", [Line(ACR50, 60.0), Line(XYL, 40.0), Line(TIO2, 30.0)]
    )
    b, p = calculate(base), calculate(pigmented)
    assert p.density > b.density
    assert p.voc_g_per_l < b.voc_g_per_l


def test_validate_flags_voc_blocker():
    f = Formula("thinner heavy", [Line(ACR50, 30.0), Line(XYL, 70.0)])
    props = calculate(f)
    findings = validate(f, props, Limits(voc_g_per_l=420.0))
    rules = [x.rule for x in findings]
    assert "voc_limit" in rules
    assert any(x.severity == "blocker" for x in findings)


def test_validate_passes_a_compliant_formulation():
    f = Formula(
        "white enamel",
        [Line(ACR50, 60.0), Line(TIO2, 25.0), Line(XYL, 14.0), Line(WATER, 1.0)],
    )
    props = calculate(f)
    findings = validate(f, props, Limits(voc_g_per_l=560.0, min_solids_pct=40.0))
    assert [x for x in findings if x.severity == "blocker"] == []
    assert summarise(findings) in ("passes", "passes with warnings")


def test_banned_material_is_caught():
    f = Formula("uses xylene", [Line(ACR50, 80.0), Line(XYL, 20.0)])
    props = calculate(f)
    findings = validate(f, props, Limits(banned_codes=("XYL",)))
    assert any(x.rule == "banned_material" for x in findings)


def test_solvent_reduction_reaches_target_when_possible():
    """Removing solvent must actually land at the target when re-checked."""
    f = Formula("over limit", [Line(ACR50, 50.0), Line(XYL, 50.0)])
    result = solvent_reduction_to_target(f, 700.0)
    assert result["needed"] is True
    removed = result["remove_parts"]
    assert removed and removed > 0

    diluted = Formula("reduced", [Line(ACR50, 50.0), Line(XYL, 50.0 - removed)])
    assert calculate(diluted).voc_g_per_l == pytest.approx(700.0, abs=2.0)


def test_solvent_reduction_reports_unreachable_floor():
    """A resin that carries 50% solvent has a VOC floor; asking below it must fail
    loudly with a number, not silently return a nonsense answer."""
    f = Formula("resin bound", [Line(ACR50, 50.0), Line(XYL, 50.0)])
    result = solvent_reduction_to_target(f, 500.0)
    assert result["needed"] is True
    assert result["remove_parts"] is None
    assert result["floor_g_per_l"] == pytest.approx(520.0, abs=3.0)
    assert "higher-solids resin" in result["note"]


def test_adding_solvent_raises_voc_not_lowers():
    """Guard against the intuitive-but-wrong fix: diluting a solvent-borne system
    with more solvent pushes VOC toward the pure-solvent value, never away."""
    f = Formula("base", [Line(ACR50, 50.0), Line(XYL, 50.0)])
    more = Formula("more thinner", [Line(ACR50, 50.0), Line(XYL, 70.0)])
    assert calculate(more).voc_g_per_l > calculate(f).voc_g_per_l


def test_solvent_reduction_not_needed_when_already_compliant():
    f = Formula("compliant", [Line(ACR50, 80.0), Line(XYL, 20.0)])
    result = solvent_reduction_to_target(f, 620.0)
    assert result["needed"] is False
    assert result["remove_parts"] == 0.0


def test_duplicate_material_rejected():
    with pytest.raises(ValueError, match="duplicate"):
        Formula("dupe", [Line(XYL, 10.0), Line(XYL, 20.0)])


def test_empty_formulation_rejected():
    with pytest.raises(ValueError):
        Formula("empty", [])


def test_cost_per_litre_is_cost_per_kg_times_density():
    """Regression: cost per litre once came out 1000x too high because the
    weighted cost sum was divided by volume instead of scaled by density."""
    f = Formula("white", [Line(ACR50, 50.0), Line(TIO2, 25.0), Line(XYL, 25.0)])
    p = calculate(f)
    assert p.cost_per_l == pytest.approx(p.cost_per_kg * p.density, abs=0.01)
    # Sanity: a ~17 CNY/kg paint at ~1.2 kg/L is ~21 CNY/L, not thousands.
    assert 15 < p.cost_per_l < 30

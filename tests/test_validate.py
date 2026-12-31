"""Validation output contract + invariants (docs/ARCHITECTURE.md §3, ACCEPTANCE.md)."""

import json
import subprocess
import sys
from pathlib import Path

from inkform.engine.validate import (
    VERDICT_ADVISORY,
    VERDICT_PASS,
    validate,
)
from inkform.model.formula import Formula, FormulaLine, FormulaSolution
from inkform.model.material import Material

FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "sample.json"


def _mats():
    return [
        Material(code="ACR60", name="热塑性丙烯酸树脂（60% 二甲苯溶液）"),
        Material(code="BAC", name="醋酸丁酯"),
        Material(code="TIO2", name="金红石型钛白粉"),
    ]


def _formula(codes):
    return Formula(
        name="t",
        solutions=[
            FormulaSolution(
                title="s",
                lines=[FormulaLine(material_code=c, parts=p) for c, p in codes],
            )
        ],
    )


def test_result_contract_has_all_four_fields():
    res = validate(_formula([("ACR60", 60), ("BAC", 40)]), _mats(), data_maturity="D1")
    assert res.verdict in ("pass", "warn", "reject", "advisory")
    assert isinstance(res.coverage_pct, float)
    assert isinstance(res.unverified, list)
    assert {"input_hash", "rules_version", "engine_version", "unverified_demo"} <= set(res.snapshot)
    # E6：判定快照必须记「当时依据的 TDS 版本」（inputs.tds_versions），旧判定可回放
    assert "inputs" in res.snapshot and "tds_versions" in res.snapshot["inputs"]


def test_full_coverage_with_d1_data_is_pass():
    res = validate(_formula([("ACR60", 60), ("BAC", 40)]), _mats(), data_maturity="D1")
    assert res.coverage_pct == 100.0
    assert res.verdict == VERDICT_PASS


def test_low_coverage_downgrades_to_advisory():
    # half the formula is an unregistered material -> coverage 50% < 60%
    res = validate(
        _formula([("ACR60", 50), ("MYSTERY", 50)]),
        _mats(),
        data_maturity="D1",
        coverage_threshold=60.0,
    )
    assert res.coverage_pct == 50.0
    assert res.verdict == VERDICT_ADVISORY
    assert any(u["metric"] == "unregistered_material" for u in res.unverified)
    assert any(f.rule_id == "coverage" for f in res.findings)


def test_d0_is_watermarked_and_never_pass():
    res = validate(_formula([("ACR60", 60), ("BAC", 40)]), _mats(), data_maturity="D0")
    assert res.snapshot["unverified_demo"] is True
    assert res.verdict != VERDICT_PASS
    assert res.verdict == VERDICT_ADVISORY


def test_uncomputable_metrics_are_listed_not_passed():
    res = validate(_formula([("ACR60", 60), ("BAC", 40)]), _mats(), data_maturity="D1")
    metrics = {u["metric"] for u in res.unverified}
    assert {"viscosity", "surface_tension", "adhesion", "drying_time"} <= metrics


def test_ai_not_required_to_produce_a_verdict():
    """Invariant: the engine must not import an AI module."""
    src = (
        Path(__file__).resolve().parent.parent / "src" / "inkform" / "engine" / "validate.py"
    ).read_text(encoding="utf-8")
    for bad in ("openai", "anthropic", "dify", "llm", "prompt"):
        assert bad not in src.lower(), f"engine must not reference {bad}"


def test_cli_smoke():
    p = subprocess.run(
        [sys.executable, "-m", "inkform.cli", "validate", str(FIXTURE)],
        capture_output=True,
        text=True,
        cwd=str(FIXTURE.parent.parent),
    )
    assert p.returncode == 0, p.stderr
    out = json.loads(p.stdout)
    assert out["coverage_pct"] < 100.0
    assert out["snapshot"]["unverified_demo"] is True
    assert out["verdict"] != "pass"

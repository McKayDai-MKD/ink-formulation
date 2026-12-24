"""Validation: deterministic only.

Output is a ValidationResult with FOUR things, always:
    verdict        pass | warn | reject | advisory   (advisory = not trustworthy enough)
    coverage_pct   share of the formula the engine could actually see
    unverified     explicit list of what could NOT be verified (never default to pass)
    snapshot       input_hash + rules_version + engine_version + unverified_demo

`unverified_demo` is True whenever the data maturity is D0 (sample data):
every verdict from sample data is watermarked and must not be consumed downstream.
"""

from __future__ import annotations

import hashlib
import json

from inkform.model.formula import Formula
from inkform.model.material import Material, build_index, resolve
from inkform.model.rule import Finding, ValidationResult

ENGINE_VERSION = "0.1.0"

# Metrics the engine cannot compute yet. They are reported, not silently passed.
UNVERIFIABLE_METRICS = {
    "viscosity": "needs a measured value or a non-linear mixing model",
    "surface_tension": "needs a measured value or a model",
    "adhesion": "needs a physical test",
    "drying_time": "needs a physical test",
}

VERDICT_PASS = "pass"
VERDICT_WARN = "warn"
VERDICT_REJECT = "reject"
VERDICT_ADVISORY = "advisory"


def _input_hash(formula: Formula) -> str:
    payload = json.dumps(
        [
            [s.title, [[l.material_code, l.parts] for l in s.lines]]
            for s in formula.solutions
        ],
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def validate(
    formula: Formula,
    materials: list[Material],
    *,
    data_maturity: str = "D0",
    coverage_threshold: float = 60.0,
    rules_version: str = "",
) -> ValidationResult:
    """Validate one formula solution against the material catalogue.

    Only the first solution is checked (the engine is per-formula); a caller
    with several solutions calls this per solution.
    """
    if not formula.solutions:
        return ValidationResult(
            verdict=VERDICT_ADVISORY,
            coverage_pct=0.0,
            unverified=[{"metric": "*", "reason": "no formula solution to check"}],
            snapshot=_snapshot(formula, rules_version, data_maturity),
        )

    solution = formula.solutions[0]
    index = build_index(materials)

    known_parts = 0.0
    unknown_parts = 0.0
    unknown_names: list[str] = []

    for line in solution.lines:
        mat = index.get(line.material_code)
        if mat is None:
            mat = resolve(line.material_code, index)  # tolerate a name in tests only
        if mat is None or not mat.is_active:
            unknown_parts += line.parts
            unknown_names.append(line.material_code)
            continue
        known_parts += line.parts

    total = known_parts + unknown_parts
    coverage = round(known_parts / total * 100.0, 1) if total else 0.0

    unverified = [
        {"metric": m, "reason": r} for m, r in UNVERIFIABLE_METRICS.items()
    ]
    # Anything the engine could not see is unverified too — say so explicitly.
    if unknown_names:
        unverified.append(
            {
                "metric": "unregistered_material",
                "reason": "not in the catalogue, not counted: " + ", ".join(unknown_names),
            }
        )

    findings: list[Finding] = []
    verdict = VERDICT_PASS

    # D0: sample data -> never a pass; watermark it.
    if data_maturity == "D0":
        verdict = VERDICT_ADVISORY
        findings.append(
            Finding(
                rule_id="data_maturity",
                severity="warning",
                message="data maturity is D0 (sample data) — verdict is advisory only",
            )
        )

    # Coverage below threshold -> cannot call it a pass.
    if coverage < coverage_threshold:
        if verdict == VERDICT_PASS:
            verdict = VERDICT_ADVISORY
        findings.append(
            Finding(
                rule_id="coverage",
                severity="warning",
                message=f"coverage {coverage}% is below the threshold {coverage_threshold}%",
                actual=coverage,
                limit=coverage_threshold,
            )
        )

    return ValidationResult(
        verdict=verdict,
        coverage_pct=coverage,
        unverified=unverified,
        findings=findings,
        snapshot=_snapshot(formula, rules_version, data_maturity),
    )


def _snapshot(formula: Formula, rules_version: str, data_maturity: str) -> dict:
    return {
        "input_hash": _input_hash(formula),
        "rules_version": rules_version,
        "engine_version": ENGINE_VERSION,
        "unverified_demo": data_maturity == "D0",
    }

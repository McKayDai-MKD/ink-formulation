"""HTTP surface for the formulation calculator.

Three endpoints, all of them answering a question a formulator actually asks:

    GET  /materials     what's in the catalogue
    POST /calc-formula  what does this formulation come out to
    POST /reduce-solvent how much solvent to strip to reach a VOC target

No database. The catalogue is a JSON file, the arithmetic is in `formulation/`.
A formulator's real bottleneck is not request throughput.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from flask import Flask, jsonify, request

from formulation import (
    Category,
    Formula,
    Limits,
    Material,
    calculate,
    solvent_reduction_to_target,
    summarise,
    validate,
)

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(message)s",
)
app = Flask(__name__)
# Keep the response ordering meaningful: verdict before findings, properties in
# the order a formulator reads them. Alphabetical keys are technically valid JSON
# and worse to read.
app.json.sort_keys = False

CATALOGUE_PATH = Path(__file__).parent / "data" / "materials.json"


def load_catalogue(path: Path = CATALOGUE_PATH) -> dict[str, Material]:
    with path.open(encoding="utf-8") as fh:
        rows = json.load(fh)
    return {
        row["code"]: Material(
            code=row["code"],
            name=row["name"],
            name_zh=row["name_zh"],
            category=Category(row["category"]),
            solids=float(row["solids"]),
            density=float(row["density"]),
            price=float(row["price"]),
            voc_exempt=bool(row.get("voc_exempt", False)),
        )
        for row in rows
    }


CATALOGUE = load_catalogue()


@app.get("/health")
def health():
    return jsonify({"status": "ok", "materials": len(CATALOGUE)})


@app.get("/materials")
def materials():
    return jsonify(
        [
            {
                "code": m.code,
                "name": m.name,
                "name_zh": m.name_zh,
                "category": m.category.value,
                "solids": m.solids,
                "density": m.density,
                "price_per_kg": m.price,
                "voc_exempt": m.voc_exempt,
            }
            for m in CATALOGUE.values()
        ]
    )


def _parse_limits(payload: dict) -> Limits:
    raw = payload.get("limits") or {}
    return Limits(
        voc_g_per_l=float(raw.get("voc_g_per_l", 420.0)),
        max_solvent_share=float(raw.get("max_solvent_share", 0.65)),
        max_cost_per_kg=(
            float(raw["max_cost_per_kg"]) if raw.get("max_cost_per_kg") is not None else None
        ),
        min_solids_pct=(
            float(raw["min_solids_pct"]) if raw.get("min_solids_pct") is not None else None
        ),
        banned_codes=tuple(raw.get("banned_codes") or ()),
    )


@app.post("/calc-formula")
def calc_formula():
    payload = request.get_json(silent=True)
    if not payload:
        return jsonify({"status": "error", "message": "invalid JSON body"}), 400

    try:
        formula = Formula.from_dict(payload, CATALOGUE)
    except ValueError as exc:
        return jsonify({"status": "error", "message": str(exc)}), 422

    props = calculate(formula)
    limits = _parse_limits(payload)
    findings = validate(formula, props, limits)

    return jsonify(
        {
            "status": "ok",
            "formula": formula.name,
            "properties": props.to_dict(),
            "verdict": summarise(findings),
            "findings": [
                {
                    "rule": f.rule,
                    "severity": f.severity,
                    "message": f.message,
                    "actual": f.actual,
                    "limit": f.limit,
                }
                for f in findings
            ],
        }
    )


@app.post("/reduce-solvent")
def reduce_solvent():
    """How much free solvent to strip to hit a VOC target — and whether it's
    even possible without changing resin."""
    payload = request.get_json(silent=True)
    if not payload:
        return jsonify({"status": "error", "message": "invalid JSON body"}), 400

    try:
        formula = Formula.from_dict(payload, CATALOGUE)
        target = float(payload.get("target_voc_g_per_l", 420.0))
    except (ValueError, TypeError) as exc:
        return jsonify({"status": "error", "message": str(exc)}), 422

    return jsonify({"status": "ok", "result": solvent_reduction_to_target(formula, target)})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)

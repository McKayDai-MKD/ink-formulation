"""Tiny CLI: `inkform validate fixtures/sample.json` -> verdict, no AI involved."""

from __future__ import annotations

import argparse
import json
import sys

from inkform.engine.validate import validate
from inkform.model.formula import Formula, FormulaLine, FormulaSolution
from inkform.model.material import Material, normalize_name


def _load(path: str):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="inkform")
    sub = ap.add_subparsers(dest="cmd")
    v = sub.add_parser("validate", help="validate one formula against a catalogue")
    v.add_argument("path", help="fixture json")
    v.add_argument("--maturity", default="D0")
    args = ap.parse_args(argv)

    if args.cmd != "validate":
        ap.print_help()
        return 2

    data = _load(args.path)
    materials = [
        Material(code=m["code"], name=m["name"], aliases=m.get("aliases", []))
        for m in data.get("materials", [])
    ]
    sol = data["formula"]["solutions"][0]
    formula = Formula(
        name=data["formula"].get("name", ""),
        solutions=[
            FormulaSolution(
                title=sol.get("title", ""),
                lines=[
                    FormulaLine(material_code=l["material_code"], parts=l["parts"])
                    for l in sol.get("lines", [])
                ],
            )
        ],
    )
    res = validate(
        formula,
        materials,
        data_maturity=args.maturity,
        coverage_threshold=data.get("coverage_threshold", 60.0),
    )
    print(
        json.dumps(
            {
                "verdict": res.verdict,
                "coverage_pct": res.coverage_pct,
                "unverified": res.unverified,
                "findings": [f.__dict__ for f in res.findings],
                "snapshot": res.snapshot,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

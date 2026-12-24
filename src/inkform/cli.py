"""Tiny CLI: validate / gate / import / report — no AI involved."""

from __future__ import annotations

import argparse
import json
import sys

from inkform.engine.validate import validate
from inkform.gate.gate import decide_publish
from inkform.model.formula import Formula, FormulaLine, FormulaSolution
from inkform.model.material import Material, TdsValue
from inkform.model.rule import Rule, RuleSet


def _load(path: str):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _formula_from(data: dict) -> Formula:
    sols = data.get("formula", {}).get("solutions", [])
    return Formula(
        name=data.get("formula", {}).get("name", ""),
        solutions=[
            FormulaSolution(
                title=s.get("title", ""),
                lines=[FormulaLine(material_code=l["material_code"], parts=l["parts"]) for l in s.get("lines", [])],
            )
            for s in sols
        ],
    )


def _materials_from(data: dict) -> list[Material]:
    out = []
    for m in data.get("materials", []):
        tds = {k: TdsValue(float(v.get("value") if isinstance(v, dict) else v))
               for k, v in (m.get("tds") or {}).items()}
        out.append(Material(code=m["code"], name=m["name"], aliases=m.get("aliases", []),
                            tags=m.get("tags", []), tds=tds))
    return out


def _ruleset_from(data: dict) -> RuleSet | None:
    raw = data.get("rules")
    if not raw:
        return None
    rules = [Rule(rule_id=r["rule_id"], kind=r["kind"], when=r.get("when", ""),
                  then=r.get("then", ""), message=r.get("message", ""),
                  source=r.get("source", ""), severity=r.get("severity", "warning"),
                  limit=r.get("limit")) for r in raw]
    return RuleSet(version=str(data.get("rules_version", "")), rules=rules)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="inkform")
    sub = ap.add_subparsers(dest="cmd")
    v = sub.add_parser("validate", help="validate one formula against a catalogue")
    v.add_argument("path", help="fixture json")
    v.add_argument("--maturity", default="D0")
    v.add_argument("--json", action="store_true", help="print the full result")
    g = sub.add_parser("gate", help="would this verdict be publishable?")
    g.add_argument("--verdict", required=True)

    imp = sub.add_parser("import", help="stage datasheets (json/csv) and classify")
    imp.add_argument("path", help="datasheets json or csv")
    imp.add_argument("--confirm", metavar="WHO", default="", help="confirm new materials as this person")

    args = ap.parse_args(argv)

    if args.cmd == "import":
        from inkform.modules.import_flow import stage_all
        from inkform.modules.import_loader import load_material_imports

        ds = load_material_imports(args.path)
        rep = stage_all(ds, [])
        out = [{"name": s.proposal.name, "decision": s.decision, "reason": s.reason,
                "fields": s.proposal.fields} for s in rep.staged]
        print(json.dumps({"staged": out, "count": len(out)}, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "gate":
        d = decide_publish(args.verdict)
        print(json.dumps({"allowed": d.allowed, "reason": d.reason}, ensure_ascii=False))
        return 0 if d.allowed else 1

    if args.cmd != "validate":
        ap.print_help()
        return 2

    data = _load(args.path)
    formula = _formula_from(data)
    mats = _materials_from(data)
    rs = _ruleset_from(data)
    res = validate(formula, mats, ruleset=rs, data_maturity=args.maturity,
                   coverage_threshold=data.get("coverage_threshold", 60.0))
    out = {
        "verdict": res.verdict,
        "coverage_pct": res.coverage_pct,
        "unverified": res.unverified,
        "findings": [f.__dict__ for f in res.findings],
        "snapshot": res.snapshot,
    }
    if args.json:
        out["properties"] = res.properties
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

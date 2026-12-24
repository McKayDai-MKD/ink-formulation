"""Tiny CLI: validate / gate / import / report — no AI involved."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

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


CATALOGUE = None   # set by main() when --catalogue is given


def _load_catalogue(path: str) -> list[Material]:
    """Load a small JSON catalogue file: [{"code","name","aliases","tags","tds"}].

    A missing file means an empty catalogue (the first import creates it).
    """
    p = Path(path)
    if not p.exists():
        return []
    raw = json.loads(p.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = raw.get("materials", [])
    out: list[Material] = []
    for m in raw:
        tds = {k: TdsValue(float(v.get("value") if isinstance(v, dict) else v))
               for k, v in (m.get("tds") or {}).items()}
        out.append(Material(code=m["code"], name=m["name"], aliases=m.get("aliases", []),
                            tags=m.get("tags", []), category=m.get("category", ""),
                            tds=tds, supplier=m.get("supplier", "")))
    return out


def _save_catalogue(path: str, mats: list[Material]) -> None:
    payload = [
        {"code": m.code, "name": m.name, "aliases": m.aliases, "tags": m.tags,
         "category": m.category, "supplier": m.supplier,
         "tds": {k: v.value for k, v in m.tds.items()}}
        for m in mats
    ]
    Path(path).write_text(json.dumps({"materials": payload}, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="inkform")
    sub = ap.add_subparsers(dest="cmd")
    v = sub.add_parser("validate", help="validate one formula against a catalogue")
    v.add_argument("path", help="fixture json")
    v.add_argument("--maturity", default="D0")
    v.add_argument("--json", action="store_true", help="print the full result")
    v.add_argument("--catalogue", metavar="JSON", default="",
                   help="catalogue file to validate against (instead of the fixture's materials)")
    g = sub.add_parser("gate", help="would this verdict be publishable?")
    g.add_argument("--verdict", required=True)

    imp = sub.add_parser("import", help="stage datasheets (json/csv) and classify")
    imp.add_argument("path", help="datasheets json or csv")
    imp.add_argument("--catalogue", metavar="JSON", default="", help="catalogue file to classify against / write to")
    imp.add_argument("--confirm", metavar="WHO", default="", help="confirm the staged records as this person")
    imp.add_argument("--only", default="new", choices=["new", "revision", "conflict", "all"],
                     help="which decisions to confirm (default new)")

    args = ap.parse_args(argv)

    if args.cmd == "import":
        from inkform.modules.import_flow import confirm_decision, stage_all
        from inkform.modules.import_loader import load_material_imports

        ds = load_material_imports(args.path)
        catalogue = _load_catalogue(args.catalogue) if args.catalogue else []
        rep = stage_all(ds, catalogue)
        out = [{"name": s.proposal.name, "decision": s.decision, "reason": s.reason,
                "fields": s.proposal.fields} for s in rep.staged]
        summary = {"staged": out, "count": len(out)}

        if args.confirm:
            which = args.only
            targets = list(rep.staged) if which == "all" else rep.by_decision(which)
            if not targets:
                summary["confirmed"] = []
            else:
                done = []
                for s in targets:
                    from inkform.model.importing import confirm as _confirm
                    m = _confirm(s, who=args.confirm, catalog=catalogue)
                    done.append({"code": m.code, "name": m.name, "decision": s.decision})
                summary["confirmed"] = done
                if args.catalogue:
                    _save_catalogue(args.catalogue, catalogue)
                    summary["catalogue"] = args.catalogue

        print(json.dumps(summary, ensure_ascii=False, indent=2))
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
    mats = _load_catalogue(args.catalogue) if args.catalogue else _materials_from(data)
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

"""Tiny CLI: validate / gate / import / report — no AI involved."""

from __future__ import annotations

import argparse
import json
import os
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




def _specs_for(specs: list, ink_type: str) -> list:
    """Filter the GB 38507 rows to the declared ink type (溶剂油墨 / 水性油墨 ...)."""
    if not ink_type:
        return specs
    out = []
    for sp in specs:
        src = sp.source or ""
        if ink_type in src:
            out.append(sp)
        elif ink_type == "水性油墨" and "水性" in src:
            out.append(sp)
        elif ink_type == "溶剂油墨" and "溶剂油墨" in src:
            out.append(sp)
    return out




def _serve_mcp(args) -> int:
    """`inkform mcp-serve` — run the MCP HTTP endpoint on 127.0.0.1."""
    from inkform.api.dispatcher import State
    from inkform.mcp.http import serve

    state = State()
    if args.catalogue:
        state.materials = _load_catalogue(args.catalogue)
    elif args.research:
        from inkform.modules.import_flow import load_materials_from_research
        state.materials = load_materials_from_research(args.research)

    srv = serve(state, args.host, args.port, allow_write=args.allow_write, token=args.token)
    print(f"MCP server: http://{args.host}:{args.port}/mcp  (POST json; allow_write={args.allow_write})")
    try:
        import time
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        srv.shutdown()
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="inkform")
    sub = ap.add_subparsers(dest="cmd")
    v = sub.add_parser("validate", help="validate one formula against a catalogue")
    v.add_argument("path", help="fixture json")
    v.add_argument("--maturity", default="D0")
    v.add_argument("--json", action="store_true", help="print the full result")
    v.add_argument("--catalogue", metavar="JSON", default="",
                   help="catalogue file to validate against (instead of the fixture's materials)")
    v.add_argument("--print-type", default="", help="print type for scoped specs (e.g. 凹印油墨)")
    v.add_argument("--specs", metavar="JSON", default="",
                   help="sourced specs file (e.g. data/rules-from-gb38507.json)")
    v.add_argument("--strapi", metavar="URL", default="",
                   help="read materials/rules/specs from a Strapi (management UI) instead of files")
    g = sub.add_parser("gate", help="would this verdict be publishable?")
    g.add_argument("--verdict", required=True)

    sv = sub.add_parser("serve", help="REST over HTTP (the dispatcher behind /api/*)")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8800)
    sv.add_argument("--token", default="")
    sv.add_argument("--catalogue", default="")
    sv.add_argument("--research", default="")
    sv.add_argument("--specs", default="")
    sv.add_argument("--maturity", default="D1")
    sv.add_argument("--governance", default="G1", choices=["G0", "G1", "G2", "G3"],
                    help="G0 = nothing may be published; G1+ = publish allowed (default G1)")
    sv.add_argument("--strapi-url", default="", help="Strapi content API (async source of the catalogue)")
    sv.add_argument("--strapi-token", default="", help="Strapi API token for the async source")
    sv.add_argument("--store", default=os.environ.get("INKFORM_STORE", ""),
                    help="JSON snapshot of the formula store (loaded at start, saved after every POST)")
    sv.add_argument("--evidence-dir", default=os.environ.get("INKFORM_EVIDENCE_DIR", ""),
                    help="L-06: where original datasheets are archived (content-addressed by sha256)")
    sv.add_argument("--inbox", default=os.environ.get("INKFORM_INBOX", ""),
                    help="L-08: a folder to poll for new datasheets (imported once each by sha256)")
    sv.add_argument("--poll-interval", type=float, default=float(os.environ.get("INKFORM_POLL_INTERVAL", "60")),
                    help="L-08: seconds between inbox scans (default 60)")
    sv.add_argument("--preset-rules", metavar="JSON", default="",
                    help="预置规则文件（默认 data/rules-preset.json，若存在则加载）")

    ms = sub.add_parser("mcp-serve", help="serve the MCP HTTP endpoint (POST /mcp)")
    ms.add_argument("--host", default="127.0.0.1")
    ms.add_argument("--port", type=int, default=8799)
    ms.add_argument("--allow-write", action="store_true")
    ms.add_argument("--token", default="")
    ms.add_argument("--catalogue", default="", help="catalogue json to serve")
    ms.add_argument("--research", default="", help="materials-researched.json to serve")


    dm = sub.add_parser("demo", help="one end-to-end pass (create -> blockers -> bom -> sign -> publish -> explain)")
    dm.add_argument("--catalogue", default="data/materials-researched.json")
    dm.add_argument("--specs", default="data/rules-from-gb38507.json")
    dm.add_argument("--maturity", default="D1")
    dm.add_argument("--print-type", default="溶剂油墨凹印油墨")
    dm.add_argument("--substrate", default="非吸收性")


    impd = sub.add_parser("import-dir", help="extract+stage every file in a directory (txt/md/csv/pdf)")
    impd.add_argument("directory")
    impd.add_argument("--confirm", metavar="WHO", default="")
    impd.add_argument("--catalogue", default="")
    impd.add_argument("--evidence-dir", default="",
                      help="L-06: archive the source files here (content-addressed by sha256)")

    imp = sub.add_parser("import", help="stage datasheets (json/csv) and classify")
    imp.add_argument("path", help="datasheets json or csv")
    imp.add_argument("--catalogue", metavar="JSON", default="", help="catalogue file to classify against / write to")
    imp.add_argument("--confirm", metavar="WHO", default="", help="confirm the staged records as this person")
    imp.add_argument("--only", default="new", choices=["new", "revision", "conflict", "all"],
                     help="which decisions to confirm (default new)")
    imp.add_argument("--corrections", metavar="JSON", default="",
                     help="corrections json (F-06): name -> code, applied after confirm")

    args = ap.parse_args(argv)

    if args.cmd == "serve":
        from inkform.api.dispatcher import State
        from inkform.api.http import serve as serve_http
        from inkform.model.rule import Spec
        import json as _j
        st = State()
        if args.catalogue:
            st.materials = _load_catalogue(args.catalogue)
        elif args.research:
            from inkform.modules.import_flow import load_materials_from_research
            st.materials = load_materials_from_research(args.research)
        if args.specs:
            raw = _j.loads(Path(args.specs).read_text(encoding="utf-8"))
            st.specs = [Spec(metric=s["metric"], max=s.get("max"), min=s.get("min"),
                             unit=s.get("unit", ""), scope_print_type=s.get("scope_print_type", ""),
                             scope_substrate=s.get("scope_substrate", ""),
                             source=s.get("source", ""), rule_version=s.get("rule_version", ""))
                        for s in raw.get("specs", [])]
        # 规则库：--preset-rules 或默认 data/rules-preset.json（若存在）；记录 version
        from inkform.model.rule import Rule, RuleSet
        _preset = args.preset_rules or "data/rules-preset.json"
        if Path(_preset).exists():
            raw = _j.loads(Path(_preset).read_text(encoding="utf-8"))
            _rs = RuleSet(version=str(raw.get("rules_version", "") or "preset"), rules=[])
            for r in raw.get("rules", []):
                _rs.rules.append(Rule(
                    rule_id=r["rule_id"], kind=r.get("kind", ""), when=r.get("when", ""),
                    then=r.get("then", ""), message=r.get("message", ""),
                    source=r.get("source", ""), version=r.get("version", ""),
                    severity=r.get("severity", "warning"), limit=r.get("limit")))
            st.ruleset = _rs
            st.audit.record("system", "rules.preset", f"{len(_rs.rules)} 条（{_preset}）")
        st.maturity = args.maturity
        # 档位：D 轴来自 --maturity，G 轴来自 --governance；G1+ 才允许发布（G0 一律拦）
        from inkform.profiles.profile import Profile
        st.profile = Profile(args.maturity, args.governance, {"mod-import": True})
        st.async_source_url = (args.strapi_url or "").strip()
        st.async_source_token = (args.strapi_token or "").strip()
        st.evidence_dir = (args.evidence_dir or "").strip()
        # L-08：有 --inbox 就起一个后台轮询线程，把新文件按目录批量导入（内容哈希去重）
        if (args.inbox or "").strip():
            from inkform.modules.poller import Poller
            poller = Poller(args.inbox, interval=args.poll_interval,
                            evidence_dir=(args.evidence_dir or "").strip(), state=st)
            print(f"inkform poller: watching {args.inbox} every {args.poll_interval}s "
                  f"(seen={len(poller.seen)})", flush=True)
            poller.start()
        # 注意：store 的读取放在 serve_http 里（在 research/specs 之后），
        # 这样快照里的 materials 才会盖过文件加载的那份（导入确认过的新料不丢）。
        print(f"inkform REST: http://{args.host}:{args.port}  (materials={len(st.materials)} "
              f"specs={len(st.specs)} profile={args.maturity}/{args.governance})")
        try:
            serve_http(st, args.host, args.port, token=args.token, serve_forever=True,
                       store_path=args.store or "")
        except KeyboardInterrupt:
            pass
        return 0

    if args.cmd == "mcp-serve":
        return _serve_mcp(args)

    if args.cmd == "import-dir":
        from inkform.modules.import_flow import import_directory
        print(json.dumps(import_directory(
            args.directory, who=args.confirm, catalogue_path=args.catalogue,
            evidence_dir=args.evidence_dir or os.environ.get("INKFORM_EVIDENCE_DIR", "")),
            ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "demo":
        from inkform.modules.import_flow import run_demo
        out = run_demo(args.catalogue, args.specs, maturity=args.maturity,
                       print_type=args.print_type, substrate=args.substrate)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "import":
        from inkform.modules.import_flow import confirm_decision, stage_all
        from inkform.modules.import_loader import load_material_imports
        from pathlib import Path as _P
        from inkform.modules.extract import extract_file

        p = _P(args.path)
        if p.suffix.lower() == ".pdf":
            from inkform.modules.extract import extract_any
            ex = extract_any(str(p))
            ds = [ex.to_proposal(source_doc=p.name)]
        elif p.suffix.lower() in (".txt", ".md"):
            # a plain-text datasheet: run the model-free extractor first
            ex = extract_file(str(p))
            ds = [ex.to_proposal(source_doc=p.name)]
            for w in ex.warnings:
                print(f"extract warning: {w}", file=sys.stderr)
        else:
            ds = load_material_imports(args.path)
        catalogue = _load_catalogue(args.catalogue) if args.catalogue else []
        rep = stage_all(ds, catalogue)
        out = [{"name": s.proposal.name, "decision": s.decision, "reason": s.reason,
                "fields": s.proposal.fields} for s in rep.staged]
        summary = {"staged": out, "count": len(out)}

        if args.confirm:
            which = args.only
            targets = list(rep.staged) if which == "all" else rep.by_decision(which)
            corr = None
            if args.corrections:
                import json as _j
                raw = _j.loads(Path(args.corrections).read_text(encoding="utf-8"))
                from inkform.model.match import Corrections
                corr = Corrections(items=[])
                for it in raw.get("items", []):
                    corr.add(it["name"], it["code"], note=it.get("note", ""), by=it.get("by", ""))
            if not targets:
                summary["confirmed"] = []
            else:
                done = []
                for s in targets:
                    from inkform.model.importing import confirm as _confirm
                    p = s.proposal
                    if corr is not None:
                        c = corr.look(p.name)
                        if c is not None:
                            hit = next((x for x in catalogue if x.code == c.code), None)
                            if hit is not None:
                                p.aliases = list(dict.fromkeys([*hit.aliases, p.name]))
                                p.name, p.code = hit.name, hit.code
                                s.decision = "revision"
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

    if args.strapi:
        # Strapi is the write entry; inkform only reads it
        from inkform.modules.strapi import StrapiClient
        client = StrapiClient(args.strapi, os.environ.get("INKFORM_STRAPI_TOKEN", ""))
        mats = client.materials()
        rs = client.ruleset()
        if not args.specs:
            specs = client.specs()
            if specs:
                args._strapi_specs = specs

    specs = None
    if args.specs:
        from inkform.model.rule import Spec
        sraw = _load(args.specs).get("specs", [])
        specs = [Spec(metric=d["metric"], max=d.get("max"), min=d.get("min"),
                      unit=d.get("unit", ""), scope_print_type=d.get("scope_print_type", ""),
                      scope_substrate=d.get("scope_substrate", ""),
                      source=d.get("source", ""), rule_version=d.get("rule_version", ""))
                 for d in sraw]

    specs = _specs_for(specs, data.get("ink_type", "")) if specs else None
    if getattr(args, "_strapi_specs", None):
        specs = args._strapi_specs
    res = validate(formula, mats, ruleset=rs, specs=specs,
                   print_type=(args.print_type or data.get("ink_type", "") + data.get("print_type", "")).strip(),
                   data_maturity=args.maturity,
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

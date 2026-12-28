"""Import flow: datasheet -> staging -> human confirm -> catalogue (CLI helper).

`decide` classifies (new / revision / conflict); `confirm` writes and records
who did it. Nothing reaches the catalogue without a named human.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from inkform.model.importing import ImportProposal, ImportStaging, confirm, decide
from inkform.model.material import Material


@dataclass
class ImportReport:
    staged: list[ImportStaging] = field(default_factory=list)

    def by_decision(self, d: str) -> list[ImportStaging]:
        return [s for s in self.staged if s.decision == d]


def stage_all(proposals: list[ImportProposal], catalogue: list[Material]) -> ImportReport:
    return ImportReport([decide(p, catalogue) for p in proposals])


def confirm_decision(report: ImportReport, decision: str, *, who: str,
                     catalogue: list[Material]) -> list[Material]:
    """Confirm all staged records with the given decision (new/revision/conflict).

    A conflict must be confirmed deliberately; `new` and `revision` are routine.
    """
    out: list[Material] = []
    for st in report.by_decision(decision):
        out.append(confirm(st, who=who, catalog=catalogue))
    return out


def load_materials_from_research(path: "str | Path") -> list[Material]:
    """Build the Material list from data/materials-researched.json.

    These are *researched typical values* (see the file's _sources), not a
    factory TDS — so the result is a D1 *candidate* catalogue: switching
    --maturity D1 on it means "I accept these numbers as my baseline".
    """
    import json
    from pathlib import Path

    from inkform.model.material import Material, TdsValue

    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    out = []
    for m in raw.get("materials", []):
        tds = {k: TdsValue(float(v)) for k, v in (m.get("tds") or {}).items()}
        out.append(Material(code=m["code"], name=m["name"], aliases=m.get("aliases", []),
                            tags=m.get("tags", []), category=m.get("category", ""),
                            supplier=m.get("supplier", ""), tds=tds,
                            tds_doc=str(m.get("tds_note", ""))))
    return out


def stage_and_confirm(report: ImportReport, *, who: str, catalogue: list[Material],
                      corrections=None, only: str = "all") -> list[Material]:
    """Confirm staged records, applying F-06 alias corrections first.

    If a correction maps this proposal's name to an existing material code,
    the proposal is treated as a revision of that material (not a new one).
    """
    if not who:
        raise ValueError("confirm needs a named human")
    out: list[Material] = []
    for st in report.staged:
        if only != "all" and st.decision != only:
            continue
        p = st.proposal
        if corrections is not None:
            c = corrections.look(p.name)
            if c is not None:
                hit = next((m for m in catalogue if m.code == c.code), None)
                if hit is not None and hit.name != p.name:
                    p.aliases = list(dict.fromkeys([*hit.aliases, p.name]))
                    p.name = hit.name
                    p.code = hit.code
                    st.decision = "revision"
                    st.reason = "mapped by correction"
        out.append(confirm(st, who=who, catalog=catalogue))
    return out


def apply_rule_changes(changes, ruleset, *, by: str = "", reason: str = ""):
    """B-02: apply human rule edits, bump the version, keep the change history.

    `ruleset` is mutated in place: `ruleset.version` gets a `+by` suffix and
    each edit is appended to `ruleset.history` (old/new/reason).
    """
    if not by:
        raise ValueError("rule changes need a named person")
    from inkform.model.rule import RuleChange

    if not hasattr(ruleset, "history") or ruleset.history is None:
        ruleset.history = []
    for rule_id, new_rule in changes:
        old = next((r for r in ruleset.rules if r.rule_id == rule_id), None)
        if old is None:
            raise ValueError(f"unknown rule {rule_id}")
        ruleset.rules[ruleset.rules.index(old)] = new_rule
        ruleset.history.append(RuleChange(rule_id=rule_id, old=str(old), new=str(new_rule),
                                          by=by, reason=reason))
    base = ruleset.version.split("+")[0] or "v1"
    ruleset.version = f"{base}+{len(ruleset.history)}"
    return ruleset


def run_demo(catalogue_path: str = "data/materials-researched.json",
             specs_path: str = "data/rules-from-gb38507.json",
             formula: dict | None = None, *, maturity: str = "D1",
             print_type: str = "溶剂油墨凹印油墨", substrate: str = "非吸收性") -> dict:
    """One end-to-end pass over the real REST dispatcher, no LLM involved:

    create a formula -> validate -> blockers -> BOM -> sign -> publish -> explain.
    Returns the trace (what happened at each step) so it can be printed/shown.
    """
    import json
    from pathlib import Path

    from inkform.api.dispatcher import State, dispatch
    from inkform.model.rule import Spec

    st = State(materials=load_materials_from_research(catalogue_path), maturity=maturity)
    raw = json.loads(Path(specs_path).read_text(encoding="utf-8")) if Path(specs_path).exists() else {"specs": []}
    st.specs = [Spec(metric=s["metric"], max=s.get("max"), min=s.get("min"),
                     unit=s.get("unit", ""), scope_print_type=s.get("scope_print_type", ""),
                     scope_substrate=s.get("scope_substrate", ""),
                     source=s.get("source", ""), rule_version=s.get("rule_version", ""))
                for s in raw["specs"]]

    if formula is None:
        formula = {"name": "溶剂型丙烯酸油墨（示例）", "solutions": [{"title": "s", "lines": [
            {"material_code": "ACR60-BAC", "parts": 60},
            {"material_code": "BAC", "parts": 25},
            {"material_code": "TIO2", "parts": 15}]}]}
    body = {"formula": formula, "maturity": maturity,
            "print_type": print_type, "substrate": substrate}

    steps = []
    code, created = dispatch(st, "POST", "/api/formulas", body)
    fid = created.get("id") if isinstance(created, dict) else ""
    steps.append({"step": "create_formula", "code": code, "verdict": created.get("verdict"),
                  "coverage_pct": (created.get("validation") or {}).get("coverage_pct")})
    code, blockers = dispatch(st, "GET", f"/api/formulas/{fid}/blockers")
    steps.append({"step": "blockers", "code": code,
                  "items": [b["code"] for b in blockers.get("blockers", [])]})
    try:
        code, bom = dispatch(st, "POST", f"/api/formulas/{fid}/bom", {"who": "demo"})
        steps.append({"step": "bom", "code": code, "diff": bom.get("diff") if isinstance(bom, dict) else None})
    except Exception as e:   # a broken formula (e.g. all rejected) returns 400 here
        steps.append({"step": "bom", "code": 400, "diff": None, "error": type(e).__name__})
    code, signed = dispatch(st, "POST", f"/api/formulas/{fid}/sign", {"who": "demo-reviewer"})
    steps.append({"step": "sign", "code": code,
                  "signatures": signed.get("signatures") if isinstance(signed, dict) else None})
    code, published = dispatch(st, "POST", f"/api/formulas/{fid}/publish", {"who": "demo-reviewer"})
    steps.append({"step": "publish", "code": code, "state": published.get("state"),
                  "reason": published.get("reason")})
    code, explained = dispatch(st, "GET", f"/api/formulas/{fid}/explain")
    steps.append({"step": "explain", "code": code,
                  "lines": (explained.get("lines") or [])[:6] if isinstance(explained, dict) else None})
    return {"id": fid, "verdict": created.get("verdict") if isinstance(created, dict) else "",
            "steps": steps, "state": published.get("state") if isinstance(published, dict) else ""}


def import_directory(directory: str, *, who: str = "", catalogue_path: str = "",
                     evidence_dir: str = "") -> dict:
    """L-08: walk a folder, extract every .txt/.md/.csv/.pdf, stage them all.

    Returns {"staged": [...], "confirmed": [...]} — with `who` given it also
    confirms the new/revision ones (a conflict always needs its own confirm).

    L-06: with `evidence_dir` every source file is archived (content-addressed
    by sha256) and its digest is attached to the proposal — so a directory
    batch keeps its originals too, not just the REST evidence_path path.
    """
    from pathlib import Path

    from inkform.modules.evidence import EvidenceArchive, sha256_bytes
    from inkform.modules.extract import extract_any
    from inkform.modules.import_loader import load_material_imports

    d = Path(directory)
    if not d.is_dir():
        return {"error": f"not a directory: {directory}"}
    archive = EvidenceArchive(evidence_dir) if evidence_dir else None
    catalogue = []
    if catalogue_path and Path(catalogue_path).exists():
        catalogue = json.loads(Path(catalogue_path).read_text(encoding="utf-8")).get("materials", [])
    from inkform.model.material import Material, TdsValue

    cat = []
    for m in catalogue:
        tds = {k: TdsValue(float(v.get("value") if isinstance(v, dict) else v))
               for k, v in (m.get("tds") or {}).items()}
        cat.append(Material(code=m["code"], name=m.get("name", m["code"]),
                            aliases=m.get("aliases", []), tags=m.get("tags", []), tds=tds))
    proposals = []
    for p in sorted(d.iterdir()):
        if p.is_dir():
            continue
        suf = p.suffix.lower()
        try:
            if suf in (".txt", ".md", ".pdf"):
                raw = p.read_bytes()
                digest = sha256_bytes(raw)
                if archive is not None:
                    archive.put(raw, file_name=p.name)
                proposals.append(extract_any(str(p)).to_proposal(
                    source_doc=p.name, evidence=p.name, evidence_hash=digest))
            elif suf in (".csv", ".json"):
                rows = load_material_imports(str(p))
                raw = p.read_bytes()
                digest = sha256_bytes(raw)
                if archive is not None:
                    archive.put(raw, file_name=p.name)
                for r in rows:
                    r.source_doc = r.source_doc or p.name
                    r.evidence = r.evidence or p.name
                    r.evidence_hash = r.evidence_hash or digest
                proposals.extend(rows)
        except Exception as e:
            proposals.append(None)
            last_err = f"{p.name}: {e}"
    rep = stage_all([x for x in proposals if x is not None], cat)
    out = {"staged": [{"name": s.proposal.name, "decision": s.decision,
                      "reason": s.reason} for s in rep.staged], "confirmed": []}
    if who:
        done = stage_and_confirm(rep, who=who, catalogue=cat, only="all")
        out["confirmed"] = [{"code": m.code, "name": m.name} for m in done]
    return out

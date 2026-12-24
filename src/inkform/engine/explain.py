"""Explain / replay a verdict (E-05, I-01).

Re-run the validation from a stored snapshot so the result can be shown to
be reproducible: same inputs + same ruleset version -> same verdict.
"""

from __future__ import annotations

from inkform.engine.validate import validate as run_validate
from inkform.model.formula import Formula, FormulaLine, FormulaSolution
from inkform.model.material import TdsValue
from inkform.model.rule import Rule, RuleSet, Spec


def snapshot_inputs(validation) -> dict:
    """A compact, serialisable record of what the verdict was computed from."""
    return {
        "verdict": validation.verdict,
        "coverage_pct": validation.coverage_pct,
        "unverified": list(validation.unverified),
        "findings": [f.__dict__ for f in validation.findings],
        "snapshot": dict(validation.snapshot),
        "properties": {k: v for k, v in (validation.properties or {}).items()
                       if k in ("solids_pct", "density", "voc_pct", "voc_g_per_l", "cost_per_kg")},
    }


def explain(validation) -> list[str]:
    """Human-readable one-liners: why this verdict, which rule, which number."""
    out: list[str] = []
    out.append(f"verdict = {validation.verdict} (coverage {validation.coverage_pct}%)")
    for f in validation.findings:
        out.append(f"  [{f.severity}] {f.rule_id}: {f.message}"
                   f" (actual={f.actual}, limit={f.limit}, source={f.source})")
    for u in validation.unverified:
        out.append(f"  [unverified] {u.get('metric')}: {u.get('reason')}")
    demo = (validation.snapshot or {}).get("unverified_demo")
    if demo:
        out.append("  [watermark] unverified_demo=True —— 示例数据，结论不可信")
    return out


def replay(snapshot: dict) -> dict:
    """Replay from a snapshot's formula/materials/rules `inputs` block."""
    inp = snapshot.get("inputs") or {}
    mat_raw = inp.get("materials", [])
    materials = []
    for m in mat_raw:
        tds = {k: TdsValue(float(v.get("value") if isinstance(v, dict) else v))
               for k, v in (m.get("tds") or {}).items()}
        from inkform.model.material import Material

        materials.append(Material(code=m["code"], name=m["name"],
                                  aliases=m.get("aliases", []), tags=m.get("tags", []),
                                  tds=tds))
    f_raw = inp.get("formula", {})
    sols = []
    for s in f_raw.get("solutions", []):
        sols.append(FormulaSolution(s.get("title", ""), [
            FormulaLine(l["material_code"], l["parts"]) for l in s.get("lines", [])]))
    formula = Formula(name=f_raw.get("name", ""), solutions=sols)
    rules = RuleSet(version=inp.get("rules_version", ""),
                    rules=[Rule(**r) for r in inp.get("rules", [])])
    specs = [Spec(**s) for s in inp.get("specs", [])]
    res = run_validate(formula, materials, ruleset=rules, specs=specs,
                       print_type=inp.get("print_type", ""),
                       substrate=inp.get("substrate", ""),
                       data_maturity=inp.get("data_maturity", "D0"))
    return snapshot_inputs(res)

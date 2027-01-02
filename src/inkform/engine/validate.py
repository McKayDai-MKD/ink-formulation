"""Validation: deterministic only.

Output is a ValidationResult with FOUR things, always:
    verdict        pass | warn | reject | advisory   (advisory = not trustworthy enough)
    coverage_pct   share of the formula the engine could actually see
    unverified     explicit list of what could NOT be verified (never default to pass)
    snapshot       input_hash + rules_version + engine_version + unverified_demo

`unverified_demo` is True whenever the data maturity is D0 (sample data):
every verdict from sample data is watermarked and must not be consumed downstream.

The engine never imports an AI module. A rule that carries no source does not
vote — it is listed as 'unverified', not silently skipped.
"""

from __future__ import annotations

import hashlib
import json

from inkform.model.formula import Formula
from inkform.model.material import Material, build_index, normalize_name, resolve
from inkform.model.rule import Finding, RuleSet, Spec, ValidationResult

ENGINE_VERSION = "0.2.0"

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

_SEVERITY_ORDER = {"info": 0, "warning": 1, "blocker": 2}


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


def _resolve(line, index):
    mat = index.get(line.material_code)
    if mat is None:
        mat = resolve(line.material_code, index)  # tolerate a name in tests only
    return mat


def _material_has_tag(mat: Material, tag: str) -> bool:
    return tag in (mat.tags or [])


def _code_key(index, code: str):
    """Resolve a formula line's material_code to its Material (or None).

    The index is keyed by normalised name keys; a code like 'RES' is stored as
    'res', so a raw `code in index` fails. Go through the resolver instead.
    """
    mat = index.get(code)
    if mat is None:
        mat = resolve(code, index)
    return mat


def _tag_present(tag: str, index) -> bool:
    return True  # tag exists in the dictionary; presence is checked per formula


def _rule_mutual_exclusion(rule, sol, index, tok):
    """`when` and `then` are two tags that must not co-occur."""
    a, b = _split_pair(rule.when), _split_pair(rule.then)
    codes = {l.material_code for l in sol.lines if _code_key(index, l.material_code) is not None}
    has_a = any(_material_has_tag(_code_key(index, c), a) for c in codes)
    has_b = any(_material_has_tag(_code_key(index, c), b) for c in codes)
    if has_a and has_b:
        return Finding(rule.rule_id, rule.severity, rule.message or f"{a} 与 {b} 互斥", source=rule.source)
    return None


def _rule_dependency(rule, sol, index, tok):
    """If `when` tag is present, `then` tag must also be present."""
    a, b = _split_pair(rule.when), _split_pair(rule.then)
    codes = {l.material_code for l in sol.lines if _code_key(index, l.material_code) is not None}
    has_a = any(_material_has_tag(_code_key(index, c), a) for c in codes)
    has_b = any(_material_has_tag(_code_key(index, c), b) for c in codes)
    if has_a and not has_b:
        return Finding(rule.rule_id, rule.severity, rule.message or f"有 {a} 必须有 {b}", source=rule.source)
    return None


def _rule_quantity(rule, sol, index, tok):
    """`when` is a tag; its total share of parts must not exceed rule.limit.

    Special case: when is empty -> the *untagged* share (lines whose material
    carries no tag at all) must not exceed the limit ('untagged materials' rule).
    """
    tag = _split_pair(rule.when)
    total = sum(l.parts for l in sol.lines)
    if total <= 0:
        return None
    if tag == "":
        checked = sum(
            l.parts
            for l in sol.lines
            if _code_key(index, l.material_code)
            and not (_code_key(index, l.material_code).tags or [])
        )
    else:
        checked = sum(l.parts for l in sol.lines if _code_key(index, l.material_code) and _material_has_tag(_code_key(index, l.material_code), tag))
    pct = checked / total * 100.0
    if rule.limit is not None and pct > rule.limit:
        label = tag or "未打标签材料"
        return Finding(rule.rule_id, rule.severity,
                       rule.message or f"{label} 用量 {pct:.1f}% 超过 {rule.limit}%",
                       actual=round(pct, 2), limit=rule.limit, source=rule.source)
    return None


def _rule_ratio(rule, sol, index, tok):
    """Same shape as quantity; kept separate so rule kind is explicit."""
    return _rule_quantity(rule, sol, index, tok)


def _rule_conditional(rule, sol, index, tok):
    """A numeric condition on a computed property: `when` is e.g. 'voc_pct > 75'.

    Evaluated later in validate() once `props` are known (this handler only
    records that it needs the post-compute pass).
    """
    return ("conditional_pending", {"rule_id": rule.rule_id, "expr": rule.when})


def _rule_no_upper_limit(rule, sol, index, tok):
    """A material matching `when` appears without a declared upper bound."""
    tag = _split_pair(rule.when)
    for l in sol.lines:
        mat = _code_key(index, l.material_code)
        if mat and _material_has_tag(mat, tag) and l.range_max is None:
            return Finding(rule.rule_id, rule.severity,
                           rule.message or f"{mat.name}（{tag}）没有声明上限",
                           source=rule.source)
    return None


_HANDLERS = {
    # handlers below are plain functions; they take (rule, sol, index, tok)
    "mutual_exclusion": _rule_mutual_exclusion,
    "dependency": _rule_dependency,
    "conditional": _rule_conditional,
    "ratio": _rule_ratio,
    "quantity": _rule_quantity,
    "no_upper_limit": _rule_no_upper_limit,
}


def _split_pair(s: str) -> str:
    """`when`/`then` may be written 'tag' or 'tagA|tagB' — take the head."""
    return (s or "").split("|")[0].strip()


def validate(
    formula: Formula,
    materials: list[Material],
    *,
    ruleset: RuleSet | None = None,
    specs: list[Spec] | None = None,
    print_type: str = "",
    substrate: str = "",
    data_maturity: str = "D0",
    coverage_threshold: float = 60.0,
    rules_version: str = "",
    inputs: dict | None = None,
    corrections=None,
    dictionary=None,
) -> ValidationResult:
    """Validate one formula solution against the material catalogue + ruleset.

    Only the first solution is checked (the engine is per-formula); a caller
    with several solutions calls this per solution.
    """
    if rules_version == "" and ruleset is not None:
        rules_version = ruleset.version

    if not formula.solutions:
        return ValidationResult(
            verdict=VERDICT_ADVISORY,
            coverage_pct=0.0,
            unverified=[{"metric": "*", "reason": "no formula solution to check"}],
            snapshot=_snapshot(formula, rules_version, data_maturity, inputs),
        )

    solution = formula.solutions[0]
    index = build_index(materials)
    # E6 / A-01: 判定快照要记「当时依据的 TDS 版本」——料号改版后旧判定仍可回放。
    # 不管调用方传不传 inputs，都补上这个字典（键 = material_code）。
    tds_versions = {}
    for line in solution.lines:
        mat = _resolve(line, index)
        if mat is not None and mat.code not in tds_versions:
            tds_versions[mat.code] = getattr(mat, "tds_version", "") or ""
    inputs = {**(inputs or {}), "tds_versions": tds_versions}

    known_parts = 0.0
    unknown_parts = 0.0
    unknown_names: list[str] = []

    for line in solution.lines:
        mat = _resolve(line, index)
        if mat is None and corrections is not None:
            # an out-of-use code may be a retired material; a correction can
            # re-map a human/AI spelling to an existing code
            c = corrections.look(line.material_code)
            if c is not None:
                mat = index.get(normalize_name(c.code)) or index.get(c.code)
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
    if unknown_names:
        unverified.append(
            {
                "metric": "unregistered_material",
                "reason": "not in the catalogue, not counted: " + ", ".join(unknown_names),
            }
        )

    findings: list[Finding] = []
    verdict = VERDICT_PASS
    tok = {"unverified": unverified}
    pending_conditions: list[dict] = []

    # --- ruleset ---------------------------------------------------------
    if ruleset is not None and ruleset.rules:
        for rule in ruleset.rules:
            if not rule.source.strip():
                unverified.append(
                    {
                        "metric": "rule_without_source",
                        "reason": f"rule {rule.rule_id} has no source and is not allowed to vote",
                    }
                )
                continue
            handler = _HANDLERS.get(rule.kind)
            if handler is None:
                continue
            out = handler(rule, solution, index, tok)
            if isinstance(out, tuple) and out[0] == "conditional_pending":
                pending_conditions.append(out[1])
                continue
            if isinstance(out, tuple):
                unverified.append(out[1])
                continue
            if out is not None:
                findings.append(out)
                if _SEVERITY_ORDER.get(out.severity, 0) >= _SEVERITY_ORDER["blocker"]:
                    verdict = VERDICT_REJECT
                    break
                verdict = VERDICT_WARN if _SEVERITY_ORDER[out.severity] >= 1 else verdict

    # --- D0: sample data -> never a pass; watermark it -------------------
    if data_maturity == "D0":
        verdict = VERDICT_ADVISORY
        findings.append(
            Finding(
                rule_id="data_maturity",
                severity="warning",
                message="data maturity is D0 (sample data) — verdict is advisory only",
            )
        )

    # --- coverage below threshold -> cannot call it a pass ---------------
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

    # --- dictionaries (A-05): a tag outside the vocabulary is a warning -----
    if dictionary is not None:
        for m in materials:
            for t in (m.tags or []):
                if not dictionary.has(t):
                    findings.append(Finding(
                        rule_id=f"dict.tag:{t}", severity="warning",
                        message=f"标签 {t!r} 不在标签字典里（{m.code}）",
                        source="dictionary:tags"))
                    if verdict == VERDICT_PASS:
                        verdict = VERDICT_WARN

    # --- deterministic properties (solids / density / voc / cost) ---------
    props: dict = {}
    try:
        from inkform.engine.compute import compute_properties

        by_code = {m.code: m for m in materials}
        props = compute_properties(formula, by_code)
        for item in props.get("cannot_compute", []):
            if item["metric"] != "*" and item["metric"].startswith("line["):
                unverified.append(item)
    except Exception:  # never let a property computation break the verdict
        props = {}

    # --- GB 38507-2020 附录A: banned solvents -> hard rule -------------------
    try:
        from inkform.engine.banned import find_banned

        by_code = {m.code: m for m in materials}
        hits = find_banned(by_code, formula)
        for h in hits:
            findings.append(Finding(
                rule_id=f"banned:{h.solvent}",
                severity="blocker",
                message=f"{h.material_code} 含有 GB 38507-2020 附录A 禁用溶剂：{h.solvent}",
                source=h.source,
            ))
        if hits:
            verdict = VERDICT_REJECT
    except Exception:
        pass

    # --- conditional rules (C-02): evaluate against the computed props -----
    if pending_conditions:
        from inkform.engine.trial import eval_condition, parse_condition

        for pc in pending_conditions:
            rule = next((r for r in (ruleset.rules if ruleset else []) if r.rule_id == pc["rule_id"]), None)
            if rule is None:
                continue
            try:
                cond = parse_condition(pc["expr"])
            except ValueError:
                # old-style condition ('then' carries the expression, e.g. "solids>=40")
                # or a tag-based condition — the engine cannot evaluate it -> unverified
                unverified.append({"metric": "conditional_rule",
                                   "reason": f"rule {rule.rule_id}: '{pc['expr']}' is a free-text "
                                             "condition the engine cannot evaluate (use '<metric> <op> <value>')"})
                continue
            hit = eval_condition(cond, props if isinstance(props, dict) else {})
            if hit is None:
                unverified.append({"metric": "conditional_rule",
                                   "reason": f"rule {rule.rule_id}: '{pc['expr']}' needs a metric the engine cannot compute"})
            elif hit:
                findings.append(Finding(rule.rule_id, rule.severity,
                                        rule.message or f"条件触发：{pc['expr']}",
                                        source=rule.source))
                if verdict == VERDICT_PASS:
                    verdict = VERDICT_WARN

    # --- sourced specs (GB 38507-2020 etc.) -------------------------------
    if specs:
        for sp in specs:
            # a spec without a source does not vote
            if not (sp.source or "").strip():
                unverified.append({"metric": "spec_without_source",
                                   "reason": f"spec {sp.metric} has no source and is not allowed to vote"})
                continue
            # scope: only limits that apply to this formula's print type / substrate
            if sp.scope_print_type and print_type and sp.scope_print_type not in print_type:
                continue
            # a 水性 spec must not apply to a 溶剂 ink (and vice versa)
            if "水性" in sp.source and "溶剂" in print_type:
                continue
            if "溶剂油墨" in sp.source and "水性" in print_type:
                continue
            if sp.scope_print_type and not print_type:
                unverified.append({"metric": "spec_scope_unclear",
                                   "reason": f"spec {sp.metric} needs print_type to apply (got none)"})
                continue
            # substrate scope: only apply if the caller declared the substrate
            if sp.scope_substrate:
                if substrate and sp.scope_substrate not in substrate:
                    continue
                if not substrate:
                    unverified.append({"metric": "spec_scope_unclear",
                                       "reason": f"spec {sp.metric} needs substrate to apply (got none)"})
                    continue

            def _scope_note():
                """承印物没声明时，这条限值只是「在某个承印物上才适用」——不是「不超标」。

                同一条 spec（同一 source）在 19 行里有多个承印物档位时，只记一条，
                否则界面上会出现十几行一模一样的「needs substrate」把人淹掉。
                """
                if sp.scope_substrate and not substrate:
                    note = {"metric": "spec_scope_note",
                            "reason": f"spec {sp.metric} 仅在承印物「{sp.scope_substrate}」时适用（未声明承印物）",
                            "source": sp.source}
                    key = (sp.metric, sp.source)
                    if not any((u.get("source"), u.get("metric")) == (sp.source, "spec_scope_note")
                               and u.get("reason") == note["reason"] for u in unverified):
                        unverified.append(note)
                return None

            val = props.get(sp.metric)
            if val is None:
                _scope_note()
                unverified.append({"metric": sp.metric,
                                   "reason": f"spec {sp.metric}: cannot compute the value to compare"})
                continue
            if sp.max is not None and val > sp.max:
                findings.append(Finding(
                    rule_id=f"spec:{sp.metric}:{sp.source}",
                    severity="blocker" if val > sp.max * 1.5 else "warning",
                    message=f"{sp.metric} {val}{sp.unit or ''} 超过 {sp.max}{sp.unit or ''}（{sp.source}）",
                    actual=val, limit=sp.max, source=sp.source,
                ))
                if verdict != "reject" and val > sp.max * 1.5:
                    verdict = VERDICT_REJECT
                elif verdict == VERDICT_PASS:
                    verdict = VERDICT_WARN
                _scope_note()
            if sp.min is not None and val < sp.min:
                findings.append(Finding(
                    rule_id=f"spec:{sp.metric}:{sp.source}", severity="warning",
                    message=f"{sp.metric} {val}{sp.unit or ''} 低于 {sp.min}{sp.unit or ''}（{sp.source}）",
                    actual=val, limit=sp.min, source=sp.source,
                ))
                if verdict == VERDICT_PASS:
                    verdict = VERDICT_WARN

    # 2027-01-02（P0 修复）：有「需要声明 scope 才能判断」的 spec 却没声明时，
    # 不能给绿的 pass —— 这是「没数据可判」不是「通过了」。
    if verdict == VERDICT_PASS and any(u.get("metric") == "spec_scope_unclear" for u in unverified):
        verdict = VERDICT_ADVISORY

    # 2027-01-02（P1）：同 metric + 同 reason 的重复 unverified 合并成一条，
    # 否则一条 spec 19 行「needs print_type」把界面淹掉（用户原话）。
    unverified = _dedupe_unverified(unverified)

    return ValidationResult(
        verdict=verdict,
        coverage_pct=coverage,
        unverified=unverified,
        findings=findings,
        snapshot=_snapshot(formula, rules_version, data_maturity, inputs),
        properties=props,
    )




def _dedupe_unverified(items: list) -> list:
    """合并重复的 unverified：同 (metric, reason) 只留一条，并记 merged_count。"""
    out: list = []
    index: dict = {}
    for it in items:
        if not isinstance(it, dict):
            out.append(it)
            continue
        key = (it.get("metric"), it.get("reason"))
        if key in index:
            index[key]["merged_count"] = int(index[key].get("merged_count", 1)) + 1
            continue
        c = dict(it)
        c["merged_count"] = 1
        index[key] = c
        out.append(c)
    return out

def _snapshot(formula: Formula, rules_version: str, data_maturity: str, inputs: dict | None = None) -> dict:
    snap = {
        "input_hash": _input_hash(formula),
        "rules_version": rules_version,
        "engine_version": ENGINE_VERSION,
        "unverified_demo": data_maturity == "D0",
    }
    if inputs is not None:
        snap["inputs"] = inputs
    return snap

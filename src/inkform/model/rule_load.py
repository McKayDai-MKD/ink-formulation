"""Load the Strapi `property-rule` records into a RuleSet.

The rule library lives in the CMS (record shape in cms/seed/data/property-rule.json).
This module turns those records into the Rule objects the engine understands, so
the six rule kinds finally get read.

Which buckets map to which kind:
    MutualExclusionRules  -> mutual_exclusion   (when=tagA, then=tagB)
    DependencyRules       -> dependency         (when=trigger, then=required)
    ConditionalRules      -> conditional        (when=tag, then=required tag)
    CompatibilityRules    -> ratio              (when=base tag, then=target tag, limit)
    QuantityRules         -> quantity           (when=target tag, limit=max)
    DefaultRule           -> quantity           (when='' = untagged share, limit)
    VOCLimit/…Requirement -> not rule kinds; kept as Spec (metric limits)

A rule's source comes from the record's `source` if it has one, otherwise from
the rule id itself — a record without an explicit clause does not silently gain
`voting` power unless the caller passes a default source. Records that carry no
source field produce rules with source="" (they will be listed as unverified).
"""

from __future__ import annotations

from inkform.model.rule import Rule, RuleSet, Spec


def _tag(x) -> str:
    """`{"@tag": "快干"}` or `"快干"` -> '快干'."""
    if isinstance(x, dict):
        return str(x.get("@tag") or x.get("@print-type") or x.get("@substrate") or "")
    return str(x or "")


def _source(rec: dict, default: str = "") -> str:
    return str(rec.get("source") or rec.get("Source") or default)


def rules_from_property_rules(records: list[dict], *, default_source: str = "", version: str = "") -> RuleSet:
    """Convert Strapi `property-rule` records into a RuleSet."""
    rules: list[Rule] = []

    for rec in records:
        rid = str(rec.get("RuleID") or rec.get("rule_id") or "")
        if not rid:
            continue
        src = _source(rec, default_source)

        for r in rec.get("MutualExclusionRules") or []:
            tags = [_tag(t) for t in (r.get("conflict_tags") or []) if _tag(t)]
            if len(tags) >= 2:
                rules.append(Rule(
                    rule_id=f"{rid}:mutual:{r.get('rule_name','')}",
                    kind="mutual_exclusion", when=tags[0], then=tags[1],
                    message=str(r.get("error_message", "")),
                    source=_source(r, src), version=version,
                    severity=str(r.get("severity", "blocker")),
                ))

        for r in rec.get("DependencyRules") or []:
            trig = _tag(r.get("trigger_tag"))
            req = _tag(r.get("required_tag"))
            if trig and req:
                rules.append(Rule(
                    rule_id=f"{rid}:depend:{r.get('rule_name','')}",
                    kind="dependency", when=trig, then=req,
                    message=str(r.get("error_message", "")),
                    source=_source(r, src), version=version,
                    severity=str(r.get("severity", "warning")),
                ))

        for r in rec.get("ConditionalRules") or []:
            req_tags = [_tag(t) for t in (r.get("required_tags") or []) if _tag(t)]
            if req_tags:
                rules.append(Rule(
                    rule_id=f"{rid}:cond:{r.get('rule_name','')}",
                    kind="conditional", when=req_tags[0], then=req_tags[0],
                    message=str(r.get("error_message", "")),
                    source=_source(r, src), version=version,
                    severity=str(r.get("severity", "warning")),
                ))

        for r in rec.get("CompatibilityRules") or []:
            base = _tag(r.get("base_tag"))
            target = _tag(r.get("target_tag"))
            if base and target:
                rules.append(Rule(
                    rule_id=f"{rid}:ratio:{r.get('rule_name','')}",
                    kind="ratio", when=base, then=target,
                    message=str(r.get("error_message", "")),
                    source=_source(r, src), version=version,
                    severity=str(r.get("severity", "warning")),
                    limit=r.get("ratio_value"),
                ))

        for r in rec.get("QuantityRules") or []:
            tag = _tag(r.get("target_tag"))
            if tag:
                rules.append(Rule(
                    rule_id=f"{rid}:qty:{r.get('rule_name','')}",
                    kind="quantity", when=tag,
                    message=str(r.get("error_message", "")),
                    source=_source(r, src), version=version,
                    severity=str(r.get("severity", "warning")),
                    limit=r.get("max_value"),
                ))

        dflt = rec.get("DefaultRule") or {}
        if dflt.get("untagged_handling") == "restrict" and dflt.get("max_untagged_ratio") is not None:
            ratio = dflt.get("max_untagged_ratio")
            rules.append(Rule(
                rule_id=f"{rid}:untagged",
                kind="quantity", when="",  # empty tag = untagged share
                message=str(dflt.get("error_message", "")),
                source=_source(dflt, src), version=version,
                severity=str(dflt.get("severity", "warning")),
                limit=float(ratio) * 100.0 if ratio is not None and ratio <= 1 else ratio,
            ))

    return RuleSet(version=version, rules=rules)


def specs_from_property_rules(records: list[dict]) -> list[Spec]:
    """The numeric limit fields -> Spec (metric limits; carry a source too)."""
    out: list[Spec] = []
    for rec in records:
        rid = str(rec.get("RuleID") or "")
        src = _source(rec, "")
        voc = rec.get("VOCLimit")
        if voc is not None:
            out.append(Spec(metric="voc_g_per_l", max=float(voc), unit="g/L",
                            source=src, rule_version=rid))
    return out

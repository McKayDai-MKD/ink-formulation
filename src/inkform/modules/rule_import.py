# -*- coding: utf-8 -*-
"""P1 · 规则录入口：企标 / 合同条款 → 规则库（带 source，才投票）。

12-31 的硬伤：`/api/rules` 返回空，六类规则一条都没有——因为"没有来源的规则不投票"，
而系统里没有给用户录企标的入口。这个模块补上那条路：

    POST /api/rules/import   { "rules": [...], "source": "企标 Q/INK-002", "who": "alice", "reason": "..." }
                             → 每条规则必须有 source（顶层 source 可作默认），否则 400
                             → 成功：state.ruleset.rules 追加；审计记 rules.import

规则形状与 `/api/rules/change` 一致（rule_id / kind / when / then / message /
source / severity / limit）。这是"录入"，不是"修改"：同 id 已存在 → 400，要改走 change。
"""
from __future__ import annotations

RULE_IMPORT_ACTION = "rules.import"


class RuleImportError(ValueError):
    """录入失败的原因（400 响应里直接给人看）。"""


def normalize_rule_payload(raw: dict, *, default_source: str = "") -> dict:
    """把一条导入记录整理成 Rule 构造参数；缺 source 或 kind 不合法 → RuleImportError。"""
    if not isinstance(raw, dict):
        raise RuleImportError("每条规则必须是一个对象")
    rule_id = str(raw.get("rule_id") or "").strip()
    kind = str(raw.get("kind") or "").strip()
    if not rule_id:
        raise RuleImportError("规则缺 rule_id")
    if not kind:
        raise RuleImportError(f"规则 {rule_id} 缺 kind")
    source = str(raw.get("source") or default_source or "").strip()
    if not source:
        raise RuleImportError(
            f"规则 {rule_id} 没有来源（source）——没有来源的规则不投票，不会被录入"
        )
    out = {
        "rule_id": rule_id,
        "kind": kind,
        "when": str(raw.get("when") or ""),
        "then": str(raw.get("then") or ""),
        "message": str(raw.get("message") or ""),
        "source": source,
        "severity": str(raw.get("severity") or "warning"),
        "version": str(raw.get("version") or ""),
    }
    limit = raw.get("limit")
    if limit is not None:
        try:
            out["limit"] = float(limit)
        except (TypeError, ValueError):
            raise RuleImportError(f"规则 {rule_id} 的 limit 不是数字: {limit!r}")
    return out


def import_rules(state, raw_rules: list, *, source: str = "", who: str = "",
                 reason: str = "") -> tuple[int, dict]:
    """把一批规则录进 state.ruleset。返回 (http_code, payload)。

    - 没有 who（具名的人）→ 400（电子记录最低要求）
    - 任何一条没有 source → 400（整批拒绝，不做部分成功——避免半套规则进来）
    - rule_id 与已有冲突 → 400
    """
    from inkform.model.rule import Rule

    if not who:
        return 400, {"ok": False, "reason": "rule import needs a named person (who)"}
    if not isinstance(raw_rules, list) or not raw_rules:
        return 400, {"ok": False, "reason": "rules must be a non-empty list"}

    prepared: list[Rule] = []
    existing = {r.rule_id for r in state.ruleset.rules}
    seen: set[str] = set()
    for raw in raw_rules:
        try:
            params = normalize_rule_payload(raw, default_source=source)
            rule = Rule(**params)
        except (RuleImportError, TypeError, ValueError) as e:
            return 400, {"ok": False, "reason": str(e)}
        if rule.rule_id in existing or rule.rule_id in seen:
            return 400, {"ok": False, "reason": f"rule id 已存在: {rule.rule_id}"}
        seen.add(rule.rule_id)
        prepared.append(rule)

    state.ruleset.rules.extend(prepared)
    state.ruleset.version = (state.ruleset.version or "v1") + f"+{len(prepared)}"
    state.audit.record(who, RULE_IMPORT_ACTION,
                       f"{len(prepared)} 条规则（source={source or '各条自带'}）"
                       + (f"; {reason}" if reason else ""))
    return 200, {
        "ok": True,
        "imported": len(prepared),
        "version": state.ruleset.version,
        "ids": [r.rule_id for r in prepared],
    }

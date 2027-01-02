# -*- coding: utf-8 -*-
"""L2 契约：P1 规则录入口（企标 / 合同条款 → 规则库，必须带 source）。

12-31 硬伤：`/api/rules` 是空的。这里守「录进来的规则能真的投票、没来源的直接被拒」。
"""
from __future__ import annotations

from tests.conftest import make_formula


def test_rule_import_with_source_is_stored_and_votes(client):
    """带 source 录入 → 存进 /api/rules → 校验时真的生效。"""
    code, body = client.post("/api/rules/import", {
        "source": "企标 Q/TEST-001",
        "who": "alice",
        "reason": "契约测试",
        "rules": [{
            "rule_id": "Q-1", "kind": "quantity", "when": "溶剂",
            "limit": 20, "message": "溶剂不得超过 20%", "severity": "blocker",
        }],
    })
    assert code == 200, f"带 source 的规则录入失败: {code} {body}"
    assert body.get("imported") == 1

    # /api/rules 现在非空
    code, rules = client.get("/api/rules")
    assert code == 200
    assert any(r.get("rule_id") == "Q-1" for r in rules.get("data", [])), rules

    # 校验：配方溶剂 35% > 20% 限 → 应被这条规则拦（reject）
    code, created = client.post("/api/formulas", make_formula("规则生效测试"))
    assert code == 200, created
    assert created.get("verdict") == "reject", f"规则没投票: {created.get('verdict')}"


def test_rule_import_without_source_is_rejected(client):
    """没有 source 的规则 → 400，整批不入库。"""
    code, body = client.post("/api/rules/import", {
        "who": "alice", "rules": [{"rule_id": "Q-2", "kind": "quantity",
                                   "when": "溶剂", "limit": 50}],
    })
    assert code == 400, f"没 source 竟然入库: {code} {body}"
    assert "source" in str(body.get("reason", "")).lower()
    code, rules = client.get("/api/rules")
    assert not any(r.get("rule_id") == "Q-2" for r in rules.get("data", []))


def test_rule_import_needs_a_named_person(client):
    code, body = client.post("/api/rules/import", {
        "source": "企标 Q/TEST-002",
        "rules": [{"rule_id": "Q-3", "kind": "quantity", "when": "溶剂", "limit": 50}],
    })
    assert code == 400, f"匿名录规则竟然成功: {code} {body}"


def test_rule_import_rejects_duplicate_ids(client):
    payload = {
        "source": "企标 Q/TEST-003", "who": "alice",
        "rules": [{"rule_id": "Q-4", "kind": "quantity", "when": "溶剂", "limit": 50}],
    }
    code, _ = client.post("/api/rules/import", payload)
    assert code == 200
    code, body = client.post("/api/rules/import", payload)
    assert code == 400, f"重复 id 竟然入库: {code} {body}"


def test_rule_import_rejects_bad_kind(client):
    code, body = client.post("/api/rules/import", {
        "source": "企标 Q/TEST-004", "who": "alice",
        "rules": [{"rule_id": "Q-5", "kind": "nonsense", "when": "溶剂", "limit": 50}],
    })
    assert code == 400, f"非法 kind 竟然入库: {code} {body}"


# --- 2027-01-02：删规则（要具名 + 理由 + 审计） ------------------------------
def test_rule_delete_needs_who_and_reason(client):
    code, body = client.post("/api/rules/import", {
        "source": "企标 T", "who": "alice",
        "rules": [{"rule_id": "TD-1", "kind": "quantity", "when": "溶剂",
                   "limit": 50, "message": "x", "severity": "warning"}]})
    assert code == 200, body
    code, b = client.post("/api/rules/delete", {"rule_id": "TD-1", "who": "", "reason": "r"})
    assert code == 400, b
    code, b = client.post("/api/rules/delete", {"rule_id": "TD-1", "who": "alice", "reason": ""})
    assert code == 400, b
    code, b = client.post("/api/rules/delete", {"rule_id": "TD-1", "who": "alice", "reason": "重复"})
    assert code == 200 and b.get("deleted") == "TD-1", b
    # 删完不在列表里
    code, rs = client.get("/api/rules")
    assert not any(r.get("rule_id") == "TD-1" for r in rs.get("data", [])), rs
    # 再删 404
    code, b = client.post("/api/rules/delete", {"rule_id": "TD-1", "who": "alice", "reason": "x"})
    assert code == 404, b

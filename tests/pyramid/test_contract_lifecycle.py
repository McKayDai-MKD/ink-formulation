# -*- coding: utf-8 -*-
"""L2 契约：P2 生命周期（freeze / withdraw / revise / rollback）。

12-31 缺口：状态机七态里 frozen/retired 是死状态——没有接口能走到。
这里守「每个迁移都有接口、都要具名+理由、都进审计、非法迁移 409」。
"""
from __future__ import annotations

from tests.conftest import make_formula


def _hello(client):
    """建一个 pass 配方并发布，返回 (fid, client_reviewer)。"""
    code, body = client.post("/api/formulas", make_formula("生命周��测试"))
    assert code == 200, body
    fid = body.get("id") or body.get("data", {}).get("id") or "F-0001"
    code, pub = client.post(f"/api/formulas/{fid}/publish", {"who": "boss"})
    assert code == 200, pub
    return fid


def test_freeze_then_withdraw(client):
    """published → frozen → retired 全链路可走。"""
    fid = _hello(client)
    code, b = client.post(f"/api/formulas/{fid}/freeze", {"who": "alice"})
    assert code == 200 and b.get("state") == "frozen", b

    code, b = client.post(f"/api/formulas/{fid}/withdraw",
                          {"who": "alice", "reason": "客户退货"})
    assert code == 200 and b.get("state") == "retired", b


def test_freeze_needs_named_person(client):
    fid = _hello(client)
    code, b = client.post(f"/api/formulas/{fid}/freeze", {})
    assert code == 400, b


def test_freeze_requires_published(client):
    """没发布的配方不能冻（status 409）。"""
    code, body = client.post("/api/formulas", make_formula("未发布"))
    fid = body.get("id") or body.get("data", {}).get("id") or "F-0001"
    code, b = client.post(f"/api/formulas/{fid}/freeze", {"who": "alice"})
    assert code == 409, f"未发布配方竟然能冻结: {code} {b}"


def test_withdraw_needs_reason(client):
    fid = _hello(client)
    code, b = client.post(f"/api/formulas/{fid}/withdraw", {"who": "alice"})
    assert code == 400, f"没有理由竟然能撤回: {code} {b}"


def test_withdraw_twice_is_409(client):
    fid = _hello(client)
    code, _ = client.post(f"/api/formulas/{fid}/withdraw", {"who": "a", "reason": "x"})
    assert code == 200
    code, b = client.post(f"/api/formulas/{fid}/withdraw", {"who": "a", "reason": "y"})
    assert code == 409, f"已 retired 还能再撤: {code} {b}"


def test_revise_opens_new_draft_and_keeps_old_published(client):
    """改版：已发布配方开一张新草稿，旧版保持 published。"""
    fid = _hello(client)
    code, b = client.post(f"/api/formulas/{fid}/revise",
                          {"who": "alice", "formula": make_formula("改版-新稿")})
    assert code == 200, b
    assert b.get("revises") == fid
    new_id = b.get("id")
    assert new_id and new_id != fid

    code, old = client.get(f"/api/formulas/{fid}")
    assert old.get("state") == "published", f"旧版被动了: {old}"


def test_revise_only_from_published(client):
    code, body = client.post("/api/formulas", make_formula("草稿不能改版"))
    fid = body.get("id") or body.get("data", {}).get("id")
    code, b = client.post(f"/api/formulas/{fid}/revise",
                          {"who": "alice", "formula": make_formula("x")})
    assert code == 409, f"草稿竟然能改版: {code} {b}"


def test_rollback_returns_a_new_draft(client):
    fid = _hello(client)
    code, b = client.post(f"/api/formulas/{fid}/rollback", {"who": "alice", "to_version": 1})
    assert code == 200, b
    assert b.get("rolled_back_to") == 1
    assert b.get("id") != fid


def test_lifecycle_actions_are_audited(client):
    fid = _hello(client)
    client.post(f"/api/formulas/{fid}/freeze", {"who": "alice"})
    code, body = client.get("/api/audit")
    events = body.get("data") or body.get("events") or []
    assert any("freeze" in str(e) for e in events), f"freeze 没进审计: {events[-5:]}"

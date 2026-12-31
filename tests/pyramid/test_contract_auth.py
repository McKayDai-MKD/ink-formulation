# -*- coding: utf-8 -*-
"""L2 契约：身份只来自会话，不来自请求体。

这是 2026-12-31 流程走查暴露的硬伤：
    curl -X POST /api/formulas/approve -d '{"fid":"F-0002","who":"tester","role":"owner"}'
    → 200 成功。role 是请求体自己报的，HTTP 层没有鉴权。

契约：
    1. 请求体里的 role 不能生效；会话里没有 reviewer/owner → 403。
    2. 没登录（没有会话 role）→ 401。
    3. 只有带 reviewer/owner 会话的请求才能签。
"""
from __future__ import annotations

import json
import urllib.request

from tests.conftest import make_formula

APPROVE = "/api/formulas/approve"


def _approved_by_role(resp: dict) -> str:
    return (resp or {}).get("approved_by_role", "")


def test_approve_without_session_role_is_rejected(client):
    """不登录（无会话 role）直接 approve → 401/403，绝不能成功。"""
    code, body = client.post(APPROVE, {"fid": "F-0001", "who": "tester", "role": "owner"})
    assert code in (401, 403), f"未登录 approve 竟然返回 {code}: {body}"
    assert "approved_by_role" not in body


def test_body_role_cannot_escalate(client):
    """请求体自报 role=owner 时，必须被发现并拒绝。"""
    code, body = client.post(APPROVE, {"fid": "F-0001", "who": "tester", "role": "owner"})
    assert code in (401, 403), f"请求体 role 竟然生效: {code} {body}"


def test_reviewer_session_can_approve(client_as):
    """带 reviewer 会话的角色（来自会话、不是请求体）可以签。"""
    r = client_as("reviewer")
    code, body = r.post("/api/formulas", make_formula())
    assert code == 200, f"建配方失败: {code} {body}"
    fid = body.get("id") or body.get("data", {}).get("id") or "F-0001"
    code, body = r.post(APPROVE, {"fid": fid, "who": "alice"})
    assert code == 200, f"reviewer 会话签署失败: {code} {body}"
    assert body.get("approved_by_role") == "reviewer"


def test_viewer_session_cannot_approve(client_as):
    """viewer 会话不能签。"""
    code, body = client_as("viewer").post(APPROVE, {"fid": "F-0001", "who": "alice"})
    assert code == 403, f"viewer 竟然能签: {code} {body}"


def test_approve_needs_a_named_person(client_as):
    """没给 who（具名的人）不能签——这是电子记录的最低要求。"""
    code, body = client_as("reviewer").post(APPROVE, {"fid": "F-0001"})
    assert code == 400, f"匿名签署竟然成功: {code} {body}"


def test_role_header_roundtrip_via_http(client_as):
    """HTTP 层能把会话角色带进 dispatcher（X-Inkform-Role 是测试替身；真实是登录会话）。"""
    r = client_as("owner")
    code, body = r.post("/api/formulas", make_formula())
    assert code == 200, f"建配方失败: {code} {body}"
    fid = body.get("id") or body.get("data", {}).get("id") or "F-0001"
    code, body = client_as("owner").post(APPROVE, {"fid": fid, "who": "boss"})
    assert code == 200, f"owner 会话签署失败: {code} {body}"
    assert body.get("approved_by_role") == "owner"

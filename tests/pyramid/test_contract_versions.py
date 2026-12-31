# -*- coding: utf-8 -*-
"""L2 契约：TDS 版本化（A-01/E6）与并发防护（E9 乐观锁）。

12-31 缺口：
  - 判定快照没记「当时依据的 TDS 版本」→ 料号改版后旧判定无法解释
  - 改 TDS 不写版本历史 → 不知道谁在什么时候把值从哪改成哪
  - 并发编辑同一配方会互相覆盖（没有版本号 / 没有 409）
"""
from __future__ import annotations

import json

from tests.conftest import make_formula, make_materials, free_port
from inkform.api.dispatcher import State
from inkform.api.http import serve
from tests.pyramid.test_contract_persist import _TinyClient


def test_snapshot_records_tds_versions_used():
    """校验快照带 inputs.tds_versions —— 每条料号当时用的是哪版 TDS。"""
    from inkform.api.dispatcher import dispatch

    st = State(materials=make_materials(), maturity="D1")
    code, out = dispatch(st, "POST", "/api/formulas", make_formula("TDS版本快照"))
    assert code == 200, out
    snap = (out.get("validation") or {}).get("snapshot") or {}
    tv = ((snap.get("inputs") or {}).get("tds_versions")) or {}
    assert tv.get("RES") is not None, f"快照没记 RES 的 TDS 版本: {snap}"
    assert "SOL" in tv and "ADD" in tv


def test_tds_version_bumps_when_value_changes(tmp_path):
    """改 TDS 后 tds_version 变、history 记下 from→to + who；旧判定快照仍是旧版本。"""
    store = tmp_path / "store.json"
    port = free_port()
    st = State(materials=make_materials(), maturity="D1")
    srv = serve(st, "127.0.0.1", port, as_thread=True, store_path=str(store))
    cli = _TinyClient(f"http://127.0.0.1:{port}")
    try:
        # 先校验，拿到「旧 TDS 版本」的快照
        code, out = cli.post("/api/formulas", make_formula("旧版本快照"))
        assert code == 200, out
        fid = out["id"]
        old_ver = (((out.get("validation") or {}).get("snapshot") or {}).get("inputs") or {}).get("tds_versions", {}).get("RES")
        assert old_ver is not None

        # 改 RES 的 solids：0.6 → 0.8（走 feedback 改档案，会写 history + bump 版本）
        code, fb = cli.post("/api/feedback", {
            "experiment_id": "TDS-V2", "outcome": "adjust", "target_kind": "material",
            "target_id": "RES", "change": "实测 0.8", "who": "alice",
            "apply": True, "field_name": "solids", "value": 0.8,
        })
        assert code == 200 and fb.get("applied"), fb

        # 料号历史里现在有这条改动
        code, matw = cli.get("/api/materials/RES")
        assert code == 200, matw
        mat = matw.get("data", matw)
        hist = mat.get("history") or []
        assert any(h.get("field") == "solids" and h.get("by") == "alice" for h in hist), f"TDS 改动没写版本历史: {hist}"
        new_ver = mat.get("tds_version")
        assert new_ver != old_ver, f"tds_version 没变: {old_ver} -> {new_ver}"

        # 旧的校验记录还在，快照里的版本还是旧的（可回放「当时依据哪版」）
        code, rec = cli.get(f"/api/formulas/{fid}")
        assert code == 200
        snap = (rec.get("validation") or {}).get("snapshot") or {}
        assert ((snap.get("inputs") or {}).get("tds_versions") or {}).get("RES") == old_ver
    finally:
        srv.shutdown()


def test_optimistic_lock_rejects_stale_if_rev(client):
    """E9：带着旧的 if_rev 来校验 → 409（不覆盖别人的编辑）。"""
    code, out = client.post("/api/formulas", make_formula("乐观锁底稿"))
    assert code == 200, out
    fid = out["id"]
    rev0 = out.get("rev", 0)

    # 第一次校验：带正确 rev → 200，rev 自增
    code, v1 = client.post(f"/api/formulas/{fid}/validate", make_formula("乐观锁改1"))
    assert code == 200, v1

    # 再拿旧 rev 来 → 409
    code, stale = client.post(f"/api/formulas/{fid}/validate",
                              {"if_rev": rev0, **make_formula("乐观锁旧版本")})
    assert code == 409, f"旧版本竟然覆盖成功: {code} {stale}"
    assert "rev" in str(stale).lower()

    # 拿新 rev 来 → 200
    code, r2 = client.get(f"/api/formulas/{fid}")
    cur_rev = r2.get("rev")
    assert cur_rev is not None
    code, v2 = client.post(f"/api/formulas/{fid}/validate",
                           {"if_rev": cur_rev, **make_formula("乐观锁新版本")})
    assert code == 200, v2

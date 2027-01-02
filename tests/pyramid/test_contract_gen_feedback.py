# -*- coding: utf-8 -*-
"""L2 契约：G-06 生成级反馈闭环（生成 → 人工确认 → 差距 → 回灌生成）。

守住四件事：
  1. 记一条生成反馈必须指向真实配方（formula_id 不存在 → 404）；
  2. 反馈落盘（GET 能读回），并进审计；
  3. 教训能被「下一轮生成」读到（lessons_for / guidance）；
  4. 一个被人工下调过的物料，下一轮候选里会被它卡住（apply_guidance）。
"""
from __future__ import annotations

from tests.conftest import make_formula

import urllib.parse

POST = "/api/feedback/generation"


def _make_formula(client, name="gen-fb-formula"):
    code, out = client.post("/api/formulas", make_formula(name))
    assert code == 200, out
    return out["id"]


def _record(client, fid, **kw):
    body = {"formula_id": fid, "outcome": "adjust", "kind": "part",
            "target": "RES", "before": "60", "after": "55",
            "reason": "树脂太多，成膜太硬", "who": "alice"}
    body.update(kw)
    return client.post(POST, body)


def test_feedback_needs_real_formula(client):
    code, body = _record(client, "GF-NOPE")
    assert code == 404, f"给不存在的配方记反馈竟然成功: {code} {body}"


def test_feedback_is_recorded_and_readable(client):
    fid = _make_formula(client)
    code, body = _record(client, fid)
    assert code == 200, body
    assert body["ok"] and body["id"].startswith("GF-")

    code, got = client.get("/api/feedback/generation")
    assert code == 200
    assert got["n"] == 1
    assert got["data"][0]["formula_id"] == fid
    assert got["data"][0]["before"] == "60" and got["data"][0]["after"] == "55"


def test_feedback_bad_outcome_kind_rejected(client):
    fid = _make_formula(client)
    code, _ = _record(client, fid, outcome="maybe")
    assert code == 400
    code, _ = _record(client, fid, kind="whatever")
    assert code == 400


def test_ok_feedback_is_not_a_lesson(client):
    """outcome=ok 只记统计，不改变后续生成（lessons 里不出现）。"""
    fid = _make_formula(client)
    _record(client, fid, outcome="ok", before="", after="", reason="")
    code, got = client.get("/api/feedback/generation?view=lessons")
    assert code == 200
    assert got["n"] == 0


def test_lessons_are_readable_by_demand(client):
    fid = _make_formula(client)
    _record(client, fid, demand="卫生巾上印二维码", target="RES",
            before="60", after="55", reason="树脂太多")
    code, got = client.get("/api/feedback/generation?view=lessons&demand=" + urllib.parse.quote("卫生巾上印二维码"))
    assert code == 200 and got["n"] == 1
    assert got["data"][0]["target"] == "RES"


def test_lesson_becomes_part_limit_and_filters_next_candidates(client):
    """回灌生成：人工把 RES 从 60 降到 55 → 下一轮候选里 RES>55 的被筛掉。"""
    fid = _make_formula(client)
    _record(client, fid, demand="demo", target="RES",
            before="60", after="55", reason="树脂太多")

    # 下一轮候选：一条 RES=60（超限应被筛掉），一条 RES=50（该保留）
    proposals = [
        {"title": "A", "lines": [{"name": "RES", "parts": 60},
                                 {"name": "WAT", "parts": 40}]},
        {"title": "B", "lines": [{"name": "RES", "parts": 50},
                                 {"name": "WAT", "parts": 50}]},
    ]
    code, body = client.post("/api/ai/candidates", {
        "text": "demo", "print_type": "水性柔印油墨", "substrate": "吸收性",
        "targets": {"voc_pct": 5}, "proposals": proposals,
    })
    assert code == 200, body
    titles = [c["title"] for c in body["candidates"]]
    assert "A" not in titles, f"超限候选没被筛掉: {titles}"
    assert "B" in titles, f"合规候选被误杀: {titles}"


def test_guidance_view_exposes_limits(client):
    fid = _make_formula(client)
    _record(client, fid, demand="demo", target="RES", before="60", after="40")
    code, body = client.post("/api/ai/candidates", {
        "text": "demo", "print_type": "水性柔印油墨", "substrate": "吸收性",
        "targets": {"voc_pct": 5}, "view": "lessons",
    })
    assert code == 200, body
    assert body["guidance"]["part_limits"].get("RES", {}).get("max") == 40


def test_feedback_entries_are_persisted_roundtrip(state):
    """反馈落盘后能原样恢复（重启不丢）。"""
    from inkform.api.persist import dump_store, load_store
    from inkform.model.gen_feedback import GenerationFeedback

    state.genfb.add(GenerationFeedback(formula_id="F-0001", demand="d",
                                       outcome="adjust", kind="part", target="RES",
                                       before="60", after="55", reason="太硬"))
    payload = dump_store(state)
    assert len(payload.get("gen_feedback", [])) == 1

    state.gen_feedback = None
    load_store(state, payload)
    assert len(state.genfb.items) == 1
    assert state.genfb.items[0].after == "55"


# --- 三类硬教训：metric / constraint / weight --------------------------------

def test_metric_lesson_becomes_limit(client):
    fid = _make_formula(client)
    _record(client, fid, demand="demo", kind="metric", target="voc_pct",
            before="8", after="5", reason="VOC 偏高了")
    code, body = client.post("/api/ai/candidates", {
        "text": "demo", "print_type": "水性柔印油墨", "substrate": "吸收性",
        "targets": {"voc_pct": 5}, "view": "lessons",
    })
    assert code == 200, body
    lim = body["guidance"]["metric_limits"].get("voc_pct", {})
    assert lim.get("max") == 5, body["guidance"]


def test_constraint_lesson_becomes_hard_constraint(client):
    fid = _make_formula(client)
    _record(client, fid, demand="demo", kind="constraint", target="UV固化",
            before="", after="", reason="客户要求 UV 固化")
    code, body = client.post("/api/ai/candidates", {
        "text": "demo", "print_type": "UV柔印油墨", "substrate": "吸收性",
        "targets": {"voc_pct": 5}, "view": "lessons",
    })
    assert code == 200, body
    hc = body["guidance"]["hard_constraints"]
    assert any((c.get("target") if isinstance(c, dict) else c) == "UV固化" for c in hc), body["guidance"]
    # tags 自动从「UV」抽出 → 能用来筛候选
    assert any(isinstance(c, dict) and "UV" in (c.get("tags") or []) for c in hc), hc


def test_weight_lesson_becomes_override(client):
    fid = _make_formula(client)
    _record(client, fid, demand="demo", kind="weight", target="cost",
            before="0.2", after="0.5", reason="这客户成本更敏感")
    code, body = client.post("/api/ai/candidates", {
        "text": "demo", "print_type": "水性柔印油墨", "substrate": "吸收性",
        "targets": {"voc_pct": 5}, "view": "lessons",
    })
    assert code == 200, body
    assert body["guidance"]["weight_overrides"].get("cost", {}).get("set") == 0.5


def test_metric_lesson_filters_candidates_with_properties(client):
    """候选自带 properties 时，超过指标教训上限的会被筛掉。"""
    fid = _make_formula(client)
    _record(client, fid, demand="demo", kind="metric", target="voc_pct",
            before="8", after="5", reason="VOC 偏高")
    proposals = [
        {"title": "HIGH", "lines": [{"name": "RES", "parts": 40}],
         "properties": {"voc_pct": 8}},
        {"title": "LOW", "lines": [{"name": "RES", "parts": 40}],
         "properties": {"voc_pct": 4}},
    ]
    code, body = client.post("/api/ai/candidates", {
        "text": "demo", "print_type": "水性柔印油墨", "substrate": "吸收性",
        "targets": {"voc_pct": 5}, "proposals": proposals,
    })
    assert code == 200, body
    titles = [c["title"] for c in body["candidates"]]
    assert "HIGH" not in titles, f"超指标上限的候选没被筛掉: {titles}"
    assert "LOW" in titles


def test_hard_constraint_filters_candidates_by_capability(client):
    """硬约束 UV固化 → 候选若没有带 UV 能力的材料（code 含 UV）则被筛掉。"""
    fid = _make_formula(client)
    _record(client, fid, demand="uvdemo", kind="constraint", target="UV固化",
            before="", after="", reason="客户要求 UV 固化")
    proposals = [
        {"title": "WATER", "lines": [{"name": "WAT", "parts": 100}]},
        {"title": "UV", "lines": [{"name": "RES_UV", "parts": 100}]},
    ]
    code, body = client.post("/api/ai/candidates", {
        "text": "uvdemo", "print_type": "UV柔印油墨", "substrate": "吸收性",
        "targets": {"voc_pct": 5}, "proposals": proposals,
    })
    assert code == 200, body
    titles = [c["title"] for c in body["candidates"]]
    assert "UV" in titles, f"满足 UV 的候选被误杀: {titles}"
    assert "WATER" not in titles, f"不满足 UV 的候选被放过: {titles}"

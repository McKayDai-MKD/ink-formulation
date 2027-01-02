# -*- coding: utf-8 -*-
"""需求翻译层单元测试（req_to_specs）—— 守住 4 个真实修复。"""
import sys, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "config"))
import req_to_specs as R


def test_intent_cost_low_raises_weight():
    o = R.translate_to_clarify("在PE薄膜上用水性柔印印二维码，成本要低")
    assert o["weights"].get("cost", 0) >= 0.4, o["weights"]


def test_intent_high_temperature_raises_bake_weight():
    o = R.translate_to_clarify("铝罐上UV印刷，要耐高温")
    assert o["weights"].get("bake_temp_c", 0) >= 0.4, o["weights"]


def test_intent_adhesion_good():
    o = R.translate_to_clarify("食品包装袋上印刷，要附着力好")
    assert o["weights"].get("adhesion", 0) >= 0.5, o["weights"]


def test_no_alias_double_count():
    """「附着力」+「附着」不能算两次（0.35+0.3=0.65，不是 0.95）。"""
    o = R.translate_to_clarify("食品包装袋上印刷，要附着力好")
    assert o["weights"].get("adhesion") <= 0.7, o["weights"]


def test_pe_does_not_hit_pet():
    """英文词边界：PE 不能命中 PET（否则 PET 被当低表面能薄膜）。"""
    rules = R.load_rules()
    ids = [p["id"] for p in R._match_substrate(rules, "在PET薄膜上印刷")]
    assert ids == ["film_hse"], ids
    ids2 = [p["id"] for p in R._match_substrate(rules, "在PE薄膜上印刷")]
    assert ids2 == ["film_lse"], ids2


def test_food_packaging_hits_non_absorbent():
    o = R.translate_to_clarify("食品包装袋上印刷")
    assert o["substrate"] == "非吸收性", o["substrate"]


def test_voc_low_intent():
    o = R.translate_to_clarify("在PET薄膜上丝网印图案，VOC要低")
    assert o["targets"].get("voc_pct", 0) >= 0.2, o["targets"]


def test_curing_uv_recognized():
    o = R.translate_to_clarify("铝罐上UV印刷，要耐高温")
    assert o.get("curing") == ["uv"], o.get("curing")
    # UV 是固化方式，不当作印刷工艺
    assert o["print_type"] == "", o["print_type"]
    # 提示用户还欠印刷工艺
    assert any("固化方式" in p and "印刷工艺" in p for p in o.get("pending", [])), o.get("pending")


def test_curing_bake_recognized():
    o = R.translate_to_clarify("铝箔上烘烤")
    assert o.get("curing") == ["bake"], o.get("curing")


def test_curing_empty_when_not_mentioned():
    o = R.translate_to_clarify("纸箱上印字，要便宜")
    assert o.get("curing") == [], o.get("curing")


def test_curing_and_process_coexist():
    """UV + 丝网：固化方式和印刷工艺都能识别，不互相吞。"""
    o = R.translate_to_clarify("PET薄膜上UV丝网印刷")
    assert o.get("curing") == ["uv"]
    assert o["print_type"] == "网印油墨"

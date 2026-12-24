"""Alias normalisation: names that differ only in spacing/full-width must match."""

from inkform.model.material import Material, build_index, normalize_name, resolve


def test_spacing_and_fullwidth_are_equal():
    assert normalize_name("热塑性丙烯酸树脂（60% 二甲苯溶液）") == normalize_name(
        "热塑性丙烯酸树脂(60%二甲苯溶液)"
    )
    assert normalize_name("润湿分散剂（40% 有效份）") == normalize_name(
        "润湿分散剂（40%有效份）"
    )
    assert normalize_name("有机硅消泡剂（30% 有效份）") == normalize_name(
        "有机硅消泡剂(30%有效份)"
    )


def test_alias_resolution():
    m = Material(
        code="ACR60",
        name="热塑性丙烯酸树脂（60% 二甲苯溶液）",
        aliases=["热塑性丙烯酸树脂(60%二甲苯溶液)"],
    )
    idx = build_index([m])
    assert resolve("热塑性丙烯酸树脂(60%二甲苯溶液)", idx) is m
    assert resolve("热塑性丙烯酸树脂（60% 二甲苯溶液）", idx) is m
    assert resolve("不存在的树脂", idx) is None

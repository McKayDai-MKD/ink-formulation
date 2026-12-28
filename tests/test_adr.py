"""ADR 目录守卫：编号连续、索引一致、模板与条目格式齐全。

契约（model/）的关键变更必须在 decisions/ADR-NNN-*.md 里留一条，且
decisions/README.md 的索引与之对应 —— 没有 ADR 的契约变更不允许进。
"""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent
DEC = ROOT / "decisions"


def _adrs() -> list[Path]:
    return sorted(p for p in DEC.glob("ADR-*.md") if p.name != "ADR-000-template.md")


def test_template_exists_and_has_required_sections():
    t = DEC / "ADR-000-template.md"
    assert t.exists()
    text = t.read_text(encoding="utf-8")
    for head in ("## 背景", "## 决定", "## 后果", "## 备选方案"):
        assert head in text, f"template missing {head}"


def test_adr_numbers_are_contiguous_starting_at_001():
    nums = [int(re.match(r"ADR-(\d+)-", p.name).group(1)) for p in _adrs()]
    assert nums == list(range(1, len(nums) + 1)), nums


def test_every_adr_is_listed_in_the_index():
    readme = (DEC / "README.md").read_text(encoding="utf-8")
    for p in _adrs():
        assert p.name in readme, f"{p.name} not linked from decisions/README.md"


def test_every_adr_has_the_four_sections_and_a_status():
    for p in _adrs():
        text = p.read_text(encoding="utf-8")
        for head in ("## 背景", "## 决定", "## 后果", "## 备选方案"):
            assert head in text, f"{p.name} missing {head}"
        assert "状态：" in text, f"{p.name} has no 状态 line"
        assert re.search(r"状态：.*(生效|提议|废弃|取代)", text), f"{p.name} status not one of the known values"


def test_at_least_one_adr_exists_for_the_core_contract():
    """"契约变更必须有 ADR" —— 至少有 ADR 在守判定与导入两条最硬的规则。"""
    names = " ".join(p.name for p in _adrs())
    assert "engine-is-the-judge" in names
    assert "import-never-writes-catalogue" in names

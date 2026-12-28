"""§11.5：站与代码不能脱节 —— site/ 里的状态数字必须与 docs/STATUS.md 一致。

不跑服务器也能守：把「站点声称的东西」与「STATUS 声称的东西」比一遍。
一旦改了测试数忘改站点（或站点写了个 STATUS 里没有的档位），这里会红。
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"


def _status_test_count() -> int:
    text = (ROOT / "docs" / "STATUS.md").read_text(encoding="utf-8")
    m = re.search(r"最后更新：\S+ · \*\*(\d+) 个测试\*\*", text)
    assert m, "docs/STATUS.md 没有『最后更新：… · **N 个测试**』这行"
    return int(m.group(1))


def _site_test_counts() -> list[str]:
    out = []
    for p in SITE.rglob("*.html"):
        for m in re.finditer(r"期望：(\d+) passed", p.read_text(encoding="utf-8")):
            out.append(f"{p.relative_to(ROOT)}: 期望：{m.group(1)} passed")
    return out


def test_site_test_counts_match_status():
    want = _status_test_count()
    got = _site_test_counts()
    assert got, "site/ 里一个『期望：N passed』都没有——站点可能被改坏了"
    for g in got:
        assert g.endswith(f"{want} passed"), f"站点测试数过期：{g}（STATUS = {want}）"


def test_site_current_tier_matches_status():
    """首页写的当前档位必须是 STATUS 里的档位（D1×G1）。"""
    status = (ROOT / "docs" / "STATUS.md").read_text(encoding="utf-8")
    site = (SITE / "index.html").read_text(encoding="utf-8")
    assert "D1" in status and "G1" in status
    # 首页应写当前档位 D1 × G1，不应再出现「当前档位 D0×G0」
    assert "D1 × G1" in site or "D1×G1" in site
    assert "当前档位 <b>D0 × G0" not in site


def test_site_does_not_claim_done_things_are_missing():
    site = (SITE / "index.html").read_text(encoding="utf-8")
    # 老文案把「BOM/两视图/权限/Webhook」写成没做 —— 现在都做了
    assert "大厂特性（BOM/两视图/权限/Webhook）没做" not in site
    # 老文案说支持 123 个测试
    assert "123 个测试" not in site


def test_site_pages_exist_and_link_the_repo():
    for rel in ("index.html", "docs/index.html", "api/index.html",
                "import/index.html", "guides/index.html", "spec/index.html"):
        p = SITE / rel
        assert p.exists(), f"缺站页 {rel}"
        assert "github.com" in p.read_text(encoding="utf-8"), f"{rel} 没有 GitHub 链接"

# -*- coding: utf-8 -*-
"""L3 不变量：能力必须「接线」—— engine 的公开能力要从 api 出发可达。

12-31 发现的窟窿：`reduce_solvent` 写好了、有测试、文档标 ✅，
但没有任何 API/界面调用它 —— 用户根本用不到。
本测试守的是：**文档标「完成」的能力，必须从 api 层可达**
（直接调用或经 validate 之类的中间层间接调用都算）。

做法：从 `src/inkform/api/` 出发做引用传播 —— 若某个能力名字
在 api 能触达的文件里出现过（import/调用），就算接线。
"""
from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "inkform"

# 关键能力：engine 里的公开函数 → 应该在「api 可达」的地方被调用
WIRED_CAPABILITIES = {
    "compute_properties": "D-01 确定性计算（固含/密度/VOC/成本）",
    "reduce_solvent": "D-05 求解器 VOC 达标",
    "find_banned": "GB 38507 禁用溶剂",
    "validate": "D-03 校验结论",
}


def _files():
    return list(SRC.rglob("*.py"))


def _reachable_from_api():
    """从 api/ 出发，沿 import 传递，返回可达的源文件文本并集。"""
    files = _files()
    texts = {p.resolve(): p.read_text(encoding="utf-8") for p in files}
    # 起点：api/ 目录
    reached = {p.resolve() for p in files if "api" in p.parts}
    changed = True
    while changed:
        changed = False
        for p, text in texts.items():
            if p in reached:
                continue
            for rp in reached:
                rtext = texts.get(rp, "")
                # 该文件被已到达的文件 import / 提到模块名
                modname = p.stem
                if (f"inkform.{modname}" in rtext or f"import {modname}" in rtext
                        or f"from inkform" in rtext and modname in rtext):
                    reached.add(p)
                    changed = True
                    break
    return "\n".join(texts[p] for p in reached), reached


def test_engine_capabilities_are_reachable_from_api():
    corpus, reached = _reachable_from_api()
    missing = [name for name in WIRED_CAPABILITIES if name not in corpus]
    assert not missing, (
        "这些能力从 api 层可达不到（写了没接线 → 用户用不到）：\n  "
        + "\n  ".join(missing)
        + "\n每个对应：" + "; ".join(f"{k}={v}" for k, v in WIRED_CAPABILITIES.items() if k in missing)
    )


def test_wired_capabilities_still_exist_in_engine():
    engine = list((SRC / "engine").rglob("*.py"))
    corpus = "\n".join(p.read_text(encoding="utf-8") for p in engine)
    missing = [name for name in WIRED_CAPABILITIES if f"def {name}" not in corpus]
    assert not missing, f"engine 里找不到函数定义: {missing}"


def test_reduce_solvent_has_a_route_and_a_test():
    """D-05 特别检查：必须有 HTTP 路由 + 求解器测试文件。"""
    dispatcher = (SRC / "api" / "dispatcher.py").read_text(encoding="utf-8")
    assert "reduce-voc" in dispatcher, "dispatcher 里没有 reduce-voc 路由"
    names = [p.name for p in (ROOT / "tests").rglob("*.py")]
    assert any("solver" in n for n in names), "没有求解器测试文件"

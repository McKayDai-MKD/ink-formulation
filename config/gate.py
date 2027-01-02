# -*- coding: utf-8 -*-
"""硬约束门（hard constraints from lessons / demands）——把「教训」真正卡到候选上。

只做一件事：给定候选 + guidance（part_limits / metric_limits / hard_constraints），
返回「过 / 不过 + 卡在哪」。

设计：
  * 纯函数，不碰 verdict（引擎仍是唯一裁决者）；
  * hard_constraints 通过「材料 tags / 工具 tags」判断（数据来自 requirement-rules.json
    的 materials / tools 字段）——数据里没有就宁可放行并返回 "unverifiable" 备注。
"""
from __future__ import annotations


def _norm_tag(t: str) -> str:
    return (t or "").strip().lower()


def satisfy_constraint(target: str, lines: list, materials: list, tools: list) -> tuple[bool, str]:
    """这条硬约束能不能被这组配方行满足。

    Returns (ok, note): ok=False 表示确定不满足；note 说明依据或「无法判断」。
    """
    if not target:
        return True, ""
    want = _norm_tag(target)
    for tool in tools or []:
        tk = " ".join([tool.get("id", ""), tool.get("label", "")] +
                      (tool.get("aliases") or []) + (tool.get("tags") or []))
        if want and want in tk.lower():
            idl = (tool.get("id") or "").lower()
            tags = {_norm_tag(x) for x in (tool.get("tags") or [])} | {idl}
            for l in lines:
                code = (l.get("name") or l.get("material_code") or "").upper()
                mat = next((m for m in materials if (m.get("code") or "").upper() == code), None)
                if mat is None:
                    return True, "unverifiable"
                if tags & {_norm_tag(x) for x in (mat.get("tags") or [])}:
                    return True, f"由 {mat.get('code')} 满足"
            return False, f"无材料满足约束「{target}」"
    return True, "unverifiable"


def gate_candidates(proposals: list, guidance, *, materials=None, tools=None) -> list:
    """按 guidance 过滤候选；返回「通过」的候选（按 guidance 标注来源）。

    proposals 的元素形状：{"title","lines":[{"name"?/"material_code"?, "parts"}], "properties"?}
    """
    out = []
    for c in proposals or []:
        lines = c.get("lines", []) or []
        bad = []
        # 1) 配比上下限
        for l in lines:
            code = l.get("name") or l.get("material_code") or ""
            lim = (guidance.part_limits or {}).get(code)
            if not lim:
                continue
            p = l.get("parts", 0)
            if "max" in lim and p > lim["max"]:
                bad.append(f"配比限制：{code} {p} > {lim['max']}")
            if "min" in lim and p < lim["min"]:
                bad.append(f"配比限制：{code} {p} < {lim['min']}")
        # 2) 指标上下限（候选若自带 properties）
        prop = c.get("properties") or {}
        for mname, lim in (guidance.metric_limits or {}).items():
            v = prop.get(mname)
            if v is None:
                continue
            if "max" in lim and v > lim["max"]:
                bad.append(f"指标限制：{mname} {v} > {lim['max']}")
            if "min" in lim and v < lim["min"]:
                bad.append(f"指标限制：{mname} {v} < {lim['min']}")
        # 3) 硬约束（材料/工具能力标签）
        for tgt in (guidance.hard_constraints or []):
            ok, note = satisfy_constraint(tgt, lines, materials or [], tools or [])
            if not ok:
                bad.append(f"硬约束：{note}")
        if bad:
            continue
        cc = dict(c)
        cc["guidance_applied"] = list(guidance.sources or [])
        out.append(cc)
    return out

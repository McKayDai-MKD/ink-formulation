# -*- coding: utf-8 -*-
"""需求→技术指标草稿（最小验证版，2027-01-01）。

用途：把客户一句自然语言需求 + 槽位规则库(requirement-rules.json) 翻译成
「给现有 validate 引擎吃」的指标草案：specs（区间/上限）+ 权重 + 红线 + 待确认。

铁律：
  - 只产出规则里有的东西；规则里 source 为空 / 阈值为 null 的，一律进 pending，
    不猜、不编。
  - 不碰 verdict / 不改门禁；本脚本只负责「出一份草案让人过目」。
  - 指标名必须能对上 compute/validate 真能算出来的属性：solids_pct / density /
    voc_pct / cost_per_kg；其余指标（附着力、 viscos、二维码、固化…）不属于
    compute 能力 → 进 pending 并标明 cannot_compute。
"""
from __future__ import annotations

import json
import os
import sys

CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "requirement-rules.json")

# 哪些指标是 compute/validate 真能算出来的（当前引擎能力，写死的事实）
COMPUTABLE = {"solids_pct", "density", "voc_pct", "cost_per_kg", "voc_g_per_l"}


def load_rules(path: str = CONFIG) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _match_substrate(rules: dict, text: str) -> list[dict]:
    """按关键词把需求文本拍到一个或多个基材 profile 上。命中几条给几条（可能多类）。"""
    t = (text or "").lower()
    hits: list[dict] = []
    kw = {
        "paper_absorbent": ["纸", "无纺布", "卫生巾", "面层", "纸板", "瓦楞", "吸收", "纤维"],
        "film_lse": ["pe", "pp", "bopp", "低表面能", "电晕", "包装袋", "食品袋", "塑料袋"],
        "film_hse": ["pet", "pvc", "尼龙", "真空", "高表面能"],
        "metal": ["金属", "铝", "马口铁", "铁罐", "罐"],
        "glass": ["玻璃", "瓶"],
    }
    import re as _re

    def _word_hit(word: str, text: str) -> bool:
        """英文词按词边界匹配（PE 不该命中 PET）；中文按子串。"""
        if _re.fullmatch(r"[a-z0-9]+", word):
            return bool(_re.search(r"(?<![a-z0-9])" + word + r"(?![a-z0-9])", text))
        return word in text

    for pid, words in kw.items():
        if any(_word_hit(w, t) for w in words):
            p = next((x for x in rules["substrate_profiles"] if x["id"] == pid), None)
            if p:
                hits.append(p)
    return hits


def _match_process(rules: dict, text: str) -> str:
    t = (text or "").lower()
    for k, v in rules["process_map"].items():
        if v.get("label", "").lower() in t or k in t:
            return k
    return ""


def _match_curing(rules: dict, text: str) -> list[dict]:
    """识别「固化方式」（UV固化/高温烘烤/电晕处理）—— 它和印刷工艺(柔印/凹印)是两回事。

    数据来自规则的 tools 字段（id/label/aliases/tags）。
    """
    t = (text or "").lower()
    hits = []
    for tool in (rules.get("tools") or []):
        words = [tool.get("id", ""), tool.get("label", "")] + list(tool.get("aliases") or [])
        if any(w and w.lower() in t for w in words):
            hits.append(tool)
    return hits


def _match_regulation(rules: dict, text: str) -> list[dict]:
    t = (text or "").lower()
    hits = []
    for r in rules["regulation_map"]:
        keys = [r["name"]] + [a.lower() for a in r.get("applies_to", [])]
        if r["id"] == "GBT8939":
            keys = ["卫生巾", "护垫"]
        if r["id"] == "GB4806.14":
            keys = ["食品接触", "食品包装", "食品袋", "餐具", "食品"]
        if r["id"] == "GB15979":
            keys = ["卫生用品", "卫生巾", "一次性", "卫生"]
        if any(k.lower() in t for k in keys if k):
            hits.append(r)
    return hits


# 需求里的「意图词」：把「要低/要好/便宜/耐晒」这类说法映射到指标权重/约束
_INTENT_LOW = ("低", "少", "降低", "减少", "环保", "低毒", "无味", "无气味")
_INTENT_HIGH = ("好", "强", "高", "牢", "耐", "重要", "要好")
_METRIC_ALIAS = {
    "voc": "voc_pct", "vocs": "voc_pct", "挥发性": "voc_pct",
    "成本": "cost", "价格": "cost", "便宜": "cost", "省钱": "cost",
    "附着力": "adhesion", "附着": "adhesion",
    "粘度": "viscosity_s", "黏度": "viscosity_s",
    "细度": "fine_grinding_um",
    "表面张力": "surface_tension_mNm",
    "干燥": "dry_speed", "固化": "curing_energy_mj_cm2",
    "耐热": "bake_temp_c", "耐高温": "bake_temp_c",
}


def _intent_weights(text: str) -> dict:
    """从需求文本里抽「想要什么」→ 权重增量。

    例：「成本要低」→ cost +0.3；「VOC 要低」→ voc_pct +0.3；
        「附着力要好」→ adhesion +0.3
    没提到的指标不动。
    """
    t = (text or "").lower()
    out: dict = {}
    hit: set = set()
    for alias, metric in _METRIC_ALIAS.items():
        if alias not in t or metric in hit:
            continue      # 同一指标命中的第一个别名就够了（「附着力」+「附着」不能算两次）
        # 在 alias 附近 ±8 字看有没有「低/好」的意图词
        i = t.find(alias)
        window = t[max(0, i - 8): i + len(alias) + 8]
        if any(w in window for w in _INTENT_LOW) or any(w in window for w in _INTENT_HIGH):
            hit.add(metric)
            out[metric] = round(out.get(metric, 0) + 0.3, 3)
    # 成本类词（便宜/省钱）没带「低」也算
    if any(k in t for k in ("便宜", "省钱", "低成本")):
        out["cost"] = round(min(1.0, out.get("cost", 0) + 0.3), 3)
    return out


def derive(requirement: str, rules: dict, weight_overrides: dict | None = None) -> dict:
    """把一句需求 → 需求单草案（结构化、带来源、带待确认）。"""
    text = requirement or ""
    profiles = _match_substrate(rules, text)
    process = _match_process(rules, text)
    regs = _match_regulation(rules, text)
    curing = _match_curing(rules, text)

    # 1) 硬红线：来自法规映射 + 基材 profile 的「已核实」约束
    hard: list[dict] = []
    for r in regs:
        hard.append({"from": r["id"], "name": r["name"], "effect": r["effect"],
                     "source": r.get("source_file") or None,
                     "status": "已核实" if r.get("source_file") else "待核实正文"})

    # 2) 指标草案：把 profile 的输出指标 + 法规指标提升成 spec 草案
    specs: list[dict] = []
    cand_metrics = []
    for p in profiles:
        cand_metrics += p.get("outputs", [])
    # 法规只点出它会管的指标（voc_pct 等）
    for r in regs:
        if r["id"] == "GB38507":
            cand_metrics.append("voc_pct")

    seen = set()
    for m in cand_metrics:
        if m in seen:
            continue
        seen.add(m)
        m2 = "viscosity_s" if m == "viscosity_range" else m
        cat = rules["metrics_catalog"].get(m2) or rules["metrics_catalog"].get(m)
        spec = {
            "metric": m2,
            "unit": (cat or {}).get("unit", ""),
            "kind": (cat or {}).get("kind", ""),
            "source": (cat or {}).get("source", None),
            "computable_now": m in COMPUTABLE,
            "value": None,          # 阈值没有核实前不下结论
        }
        if spec["source"] is None:
            spec["status"] = "待补阈值（无来源，不投票）"
        specs.append(spec)

    # 3) 待确认项（必须问用户、不能猜的地方）
    pending = list(rules.get("pending", []))
    if not profiles:
        pending.append("没识别出基材：请确认承印物是什么（纸/无纺布/薄膜/金属/玻璃）")
    if not process:
        if curing:
            pending.append("已识别固化方式「" + "、".join(t["label"] for t in curing) +
                           "」，但还没识别出印刷工艺：请确认是柔印/凹印/网印/喷墨/胶印")
        else:
            pending.append("没识别出印刷工艺：请确认是柔印/凹印/网印/喷墨/胶印")
    if not regs:
        pending.append("没识别出适用法规：请确认市场和用途（是否卫生用品/食品接触）")
    for p in profiles:
        if p.get("constraints", {}).get("surface_tension_min") is not None:
            specs.append({"metric": "surface_tension_mNm", "unit": "mN/m",
                          "kind": "min", "value": p["constraints"]["surface_tension_min"],
                          "source": "规则库 substrate_profiles",
                          "computable_now": False,
                          "status": "由基材约束给出（引擎暂不能算）"})

    # 4) 权重：取 profile 的默认权重；需求里说「成本低/便宜」→ cost 权重提高
    weights = {}
    for p in profiles:
        w = dict(p.get("weights", {}).get("default", {}))
        if "cost" in (p.get("weights") or {}):
            w["cost"] = p["weights"]["cost"]
        for k, v in w.items():
            weights[k] = round(weights.get(k, 0) + v, 3)
    for k, delta in _intent_weights(text).items():
        weights[k] = round(min(1.0, weights.get(k, 0) + delta), 3)
    # 人工教训覆盖：prior confirmation 说「成本更重要 / VOC 权重低」等
    for k, ov in (weight_overrides or {}).items():
        if k in weights and isinstance(ov, dict):
            if "set" in ov and ov["set"] is not None:
                weights[k] = round(float(ov["set"]), 3)
            if "delta" in ov and ov["delta"] is not None:
                weights[k] = round(min(1.0, max(0.0, weights[k] + float(ov["delta"]))), 3)
    if not weights:
        weights = {"status": "未定义", "note": "规则库未提供任何权重字段，权重为 0/无"}

    return {
        "requirement": text,
        "substrate_profiles": [p["id"] for p in profiles],
        "process": process or None,
        "curing": [t["id"] for t in curing],
        "regulations": [r["id"] for r in regs],
        "hard_constraints": hard,
        "specs_draft": specs,
        "weights": weights,
        "pending": pending,
    }


def main() -> int:
    req = sys.argv[1] if len(sys.argv) > 1 else "帮我算一个油墨配方，能够在卫生巾上打印出二维码"
    rules = load_rules()
    out = derive(req, rules)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


# ---------------------------------------------------------------------------
# 线上 clarfy 接入用：把需求文本直接翻成 clarify 需要的三样
# ---------------------------------------------------------------------------

def translate_to_clarify(text: str, rules: dict | None = None) -> dict:
    """一句话 → {print_type, substrate, targets, spec_draft, pending, weights}。

    尽量填：填不出来的留在 pending（不猜）。
    print_type / substrate 的取值沿用现有 clarify 的约定：
    print_type 形如 "水性柔印油墨" / "溶剂油墨凹印油墨"；substrate 是 "吸收性"/"非吸收性"。
    """
    rules = rules or load_rules()
    plan = derive(text, rules)
    prof = plan["substrate_profiles"]
    sub = ""
    if "paper_absorbent" in prof:
        sub = "吸收性"
    elif any(x in prof for x in ("film_lse", "film_hse", "metal", "glass")):
        sub = "非吸收性"
    proc = plan["process"] or ""
    ink = ""
    if any(k in text for k in ("水性", "water")) or sub == "吸收性":
        ink = "水性"
    elif any(k in text for k in ("溶剂", "溶剂型", "醇溶")):
        ink = "溶剂油墨"
    # 工艺中文名 → 容器名
    cn = {"flexo": "柔印油墨", "gravure": "凹印油墨", "screen": "网印油墨",
          "inkjet": "喷墨印刷油墨", "offset": "胶印油墨"}
    pt = (ink + cn.get(proc, "")) if proc else ""
    targets = {}
    for name, w in (plan.get("weights") or {}).items():
        if isinstance(w, (int, float)) and name in ("voc_pct", "cost_per_kg"):
            targets[name] = w
    return {
        "print_type": pt,
        "substrate": sub,
        "targets": targets,
        "curing": plan.get("curing", []),
        "spec_draft": plan.get("specs_draft", []),
        "pending": plan.get("pending", []),
        "weights": plan.get("weights", {}),
    }

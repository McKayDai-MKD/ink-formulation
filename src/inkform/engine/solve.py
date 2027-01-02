# -*- coding: utf-8 -*-
"""配方求解器（D-06）：给定指标上下限 + 权重 + 类目覆盖，反推一组配比。

这不是「把配方算一遍」，是「给定目标，求一组配比」——一句话需求那一段缺的就是它。

模型（与 engine/compute.py 同一套算法、同一份 TDS，不另立一套）：
  配比 x_i（质量份额），0 ≤ x_i ≤ 1，Σ x_i = 1
  solids_pct = Σ x_i·s_i · 100            线性
  voc_pct    = Σ x_i·v_i · 100            线性
  cost_per_kg= Σ x_i·p_i                  线性
  voc_g_per_l= Σ x_i·v_i / Σ (x_i/d_i) ·1000   比值（非线性）
  density    = 1 / Σ (x_i/d_i)            比值

约束（硬）：
  * 类目覆盖：{类目: {"min": 份额, "max": 份额}}（如 树脂 0.3~0.6）
  * 指标上下限：{指标: {"min": x, "max": y}}
  * 单料上下限：{code: {"min": 份额, "max": 份额}}
  * 只允许这些料：allowed（空 = 全库）
权重（软目标）：{指标: w}，理想值 = 指标区间中点（或 targets 给定）。

解法（零依赖 + 确定性 + 可解释）：
  类目分组法（两层）：
    1) 外层：给每个「类目」一个份额 s_c（Σ s_c = 1，满足 min/max）——解类目层的单纯形投影；
    2) 内层：每个类目内，把 s_c 分给成员（同样满足类目内单料上下限）。
  这个分解保证「类目 min/max」永远成立（不会出现上次那种「类目 0 但总份额 1」）。
  外层迭代用「罚函数 + 数值梯度」拉指标到可行域，再沿权重目标走。
  收敛判据：硬约束全满足；结果记录 best（loss 最小）。
  它是启发式，不是全局最优；但确定、可复现、能给出「哪条约束过不去」。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from inkform.model.material import Material


# ---------------------------------------------------------------------------
# 数据结构
# ---------------------------------------------------------------------------


@dataclass
class SolveRequest:
    """求解输入：要满足什么（硬）+ 想要什么（软）。"""

    metrics: dict = field(default_factory=dict)          # {metric: {"min","max"}}
    categories: dict = field(default_factory=dict)       # {category: {"min","max"}}
    material_limits: dict = field(default_factory=dict)  # {code: {"min","max"}}
    weights: dict = field(default_factory=dict)          # {metric: w}
    targets: dict = field(default_factory=dict)          # {metric: x}
    allowed: list = field(default_factory=list)          # 空 = 全库


@dataclass
class SolveResult:
    ok: bool = False
    x: dict = field(default_factory=dict)                # {code: 份额}，Σ=1
    properties: dict = field(default_factory=dict)
    violations: list = field(default_factory=list)
    objective: float = 0.0
    note: str = ""
    category_shares: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# 指标求值（与 engine/compute.py 同口径）
# ---------------------------------------------------------------------------


def _tds(mat: Material, key: str):
    v = mat.tds.get(key)
    return None if v is None else v.value


def eval_properties(x: dict, by_code: dict, need: list) -> dict:
    out: dict = {}
    total = sum(x.values())
    if total <= 0:
        return {m: None for m in need}
    w = {c: x[c] / total for c in x}
    for m in need:
        if m == "solids_pct":
            vs = [_tds(by_code[c], "solids") for c in w]
            out[m] = None if any(v is None for v in vs) else sum(w[c] * v for c, v in zip(w, vs)) * 100.0
        elif m == "voc_pct":
            vs = [_tds(by_code[c], "voc") for c in w]
            out[m] = None if any(v is None for v in vs) else sum(w[c] * v for c, v in zip(w, vs)) * 100.0
        elif m == "cost_per_kg":
            vs = [_tds(by_code[c], "price") for c in w]
            out[m] = None if any(v is None for v in vs) else sum(w[c] * v for c, v in zip(w, vs))
        elif m == "voc_g_per_l":
            vs = [_tds(by_code[c], "voc") for c in w]
            ds = [_tds(by_code[c], "density") for c in w]
            if any(v is None for v in vs) or any(d is None or d <= 0 for d in ds):
                out[m] = None
            else:
                vol = sum(w[c] / d for c, d in zip(w, ds))
                vm = sum(w[c] * v for c, v in zip(w, vs))
                out[m] = (vm / vol) * 1000.0 if vol > 0 else None
        elif m == "density":
            ds = [_tds(by_code[c], "density") for c in w]
            if any(d is None or d <= 0 for d in ds):
                out[m] = None
            else:
                vol = sum(w[c] / d for c, d in zip(w, ds))
                out[m] = 1.0 / vol if vol > 0 else None
        else:
            out[m] = None
    return out


# ---------------------------------------------------------------------------
# 投影：{x ≥ lo, x ≤ hi, Σx = 1}（二分阈值）
# ---------------------------------------------------------------------------


def _project(x: dict, lo: dict, hi: dict, total: float = 1.0) -> None:
    """投影到 {lo ≤ x ≤ hi, Σx = total}。原地修改。"""
    lo_t, hi_t = -1e9, 1e9
    for _ in range(60):
        t = (lo_t + hi_t) / 2
        s = sum(min(max(v - t, lo.get(c, 0.0)), hi.get(c, 1.0)) for c, v in x.items())
        if s > total:
            lo_t = t
        else:
            hi_t = t
    t = (lo_t + hi_t) / 2
    for c in x:
        x[c] = min(max(x[c] - t, lo.get(c, 0.0)), hi.get(c, 1.0))


# ---------------------------------------------------------------------------
# 求解
# ---------------------------------------------------------------------------


def solve(materials: list, req: SolveRequest, *, max_iter: int = 400, seed: float = 0.0) -> SolveResult:
    """给定约束与权重，求一组配比（类目分组法）。"""
    allowed = set(req.allowed or [])
    by_code = {m.code: m for m in materials}

    def _has_tds(m) -> bool:
        """能不能进求解：至少要有 solids / voc / density（否则任何指标都算不了）。"""
        for k in ("solids", "voc", "density"):
            v = m.tds.get(k)
            if v is None or v.value is None:
                return False
        return True

    usable, excluded = [], []
    for m in materials:
        if allowed and m.code not in allowed:
            continue
        (usable if _has_tds(m) else excluded).append(m.code)
    codes = list(usable)
    if not codes:
        return SolveResult(ok=False, note="没有可用材料（TDS 不全，全部排除：" + ",".join(excluded) + "）")
    if excluded:
        # 只是记录，不阻断；excluded 进 note 末尾
        _excluded_note = "（已排除缺 TDS 的料：" + ",".join(excluded[:6]) + "）"
    else:
        _excluded_note = ""

    cats_of: dict = {}
    cat_members: dict = {}
    for c in codes:
        cat = getattr(by_code[c], "category", "") or "其他"
        cats_of[c] = cat
        cat_members.setdefault(cat, []).append(c)

    need = sorted(set(list(req.metrics.keys()) + list(req.weights.keys()) + list(req.targets.keys())))
    props = eval_properties({c: 1.0 / len(codes) for c in codes}, by_code, need)

    ideal = {}
    for m in need:
        if m in (req.targets or {}):
            ideal[m] = float(req.targets[m])
            continue
        lim = (req.metrics or {}).get(m, {})
        if lim.get("min") is not None and lim.get("max") is not None:
            ideal[m] = (float(lim["min"]) + float(lim["max"])) / 2
        elif lim.get("max") is not None:
            ideal[m] = float(lim["max"])
        elif lim.get("min") is not None:
            ideal[m] = float(lim["min"])
        elif m in (req.weights or {}):
            # 只有权重、没有区间：往「越小越好」推（成本/ VOC 这类都想低）
            ideal[m] = 0.0

    # 类目层：份额 s_c；类目内：成员份额 t_i（占类目内 1）
    cat_names = sorted(cat_members.keys())
    # 类目上下限（如果没有声明，缺省 0..1）
    cat_lo = {c: float(req.categories.get(c, {}).get("min", 0.0)) for c in cat_names}
    cat_hi = {c: float(req.categories.get(c, {}).get("max", 1.0)) for c in cat_names}
    # 成员层：把「类目 min/max」内化为成员上下限（每员 min = cat_min/n）
    mem_lo: dict = {}
    mem_hi: dict = {}
    for c in codes:
        lim = req.material_limits.get(c) or {}
        mem_lo[c] = float(lim.get("min", 0.0))
        mem_hi[c] = float(lim.get("max", 1.0))

    def build_x(s: dict, t: dict) -> dict:
        """由类目份额 s 与类目内份额 t 合成 x。"""
        x = {}
        for cat, mem in cat_members.items():
            for c in mem:
                x[c] = s.get(cat, 0.0) * t.get(c, 1.0 / len(mem))
        return x

    def objective(x: dict) -> float:
        p = eval_properties(x, by_code, need)
        v = 0.0
        for m, w in (req.weights or {}).items():
            if p.get(m) is None or m not in ideal:
                continue
            v += abs(float(w)) * abs(p[m] - ideal[m])
        return v

    def violations(x: dict) -> list:
        out = []
        p = eval_properties(x, by_code, need)
        for m, lim in (req.metrics or {}).items():
            val = p.get(m)
            if val is None:
                out.append(f"{m}: cannot compute")
                continue
            if lim.get("min") is not None and val < lim["min"] - 1e-9:
                out.append(f"{m} {val:.3f} < {lim['min']}")
            if lim.get("max") is not None and val > lim["max"] + 1e-9:
                out.append(f"{m} {val:.3f} > {lim['max']}")
        for cat in cat_names:
            share = sum(x[c] for c in cat_members[cat])
            if cat_lo[cat] > 0 and share < cat_lo[cat] - 1e-9:
                out.append(f"类目 {cat} {share:.3f} < {cat_lo[cat]}")
            if cat_hi[cat] < 1 and share > cat_hi[cat] + 1e-9:
                out.append(f"类目 {cat} {share:.3f} > {cat_hi[cat]}")
        for c in codes:
            lim = req.material_limits.get(c) or {}
            if lim.get("min") is not None and x[c] < lim["min"] - 1e-9:
                out.append(f"{c} {x[c]:.3f} < {lim['min']}")
            if lim.get("max") is not None and x[c] > lim["max"] + 1e-9:
                out.append(f"{c} {x[c]:.3f} > {lim['max']}")
        return out

    # 初始：类目均分（按 min 抬底）
    s = {c: max(cat_lo[c], 1.0 / len(cat_names)) for c in cat_names}
    _project(s, cat_lo, cat_hi)
    t = {}
    for cat in cat_names:
        mem = cat_members[cat]
        tv = {c: 1.0 / len(mem) for c in mem}
        _project(tv, {c: mem_lo[c] for c in mem}, {c: mem_hi[c] for c in mem})
        t.update(tv)

    best = None
    for it in range(max_iter):
        x = build_x(s, t)
        v = violations(x)
        obj = objective(x)
        if not v and (best is None or obj < best[0]):
            best = (obj, dict(s), dict(t))
        if not v and it > 3:
            break

        # --- 外层：调整类目份额 s（数值梯度，沿违约 + 目标） ---
        eps = 1e-3
        g_s = {}
        base_v = len(v)
        base_o = obj
        for cat in cat_names:
            sp = dict(s); sp[cat] += eps
            xp = build_x(sp, t)
            diff = (len(violations(xp)) - base_v) * 10.0 + (objective(xp) - base_o)
            g_s[cat] = diff / eps
        step = 0.06 / (1.0 + it / 60.0)
        sn = dict(s)
        for cat in cat_names:
            sn[cat] = s[cat] - step * g_s.get(cat, 0.0)
        _project(sn, cat_lo, cat_hi)
        if len(violations(build_x(sn, t))) <= base_v:
            s = sn

        # --- 内层：调整类目内份额 t（对每个类目） ---
        for cat in cat_names:
            mem = cat_members[cat]
            if len(mem) <= 1:
                continue
            t_c = {c: t[c] for c in mem}
            lo_c = {c: mem_lo[c] for c in mem}
            hi_c = {c: mem_hi[c] for c in mem}
            # 数值梯度
            g_c = {}
            for c in mem:
                tp = dict(t_c); tp[c] += 0.01
                t_all = dict(t); t_all.update(tp)
                xp = build_x(s, t_all)
                g_c[c] = (len(violations(xp)) - base_v) * 10.0 + (objective(xp) - base_o)
            tn = dict(t_c)
            for c in mem:
                tn[c] = t_c[c] - 0.1 * g_c.get(c, 0.0)
            _project(tn, lo_c, hi_c)
            for c in mem:
                t[c] = tn[c]

    if best is None:
        x = build_x(s, t)
        best = (objective(x), dict(s), dict(t))
    obj, s_b, t_b = best
    x = build_x(s_b, t_b)
    p = eval_properties(x, by_code, need)
    v = violations(x)
    # 结果里总带出四个可算指标（求解问啥都先给全套），方便调用方看全貌
    p_full = eval_properties(x, by_code, ["solids_pct", "voc_pct", "voc_g_per_l", "cost_per_kg", "density"])
    p_full.update(p)
    p = p_full
    return SolveResult(
        ok=(len(v) == 0),
        x={c: round(val, 6) for c, val in x.items()},
        properties={k: (round(val, 3) if isinstance(val, (int, float)) else val) for k, val in p.items()},
        violations=v,
        objective=round(obj, 6),
        category_shares={cat: round(sum(x[c] for c in cat_members[cat]), 4) for cat in cat_names},
        note=("" if not v else "硬约束未满足（见 violations）；可放宽上限或改权重后再试") + _excluded_note,
    )

# -*- coding: utf-8 -*-
"""模拟 5 类真实用户走一遍 inkformulation：用系统本身回答「好不好用」。"""
from __future__ import annotations
import json, sys, urllib.request, urllib.error

BASE = "http://127.0.0.1:8801"


def call(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(BASE + path, data=data,
                                 headers={"Content-Type": "application/json"}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except Exception:
            return e.code, {}


def show(label, code, body, limit=300):
    s = json.dumps(body, ensure_ascii=False) if not isinstance(body, str) else body
    print(f"\n[{label}] HTTP {code}\n{s[:limit]}")


if __name__ == "__main__":
    who = sys.argv[1] if len(sys.argv) > 1 else "all"

    if who in ("all", "a"):
        print("\n========== A. 新来的调墨员（只有一句话） ==========")
        c, b = call("POST", "/api/ai/clarify", {"text": "帮我算个油墨，卫生巾上印二维码"})
        show("A1 澄清需求", c, b)
        c, b = call("POST", "/api/ai/candidates", {"text": "帮我算个油墨，卫生巾上印二维码",
                                                   "use_llm": True})
        show("A2 直接让 AI 出候选", c, b)

    if who in ("all", "b"):
        print("\n========== B. 动手建配方的工程师 ==========")
        c, b = call("POST", "/api/formulas", {
            "formula": {"name": "卫生巾水性墨", "solutions": [
                {"title": "s1", "lines": [
                    {"material_code": "RES", "parts": 55},
                    {"material_code": "WAT", "parts": 40},
                    {"material_code": "ADD", "parts": 5}]}]},
            "print_type": "水性柔印油墨", "substrate": "吸收性", "whether": "x"})
        show("B1 新建配方", c, b, 400)
        fid = b.get("id", "F-0001")
        c, b = call("POST", f"/api/formulas/{fid}/publish", {"who": "eng"})
        show("B2 想发布（没签字）", c, b, 400)
        c, b = call("GET", f"/api/formulas/{fid}")
        show("B3 看看它缺什么", c, b, 500)

    if who in ("all", "c"):
        print("\n========== C. 做评审的 QC 主管 ==========")
        c, b = call("GET", "/api/rules")
        show("C1 规则目录", c, b, 300)
        c, b = call("GET", "/api/feedback/generation?view=lessons")
        show("C2 教训列表", c, b, 300)

    if who in ("all", "d"):
        print("\n========== D. 外接 AI / 脚本的开发者 ==========")
        c, b = call("GET", "/api/health")
        show("D2 健康检查", c, b, 200)

    if who in ("all", "e"):
        print("\n========== E. 被审计的/外部审核员 ==========")
        c, b = call("GET", "/api/audit")
        show("E1 审计日志", c, b, 600)

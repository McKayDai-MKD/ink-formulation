# -*- coding: utf-8 -*-
"""L4 真人模拟测试（E2E）—— 需要真实服务在跑，不 mock。

用法（Strapi 管理端跑在 192.168.0.50 上，端口 1338）：
    python tests/e2e/run_e2e.py
    INK_ADMIN=http://192.168.0.50:1338 INK_EMAIL=admin@ink.local INK_PASSWORD=... python tests/e2e/run_e2e.py

为什么单独放这里、不放 tests/test_*.py：
    单元测试（L0~L3）测函数/接口的正确性；这一层测「真人能不能用起来」。
    2026-12-28 事故：接口全绿（curl 通），但管理后台一打开是白屏——
    Strapi 5.68 的 customisations.bootstrap(app) 里没有 registerPlugin，
    一调就 TypeError、整个 bootstrap 中断 → 运营台菜单从来没注册过。
    只有真浏览器能发现这件事。

这一层用 Playwright（Chromium 无头）走真人动作：
  1 后台能打开（不是白屏）
  2 用账号密码登录
  3 登录后侧边栏有「inkform 运营台」入口（可点）
  4 运营台页面渲染：内核在线、料号下拉有数据
  5 点「校验」→ 出现判定与覆盖率
  6 导入工作台（暂存到待确认区）在
  7 供应商白名单区在
  8 运行日志区在

依赖：node + playwright。没有时会明确打印 SKIP，不假装通过。

退出码：0 全过；1 有失败；2 环境不满足（服务/依赖没起）。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JS = r"""
const { chromium } = require('playwright');
const admin = process.env.INK_ADMIN || 'http://192.168.0.50:1338';
const email = process.env.INK_EMAIL || 'admin@ink.local';
const password = process.env.INK_PASSWORD || 'InkAdmin2026!';
const out = [];
function rec(step, ok, detail) { out.push({ step, ok, detail }); console.log((ok ? 'PASS ' : 'FAIL ') + step + ' :: ' + (detail || '')); }
(async () => {
  const browser = await chromium.launch({ headless: true });
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
  const pageErrs = [];
  page.on('pageerror', e => pageErrs.push(String(e).slice(0, 200)));
  try {
    await page.goto(admin + '/admin', { waitUntil: 'domcontentloaded', timeout: 60000 });
    await page.waitForTimeout(4000);
    const first = (await page.locator('body').innerText()).trim();
    rec('1 打开管理后台', first.length > 20, '正文字符数=' + first.length + (pageErrs.length ? ' pageerror=' + pageErrs[0] : ''));

    let tok = '';
    page.on('response', async r => {
      if (r.url().endsWith('/admin/login') && r.request().method() === 'POST' && r.status() === 200) {
        try { tok = (await r.json()).data.token; } catch {}
      }
    });
    for (let i = 0; i < 8 && !tok; i++) {
      await page.goto(admin + '/admin/login', { waitUntil: 'domcontentloaded', timeout: 60000 });
      await page.waitForSelector('input[name="email"]', { timeout: 30000 });
      await page.fill('input[name="email"]', email);
      await page.fill('input[name="password"]', password);
      await page.click('button[type="submit"]');
      await page.waitForTimeout(4000);
      if (!tok) await page.waitForTimeout(20000);
    }
    rec('2 登录', !!tok, tok ? '拿到会话' : '未拿到会话（可能被限流 429）');
    if (!tok) throw new Error('login failed');
    await page.evaluate(t => { localStorage.setItem('jwtToken', JSON.stringify(t)); localStorage.setItem('isLoggedIn', 'true'); }, tok);
    await page.goto(admin + '/admin', { waitUntil: 'domcontentloaded', timeout: 60000 });
    await page.waitForTimeout(7000);

    const links = await page.locator('a').evaluateAll(as => as.map(a => ({ t: (a.innerText || '').trim(), h: a.getAttribute('href') })).filter(x => x.h && /inkform/i.test(x.h)));
    rec('3 侧边栏有运营台入口', links.length > 0, JSON.stringify(links));
    if (!links.length) throw new Error('no inkform menu link');

    await page.goto(admin + links[0].h, { waitUntil: 'domcontentloaded', timeout: 60000 });
    await page.waitForTimeout(9000);
    const ops = await page.locator('body').innerText();
    const hasCore = /内核在线/.test(ops);
    const optCount = await page.locator('select option').count();
    rec('4 运营台渲染（内核在线/料号下拉）', hasCore && optCount > 0, '内核在线=' + hasCore + ' select选项=' + optCount);

    const vbtn = page.locator('button').filter({ hasText: /^校验$/ }).first();
    if (await vbtn.count()) {
      await vbtn.click();
      await page.waitForTimeout(6000);
      const t = await page.locator('body').innerText();
      rec('5 点「校验」有判定/覆盖率', /判定/.test(t) && /覆盖率/.test(t), '判定=' + /判定/.test(t) + ' 覆盖率=' + /覆盖率/.test(t));
    } else {
      rec('5 点「校验」有判定/覆盖率', false, '找不到校验按钮');
    }

    rec('6 导入工作台（暂存到待确认区）', /暂存到待确认区/.test(ops), '');
    rec('7 供应商白名单区', /白名单/.test(ops), '');
    rec('8 运行日志区', /运行日志/.test(ops), '');
  } catch (e) {
    rec('异常', false, String(e).slice(0, 200));
  } finally {
    await browser.close();
    const failed = out.filter(x => !x.ok).length;
    console.log('E2E_SUMMARY ' + JSON.stringify({ total: out.length, failed }));
    process.exit(failed ? 1 : 0);
  }
})();
"""


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if shutil.which("node") is None:
        print("SKIP: 未找到 node，无法跑 L4（真人模拟）——请在装了 node+playwright 的机器上跑")
        return 2
    admin = os.environ.get("INK_ADMIN", "http://192.168.0.50:1338")
    try:
        with urllib.request.urlopen(admin + "/admin", timeout=8) as r:
            code = r.status
    except Exception as e:  # noqa: BLE001
        print(f"SKIP: 管理后台不可达（{admin}）：{type(e).__name__} —— L4 需要真实服务在跑")
        return 2
    if code != 200:
        print(f"SKIP: 管理后台返回 {code}")
        return 2

    tmp = Path(tempfile.mkdtemp(prefix="inkform-e2e-"))
    script = tmp / "e2e.js"
    script.write_text(JS, encoding="utf-8")
    try:
        env = dict(os.environ)
        node_path = env.get("NODE_PATH", "")
        for cand in (ROOT / "node_modules", ROOT.parent / "node_modules"):
            if (cand / "playwright").exists():
                env["NODE_PATH"] = (node_path + os.pathsep if node_path else "") + str(cand)
        p = subprocess.run(["node", str(script)], cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=600)
        sys.stdout.write(p.stdout)
        if p.stderr.strip():
            sys.stderr.write(p.stderr[-2000:])
        return p.returncode
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())

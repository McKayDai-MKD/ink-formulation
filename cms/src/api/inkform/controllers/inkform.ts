/**
 * inkform 的自定义端点 —— Strapi 只做「管理界面 + 转发」，**判定不在 Strapi 里算**。
 *
 * 校验 / 发布 一律转发给 inkform 内核（python 服务，默认 http://INKFORM_URL），
 * 把它的 verdict / 覆盖率 / 未校验项 / 阻断项原样返回。Strapi 自己不下结论。
 *
 * 访问控制：这三个端点只给管理后台用，必须带 **管理后台登录会话**（浏览器 localStorage
 * 里的 jwtToken）。不带就 401 —— 不能让匿名请求触发校验/发布。
 * 校验方式：拿这个 token 去问 Strapi 自己 `/admin/users/me`（不依赖内部 service 名）。
 */

const INKFORM_URL = process.env.INKFORM_URL || 'http://127.0.0.1:8800';

function bearer(ctx: any): string {
  const raw = (ctx.request.headers.authorization || ctx.request.headers.Authorization || '') as string;
  return raw.startsWith('Bearer ') ? raw.slice(7).trim() : '';
}

function deny(ctx: any, msg: string): false {
  // 不用 ctx.unauthorized（它抛出的 401 会被 Strapi 的用户权限中间件改写成「未登录」）
  ctx.status = 401;
  ctx.body = { error: { status: 401, name: 'UnauthorizedError', message: msg } };
  return false;
}

async function requireAdmin(ctx: any): Promise<boolean> {
  const jwt = bearer(ctx);
  if (!jwt) return deny(ctx, '需要管理后台登录会话');
  const port = process.env.PORT || 1337;
  let res: any;
  let me: any = null;
  try {
    // 自己起的服务不能走 undici 的 keep-alive 复用：服务端会串到上一个请求的 ctx
    res = await fetch(`http://127.0.0.1:${port}/admin/users/me`, {
      headers: { Authorization: `Bearer ${jwt}`, Accept: 'application/json', Connection: 'close' },
    });
    if (res.status !== 200) return deny(ctx, '管理后台会话无效或已过期，请重新登录');
    me = await res.json().catch(() => null);
  } catch (e: any) {
    console.log('[inkform] users/me call failed:', String(e && e.message || e));
    return deny(ctx, '无法校验管理后台会话');
  }
  ctx.state.adminUser = me?.data?.email || me?.data?.id || 'admin';
  // 角色：owner 映射到管理后台；其余账号按 submitter（可再细化）
  ctx.state.councilRole = String(me?.data?.email || '').startsWith('admin') ? 'owner' : 'submitter';
  return true;
}

/**
 * 把 inkform 的 F-xxxx 记回 Strapi 这条配方（documentId），并带上判定摘要。
 * 失败不致命：Strapi 那边写不进去，返回 warning 让界面知道。
 */
async function stampFormula(entry: any, fid: string, extra: Record<string, any> = {}) {
  const docId = entry?.documentId || entry?.id;
  if (!docId) return { ok: false, warning: 'no Strapi documentId on the payload (not saved?)' };
  const port = process.env.PORT || 1337;
  try {
    // 走 content API 的 PUT（public 角色有 update 权限；admin JWT 对 content API 无效）
    const r = await fetch(`http://127.0.0.1:${port}/api/formulas/${docId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json', Connection: 'close' },
      body: JSON.stringify({ data: { formula_id: fid, ...extra } }),
    });
    const text = await r.text().catch(() => '');
    if (!r.ok) return { ok: false, warning: `Strapi ${r.status}: ${text.slice(0, 200)}` };
    const got = (() => { try { return JSON.parse(text)?.data?.formula_id; } catch { return undefined; } })();
    return { ok: true, formula_id: got ?? null };
  } catch (e: any) {
    return { ok: false, warning: String(e && e.message || e) };
  }
}

async function getInkform(path: string) {
  const res = await fetch(INKFORM_URL + path, { headers: { Accept: 'application/json' } });
  const text = await res.text();
  let body: any = null;
  try { body = text ? JSON.parse(text) : null; } catch { body = { raw: text }; }
  return { status: res.status, body };
}

async function callInkform(path: string, payload: any, role = '') {
  const h: any = { 'Content-Type': 'application/json' };
  if (role) h['X-Inkform-Role'] = role;
  const res = await fetch(INKFORM_URL + path, {
    method: 'POST',
    headers: h,
    body: JSON.stringify(payload),
  });
  const text = await res.text();
  let body: any = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = { raw: text };
  }
  return { status: res.status, body };
}


/**
 * 把内核里的一条料号（按 code）回写到 Strapi 的 materials content type。
 * 已有同名 code 就 PUT 更新，没有就 POST 新建。走 content API（public 角色有
 * create/update 权限，和 formula_id 回写同一条路）。
 * 失败不静默：返回 {ok:false, warning}。
 */

// 把内核的导入暂存条目同步到 Strapi 的「导入暂存」集合（服务端 documents API，绕过 HTTP 权限）
// 让内容管理器里也能看到待确认区（内核仍是唯一数据源）
async function syncImportRecordToStrapi(rec: any) {
  if (!rec || !rec.code) return { ok: false, warning: 'no code' };
  try {
    const all: any = (globalThis as any).strapi;
    const docs = all?.documents?.('api::importrecord.importrecord');
    if (!docs) return { ok: false, warning: 'strapi.documents unavailable' };
    const data: any = {
      code: rec.code || '', datasheet_name: rec.name || rec.code || '',
      fields: rec.fields || {}, decision: rec.decision || 'new',
      reason: rec.reason || '', confirmed_by: rec.confirmed_by || '',
      source_doc: rec.source_doc || '',
    };
    const found = await docs.findMany({ filters: { code: data.code }, limit: 1 });
    const existing = Array.isArray(found) ? found[0] : null;
    if (existing && existing.documentId) {
      const up = await docs.update({ documentId: existing.documentId, data });
      return { ok: true, action: 'updated', documentId: up?.documentId };
    }
    const created = await docs.create({ data });
    return { ok: true, action: 'created', documentId: created?.documentId };
  } catch (e: any) {
    return { ok: false, warning: String(e && e.message || e) };
  }
}

async function syncMaterialToStrapi(code: string) {
  if (!code) return { ok: false, warning: 'no code' };
  const port = process.env.PORT || 1337;
  try {
    const got = await getInkform(`/api/materials/${encodeURIComponent(code)}`);
    if (got.status !== 200 || !got.body?.data) return { ok: false, warning: `kernel has no material ${code}` };
    const m = got.body.data;
    const data: any = {
      code: m.code, name: m.name || m.code, supplier: m.supplier || '',
      tags: m.tags || [], aliases: m.aliases || [],
      tds: m.tds || {}, tds_version: m.tds_version || '',
      tds_doc: m.tds_doc || '', evidence: m.evidence || '',
      evidence_hash: m.evidence_hash || '',
      lifecycle_status: m.status || 'active',
    };
    const listRes = await fetch(`http://127.0.0.1:${port}/api/materials?filters[code][$eq]=${encodeURIComponent(code)}&pagination[pageSize]=1`, {
      headers: { Accept: 'application/json', Connection: 'close' },
    });
    const list: any = await listRes.json().catch(() => ({}));
    const existing = (list?.data || [])[0];
    if (existing && existing.documentId) {
      const r = await fetch(`http://127.0.0.1:${port}/api/materials/${existing.documentId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json', Connection: 'close' },
        body: JSON.stringify({ data }),
      });
      if (!r.ok) return { ok: false, warning: `Strapi PUT ${r.status}` };
      return { ok: true, action: 'updated', documentId: existing.documentId };
    }
    const r = await fetch(`http://127.0.0.1:${port}/api/materials`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json', Connection: 'close' },
      body: JSON.stringify({ data }),
    });
    if (!r.ok) return { ok: false, warning: `Strapi POST ${r.status}` };
    const created: any = await r.json().catch(() => ({}));
    return { ok: true, action: 'created', documentId: created?.data?.documentId };
  } catch (e: any) {
    return { ok: false, warning: String(e && e.message || e) };
  }
}

export default {
  async validate(ctx: any) {
    if (!(await requireAdmin(ctx))) return;
    const body = ctx.request.body || {};
    if (!body.formula) {
      return ctx.badRequest('missing `formula`');
    }
    // 校验也建一条内核记录（带 F-xxxx），这样「校验过」本身可追溯
    let stamped: any = null;
    let fid = body.formula_id || '';
    if (!fid && body.entry) {
      const created = await callInkform('/api/formulas', { ...body, who: `admin:${ctx.state.adminUser || 'unknown'}` }, ctx.state.councilRole || 'submitter');
      if (created.status === 200 && created.body?.id) {
        fid = created.body.id;
        stamped = await stampFormula(body.entry, fid, {
          verdict: created.body.verdict, state: created.body.state, validation: created.body.validation,
        });
      }
    }
    const r = await callInkform('/api/validate', body, ctx.state.councilRole || 'submitter');
    ctx.status = r.status;
    ctx.body = { ...r.body, formula_id: fid || undefined, stamped: stamped || undefined };
  },

  async publish(ctx: any) {
    if (!(await requireAdmin(ctx))) return;
    const body = ctx.request.body || {};
    if (!body.formula) {
      return ctx.badRequest('missing `formula`');
    }
    const who = `admin:${ctx.state.adminUser || 'unknown'}`;
    // 门禁走 inkform 的完整链：建配方（当场算 verdict）-> 发布（只有 pass 能过）
    const created = await callInkform('/api/formulas', { ...body, who }, ctx.state.councilRole || 'submitter');
    if (created.status !== 200 || !created.body || !created.body.id) {
      ctx.status = created.status || 500;
      ctx.body = created.body;
      return;
    }
    const fid = created.body.id;
    const pub = await callInkform('/api/formulas/' + fid + '/publish', { who }, ctx.state.councilRole || 'submitter');
    // 记回 Strapi：这条配方对应内核哪条记录（F-xxxx）+ 当前判定
    const stamped = await stampFormula(body.entry, fid, {
      verdict: created.body.verdict,
      state: (pub.body && pub.body.state) || created.body.state,
      validation: created.body.validation,
    });
    ctx.status = pub.status;
    ctx.body = { ...pub.body, id: fid, verdict: created.body.verdict, stamped };
  },

  async health(ctx: any) {
    if (!(await requireAdmin(ctx))) return;
    try {
      const res = await fetch(INKFORM_URL + '/api/health');
      ctx.body = { inkform: res.status, url: INKFORM_URL };
    } catch (e: any) {
      ctx.status = 503;
      ctx.body = { inkform: 'down', url: INKFORM_URL, error: String(e) };
    }
  },

  // 需求翻译：一句话 → 基材/工艺/固化/权重/待确认（转发内核 /api/ai/clarify）
  async clarify(ctx: any) {
    if (!(await requireAdmin(ctx))) return;
    const body = ctx.request.body || {};
    const r = await callInkform('/api/ai/clarify', body, ctx.state.councilRole || 'submitter');
    ctx.status = r.status;
    ctx.body = r.body;
  },

  // D-06 求解器：给定指标上限/类目/权重 → 反推配比（转发内核 /api/solve）
  async solve(ctx: any) {
    if (!(await requireAdmin(ctx))) return;
    const body = ctx.request.body || {};
    const r = await callInkform('/api/solve', body, ctx.state.councilRole || 'submitter');
    ctx.status = r.status;
    ctx.body = r.body;
  },

  // 给运营台下拉用：料号档案活在内核里，页面不再写死一份
  async materials(ctx: any) {
    if (!(await requireAdmin(ctx))) return;
    const r = await getInkform('/api/materials');
    ctx.status = r.status;
    ctx.body = r.body;
  },

  // 配方列表：直接读内核（配方只在 store.json，不镜像到 Strapi 集合 —— 避免两份数据打架）
  async formulas(ctx: any) {
    if (!(await requireAdmin(ctx))) return;
    const r = await getInkform('/api/formulas');
    ctx.status = r.status;
    ctx.body = r.body;
  },

  // L-04 导入确认工作台：待确认清单（只读）
  async imports(ctx: any) {
    if (!(await requireAdmin(ctx))) return;
    const r = await getInkform('/api/imports');
    ctx.status = r.status;
    ctx.body = r.body;
  },

  // L-06 原件留档：按 sha256 查原件是否在档案里（真伪校验看 tampered）
  async evidence(ctx: any) {
    if (!(await requireAdmin(ctx))) return;
    const digest = ctx.params && ctx.params.sha;
    if (!digest) return ctx.badRequest('missing sha256');
    const r = await getInkform(`/api/evidence/${encodeURIComponent(digest)}`);
    ctx.status = r.status;
    ctx.body = r.body;
  },

  // B-02 版本历史 / 逐行对比（给配方编辑页的「版本」动作与运营台用）
  async versions(ctx: any) {
    if (!(await requireAdmin(ctx))) return;
    const fid = ctx.params && (ctx.params.fid || ctx.params.id);
    if (!fid) return ctx.badRequest('missing formula id');
    const r = await getInkform(`/api/formulas/${encodeURIComponent(fid)}/versions`);
    ctx.status = r.status;
    ctx.body = r.body;
  },

  // 导入暂存：一份 datasheet -> 待确认区（绝不直连档案）
  async importStage(ctx: any) {
    if (!(await requireAdmin(ctx))) return;
    const body = ctx.request.body || {};
    if (!body.datasheet) return ctx.badRequest('missing `datasheet`');
    const r = await callInkform('/api/imports', { datasheet: body.datasheet });
    if (r.status === 200 && r.body?.staged) {
      // 同步到 Strapi 的「导入暂存」集合（内容管理器里也能看见）
      const idx = r.body.index;
      const list: any = await getInkform('/api/imports');
      const rec = (list.body?.data || []).find((x: any) => x.index === idx) || null;
      r.body = { ...r.body, synced: await syncImportRecordToStrapi(rec) };
    }
    ctx.status = r.status;
    ctx.body = r.body;
  },

  // L-10 白名单（读 / 加 / 删）
  async whitelist(ctx: any) {
    if (!(await requireAdmin(ctx))) return;
    const r = await getInkform('/api/whitelist');
    ctx.status = r.status;
    ctx.body = r.body;
  },

  async whitelistAdd(ctx: any) {
    if (!(await requireAdmin(ctx))) return;
    const body = ctx.request.body || {};
    const who = `admin:${ctx.state.adminUser || 'unknown'}`;
    const r = await callInkform('/api/whitelist', { supplier: body.supplier, who });
    ctx.status = r.status;
    ctx.body = r.body;
  },

  async whitelistRemove(ctx: any) {
    if (!(await requireAdmin(ctx))) return;
    const body = ctx.request.body || {};
    const who = `admin:${ctx.state.adminUser || 'unknown'}`;
    // 内核的删除走 HTTP DELETE（不是 POST）
    const res = await fetch(INKFORM_URL + '/api/whitelist', {
      method: 'DELETE',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ supplier: body.supplier, who }),
    });
    const text = await res.text();
    let parsed: any = null;
    try { parsed = text ? JSON.parse(text) : null; } catch { parsed = { raw: text }; }
    ctx.status = res.status;
    ctx.body = parsed;
  },

  // C-03 运行日志
  async runs(ctx: any) {
    if (!(await requireAdmin(ctx))) return;
    const r = await getInkform('/api/runs');
    ctx.status = r.status;
    ctx.body = r.body;
  },

  // E-04 字段策略（每个角色能看哪些字段）
  async roles(ctx: any) {
    if (!(await requireAdmin(ctx))) return;
    const r = await getInkform('/api/roles/policy');
    ctx.status = r.status;
    ctx.body = r.body;
  },

  // 人工确认一条暂存（必须带人名；这里用管理后台会话的邮箱）
  async importConfirm(ctx: any) {
    if (!(await requireAdmin(ctx))) return;
    const body = ctx.request.body || {};
    const idx = body.index;
    if (idx === undefined || idx === null) return ctx.badRequest('missing `index`');
    const who = `admin:${ctx.state.adminUser || 'unknown'}`;
    const r = await callInkform(`/api/imports/${idx}/confirm`, { who });
    if (r.status === 200 && r.body?.ok) {
      // 回写 Strapi 的 materials 档案（两边对齐）：拿内核最新这条料号
      const synced = await syncMaterialToStrapi(r.body.code);
      // 同步「导入暂存」集合（confirmed_by 等状态跟着更新）
      const list: any = await getInkform('/api/imports');
      const rec = (list.body?.data || []).find((x: any) => x.index === idx) || null;
      const recSync = await syncImportRecordToStrapi(rec);
      r.body = { ...r.body, synced, recordSynced: recSync };
    }
    ctx.status = r.status;
    ctx.body = r.body;
  },

  // 把内核里的一条料号写回 Strapi 的 materials（按 code 找已有 documentId，没有就新建）
  async materialsSync(ctx: any) {
    if (!(await requireAdmin(ctx))) return;
    const body = ctx.request.body || {};
    const codes = Array.isArray(body.codes) ? body.codes : (body.code ? [body.code] : null);
    if (!codes) return ctx.badRequest('missing `codes`');
    const out = [];
    for (const code of codes) out.push(await syncMaterialToStrapi(code));
    ctx.body = { ok: true, results: out };
  },
};

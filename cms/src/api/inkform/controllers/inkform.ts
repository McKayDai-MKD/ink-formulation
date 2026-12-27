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
  return true;
}

async function callInkform(path: string, payload: any) {
  const res = await fetch(INKFORM_URL + path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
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

export default {
  async validate(ctx: any) {
    if (!(await requireAdmin(ctx))) return;
    const body = ctx.request.body || {};
    if (!body.formula) {
      return ctx.badRequest('missing `formula`');
    }
    const r = await callInkform('/api/validate', body);
    ctx.status = r.status;
    ctx.body = r.body;
  },

  async publish(ctx: any) {
    if (!(await requireAdmin(ctx))) return;
    const body = ctx.request.body || {};
    if (!body.formula) {
      return ctx.badRequest('missing `formula`');
    }
    const who = `admin:${ctx.state.adminUser || 'unknown'}`;
    // 门禁走 inkform 的完整链：建配方（当场算 verdict）-> 发布（只有 pass 能过）
    const created = await callInkform('/api/formulas', { ...body, who });
    if (created.status !== 200 || !created.body || !created.body.id) {
      ctx.status = created.status || 500;
      ctx.body = created.body;
      return;
    }
    const fid = created.body.id;
    const pub = await callInkform('/api/formulas/' + fid + '/publish', { who });
    ctx.status = pub.status;
    ctx.body = { ...pub.body, id: fid, verdict: created.body.verdict };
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
};

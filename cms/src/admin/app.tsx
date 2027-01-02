/**
 * Strapi 后台扩展：
 *   1. 侧边栏注册「inkform 运营台」页面（/admin/plugins/inkform）
 *   2. 配方编辑页加两个动作：「用 inkform 校验」 / 「用 inkform 过门禁发布」
 *
 * 纪律：判定不在浏览器里做，也不在 Strapi 里做 —— 全部 POST 给 /api/inkform/*，
 * 由 inkform 内核回答；任何失败都显式显示，不吞错。
 */
import type { StrapiApp } from '@strapi/strapi/admin';
import React from 'react';
import { PuzzlePiece } from '@strapi/icons';
import InkformPage from './pages/InkformPage';
import FormulasPage from './pages/FormulasPage';
import RequestPage from './pages/RequestPage';
import ImportPage from './pages/ImportPage';
import { installInkformStyles } from './pages/inkform-shared';

function adminToken(): string {
  try {
    const raw = typeof localStorage !== 'undefined' ? localStorage.getItem('jwtToken') : '';
    if (!raw) return '';
    // Strapi 把 token JSON.stringify 后存进 localStorage；直接原样带会变成 "\"eyJ...\""
    try { return JSON.parse(raw); } catch { return raw; }
  } catch { return ''; }
}

function authHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const jwt = adminToken();
  return { Accept: 'application/json', ...(jwt ? { Authorization: `Bearer ${jwt}` } : {}), ...extra };
}

function msgOf(e: any): string {
  const d = e?.response?.data;
  if (d?.error?.message) return d.error.message;
  if (d?.reason) return d.reason;
  return e?.message || String(e);
}

async function loadEntry(docId: string) {
  const r = await fetch(`/api/formulas/${docId}?populate=*`, { headers: authHeaders() });
  const d = await r.json();
  const entry = d?.data ?? {};
  return {
    entry: { documentId: docId, name: entry.name || '' },
    name: entry.name || '',
    solutions: Array.isArray(entry.solutions) ? entry.solutions : [],
    print_type: entry.print_type || '',
    substrate: entry.substrate || '',
  };
}

const ValidateAction = (props: any) => {
  const [result, setResult] = React.useState<any>(null);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState('');

  const run = async () => {
    setBusy(true); setError(''); setResult(null);
    try {
      const docId = props?.documentId;
      if (!docId) throw new Error('请先保存这份配方，再校验');
      const payload = await loadEntry(docId);
      const r = await fetch('/api/inkform/validate', {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ ...payload, entry: payload.entry }),
      });
      const json = await r.json();
      if (!r.ok) throw new Error(json?.error?.message || JSON.stringify(json));
      setResult(json);
    } catch (e: any) {
      setError(msgOf(e));
    } finally {
      setBusy(false);
    }
  };

  return {
    label: busy ? '校验中…' : '用 inkform 校验',
    position: 'panel' as const,
    variant: 'secondary' as const,
    disabled: busy,
    onClick: run,
    dialog: {
      type: 'modal' as const,
      title: 'inkform 校验结果',
      content: (
        <div style={{ padding: 16, minWidth: 480, maxWidth: 720 }}>
          {error && <div style={{ color: '#c53030', fontSize: 13 }}>调用失败：{error}</div>}
          {result && (
            <div>
              <div style={{ fontSize: 13, marginBottom: 8 }}>
                判定：<b>{result.verdict}</b> · 覆盖率 {result.coverage_pct}%
              </div>
              <pre style={{ fontSize: 12, whiteSpace: 'pre-wrap', maxHeight: 360, overflow: 'auto', background: '#f8fafc', padding: 10, borderRadius: 6 }}>
                {JSON.stringify({
                  verdict: result.verdict,
                  coverage_pct: result.coverage_pct,
                  findings: result.findings,
                  unverified: result.unverified,
                  properties: result.properties,
                }, null, 2)}
              </pre>
            </div>
          )}
          {!result && !error && <div style={{ fontSize: 13, color: '#64748b' }}>还没有结果</div>}
        </div>
      ),
    },
  };
};

const PublishAction = (props: any) => {
  const [result, setResult] = React.useState<any>(null);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState('');

  const run = async () => {
    setBusy(true); setError(''); setResult(null);
    try {
      const docId = props?.documentId;
      if (!docId) throw new Error('请先保存这份配方，再发布');
      const payload = await loadEntry(docId);
      const r = await fetch('/api/inkform/publish', {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ ...payload, entry: payload.entry }),
      });
      const json = await r.json();
      setResult({ status: r.status, ...json });
    } catch (e: any) {
      setError(msgOf(e));
    } finally {
      setBusy(false);
    }
  };

  return {
    label: busy ? '发布中…' : '用 inkform 过门禁发布',
    position: 'header' as const,
    variant: 'primary' as const,
    disabled: busy,
    onClick: run,
    dialog: {
      type: 'modal' as const,
      title: 'inkform 发布门禁',
      content: (
        <div style={{ padding: 16, minWidth: 480, maxWidth: 720 }}>
          {error && <div style={{ color: '#c53030', fontSize: 13 }}>调用失败：{error}</div>}
          {result && (
            <div>
              <div style={{ fontSize: 13, marginBottom: 8 }}>
                结果：<b>{result.ok ? '已通过门禁' : '被门禁拦截'}</b>
                {result.status ? `（HTTP ${result.status}）` : ''}
              </div>
              {result.reason && <div style={{ fontSize: 13, color: '#b7791f' }}>{result.reason}</div>}
              {Array.isArray(result.blockers) && result.blockers.length > 0 && (
                <ul style={{ fontSize: 12, marginTop: 8 }}>
                  {result.blockers.map((b: any, i: number) => (
                    <li key={i}><b>[{b.code}]</b> {b.message} —— {b.fix}</li>
                  ))}
                </ul>
              )}
              <pre style={{ fontSize: 11, whiteSpace: 'pre-wrap', maxHeight: 240, overflow: 'auto', background: '#f8fafc', padding: 10, borderRadius: 6 }}>
                {JSON.stringify(result, null, 2)}
              </pre>
            </div>
          )}
          {!result && !error && <div style={{ fontSize: 13, color: '#64748b' }}>还没有结果</div>}
        </div>
      ),
    },
  };
};

function registerInkform(app: any) {
  // Strapi 5.68 给 customisations.bootstrap(app) 的是「能力子集」对象：
  // 只有 addComponents/addFields/addMenuLink/addReducers/addSettingsLink/
  // addSettingsLinks/getPlugin/registerHook —— **没有 registerPlugin**（那是旧版
  // 全局 app 才有的方法）。旧代码一上来调 app.registerPlugin 直接 TypeError，
  // 整个 bootstrap 中断 → 菜单永远注册不上。所以这里按能力检测，不再假设。
  try {
    if (typeof app.registerPlugin === 'function') {
      app.registerPlugin({ id: 'inkform', name: 'inkform' });
    }
    app.addMenuLink({
      to: 'plugins/inkform-request',
      id: 'inkform-request',
      icon: PuzzlePiece,
      permissions: [],
      position: 1,
      intlLabel: { id: 'inkform.request.title', defaultMessage: '需求翻译（一句话）' },
      Component: () => Promise.resolve({ default: RequestPage }),
    });
    app.addMenuLink({
      to: 'plugins/inkform-import',
      id: 'inkform-import',
      icon: PuzzlePiece,
      permissions: [],
      position: 2,
      intlLabel: { id: 'inkform.import.title', defaultMessage: '导入确认 & 白名单' },
      Component: () => Promise.resolve({ default: ImportPage }),
    });
    app.addMenuLink({
      to: 'plugins/inkform',
      id: 'inkform',
      icon: PuzzlePiece,
      permissions: [],
      position: 3,
      intlLabel: { id: 'inkform.menu.title', defaultMessage: '配方门禁（求解/校验/发布）' },
      // Strapi 5 只认 `Component`（大写）；写成 component 会被静默丢弃、菜单不出现
      Component: () => Promise.resolve({ default: InkformPage }),
    });
    app.addMenuLink({
      to: 'plugins/inkform-formulas',
      id: 'inkform-formulas',
      icon: PuzzlePiece,
      permissions: [],
      position: 4,
      intlLabel: { id: 'inkform.formulas.title', defaultMessage: '配方（内核）' },
      Component: () => Promise.resolve({ default: FormulasPage }),
    });
  } catch (e) {
    console.error('[inkform] menu registration failed', e);
  }
}

// Strapi 5 的 customisations 用对象形式最稳：直接给 {config, bootstrap}
export default {
  config: {},
  bootstrap(app: StrapiApp) {
    try { installInkformStyles(); } catch (e) { console.warn('[inkform] inject styles failed', e); }
    registerInkform(app);
    const cm: any = app.getPlugin('content-manager' as any) as any;
    const api = cm?.apis;
    if (api?.addDocumentAction) {
      api.addDocumentAction([ValidateAction, PublishAction]);
    } else {
      console.warn('[inkform] content-manager 没有 addDocumentAction，配方编辑页不会有动作按钮');
    }
  },
};

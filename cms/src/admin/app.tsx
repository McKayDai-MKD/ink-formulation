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

const VersionsAction = (props: any) => {
  const [result, setResult] = React.useState<any>(null);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState('');

  const run = async () => {
    setBusy(true); setError(''); setResult(null);
    try {
      const docId = props?.documentId;
      if (!docId) throw new Error('请先保存这份配方');
      const r = await fetch(`/api/formulas/${docId}`, { headers: authHeaders() });
      const d = await r.json();
      const entry = d?.data ?? {};
      const fid = entry.formula_id;
      if (!fid) throw new Error('这条配方还没有内核记录（先跑一次校验/发布）');
      const res = await fetch(`/api/inkform/versions/${encodeURIComponent(fid)}`, { headers: authHeaders() });
      const j = await res.json();
      if (!res.ok) throw new Error(j?.error?.message || JSON.stringify(j));
      setResult({ fid, ...j });
    } catch (e: any) {
      setError(msgOf(e));
    } finally {
      setBusy(false);
    }
  };

  return {
    label: busy ? '读取版本…' : '看版本历史',
    position: 'panel' as const,
    variant: 'secondary' as const,
    disabled: busy,
    onClick: run,
    dialog: {
      type: 'modal' as const,
      title: 'inkform 版本历史 / 逐行对比',
      content: (
        <div style={{ padding: 16, minWidth: 480, maxWidth: 720 }}>
          {error && <div style={{ color: '#c53030', fontSize: 13 }}>读取失败：{error}</div>}
          {result && (
            <div>
              <div style={{ fontSize: 13, marginBottom: 8 }}>
                内核记录 <b>{result.fid}</b> · 共 {Array.isArray(result.versions) ? result.versions.length : 0} 个版本
                {result.from_version ? ` · 对比 v${result.from_version} → v${result.to_version}` : ''}
              </div>
              {Array.isArray(result.diff) && result.diff.length > 0 ? (
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
                  <thead><tr style={{ textAlign: 'left', color: '#64748b' }}><th>料号</th><th>变化</th><th>从</th><th>到</th></tr></thead>
                  <tbody>
                    {result.diff.map((x: any, i: number) => (
                      <tr key={i} style={{ borderTop: '1px solid #e2e8f0' }}>
                        <td>{x.code}</td><td>{x.change}</td><td>{x.from ?? '—'}</td><td>{x.to ?? '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <div style={{ fontSize: 13, color: '#64748b' }}>{result.note || '两个版本之间行级没有变化'}</div>
              )}
              {Array.isArray(result.versions) && result.versions.length > 0 && (
                <pre style={{ fontSize: 11, whiteSpace: 'pre-wrap', maxHeight: 180, overflow: 'auto', background: '#f8fafc', padding: 8, borderRadius: 6, marginTop: 8 }}>
                  {JSON.stringify(result.versions, null, 2)}
                </pre>
              )}
            </div>
          )}
          {!result && !error && <div style={{ fontSize: 13, color: '#64748b' }}>还没有结果</div>}
        </div>
      ),
    },
  };
};

export default {
  config: {},
  bootstrap(app: StrapiApp) {
    app.registerPlugin({ id: 'inkform', name: 'inkform' } as any);
    app.addMenuLink({
      to: 'plugin/inkform',
      id: 'inkform',
      icon: PuzzlePiece,
      permissions: [],
      position: 3,
      intlLabel: { id: 'inkform.menu.title', defaultMessage: 'inkform 运营台' },
      // Strapi 5 只认 `Component`（大写）；写成 component 会被静默丢弃、菜单不出现
      Component: () => Promise.resolve({ default: InkformPage }),
    } as any);

    // 配方编辑页的两个动作（content-manager 5.x 的 addDocumentAction）
    const cm: any = app.getPlugin('content-manager' as any) as any;
    const api = cm?.apis;
    if (api?.addDocumentAction) {
      api.addDocumentAction([ValidateAction, PublishAction, VersionsAction]);
    } else {
      console.warn('[inkform] content-manager 没有 addDocumentAction，配方编辑页不会有动作按钮');
    }
  },
};

/**
 * 配方（内核）列表页（/admin/plugins/inkform-formulas）。
 * 直接读内核 /api/formulas —— 不镜像到 Strapi 集合，避免两份数据打架。
 */
import React, { useCallback, useEffect, useState } from 'react';
import { PageShell, Card, Badge, VerdictBadge, HealthBadge, authHeaders } from './inkform-shared';

export default function FormulasPage() {
  const [rows, setRows] = useState<any[]>([]);
  const [err, setErr] = useState('');
  const [loading, setLoading] = useState(false);
  const [health, setHealth] = useState<any>(null);

  useEffect(() => {
    (async () => {
      try {
        const r = await fetch('/api/inkform/health', { headers: authHeaders() });
        setHealth(await r.json());
      } catch { setHealth({ inkform: 'down' }); }
    })();
  }, []);

  const load = useCallback(async () => {
    setLoading(true); setErr('');
    try {
      const r = await fetch('/api/inkform/formulas', { headers: authHeaders() });
      const j = await r.json();
      if (!r.ok) throw new Error(j?.error?.message || `HTTP ${r.status}`);
      setRows(Array.isArray(j?.data) ? j.data : []);
    } catch (e: any) { setErr(String(e && e.message || e)); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { load(); }, [load]);

  const passed = rows.filter((r) => r.verdict === 'pass').length;

  return (
    <PageShell title="配方（内核）" subtitle="配方只活在内核（store.json），这里直接读内核 —— 不镜像到 Strapi 集合，避免两份数据打架。" health={health}>
      <Card
        title={`配方记录（${rows.length}）`}
        right={<button type="button" className="inkf-btn sm" onClick={load} disabled={loading}>{loading ? '加载中…' : '刷新'}</button>}
      >
        {rows.length > 0 && (
          <div className="inkf-grid" style={{ marginBottom: 12 }}>
            <div className="inkf-stat"><div className="inkf-stat-l">总配方</div><div className="inkf-stat-v">{rows.length}</div></div>
            <div className="inkf-stat"><div className="inkf-stat-l">判定通过</div><div className="inkf-stat-v" style={{ color: 'var(--inkf-ok)' }}>{passed}</div></div>
            <div className="inkf-stat"><div className="inkf-stat-l">未通过 / 待定</div><div className="inkf-stat-v" style={{ color: 'var(--inkf-warn)' }}>{rows.length - passed}</div></div>
          </div>
        )}
        {err && <div className="inkf-alert err">读不到内核：{err}</div>}
        {loading && rows.length === 0 && <div className="inkf-empty">加载中…</div>}
        {!loading && !err && rows.length === 0 && (
          <div className="inkf-empty">内核里还没有配方。去「配方门禁」建一条试算配方 → 校验 → 发布。</div>
        )}
        {rows.length > 0 && (
          <table className="inkf-table">
            <thead><tr><th>编号</th><th>名称</th><th>状态</th><th>判定</th></tr></thead>
            <tbody>
              {rows.map((r: any) => (
                <tr key={r.id}>
                  <td className="inkf-mono">{r.id}</td>
                  <td><b>{r.name}</b></td>
                  <td><Badge tone="mute">{r.state}</Badge></td>
                  <td><VerdictBadge verdict={r.verdict} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </PageShell>
  );
}

import React, { useCallback, useEffect, useState } from 'react';

function adminToken(): string {
  try {
    const ls = typeof localStorage !== 'undefined' ? localStorage.getItem('jwtToken') : '';
    if (ls) { try { return JSON.parse(ls); } catch { return ls; } }
    const cookie = (typeof document !== 'undefined' ? document.cookie : '') || '';
    const m = cookie.match(/jwtToken=([^;]+)/);
    if (m) return decodeURIComponent(m[1]);
    return '';
  } catch { return ''; }
}
function authHeaders(): Record<string, string> {
  const t = adminToken();
  return t ? { Accept: 'application/json', Authorization: `Bearer ${t}` } : { Accept: 'application/json' };
}

const Card = ({ title, children }: any) => (
  <section style={{ background: '#fff', border: '1px solid #e2e8f0', borderRadius: 8, padding: 18, marginBottom: 16 }}>
    <h2 style={{ margin: '0 0 12px', fontSize: 16 }}>{title}</h2>
    {children}
  </section>
);

export default function FormulasPage() {
  const [rows, setRows] = useState<any[]>([]);
  const [err, setErr] = useState('');
  const [loading, setLoading] = useState(false);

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

  return (
    <div style={{ padding: 24, maxWidth: 1080, margin: '0 auto' }}>
      <h1 style={{ fontSize: 20, margin: '0 0 6px' }}>配方（内核）</h1>
      <p style={{ fontSize: 13, color: '#64748b', margin: '0 0 16px' }}>
        配方只活在内核（store.json），这里直接读内核的 /api/formulas —— 不镜像到 Strapi 集合，避免两份数据打架。
        校验 / 发布 走 inkform 运营台或配方编辑页上的动作按钮。
      </p>
      <Card title={`配方记录（${rows.length}）`}>
        {err && <div style={{ color: '#c53030', fontSize: 13 }}>读不到内核：{err}</div>}
        {loading && <div style={{ fontSize: 13, color: '#64748b' }}>加载中…</div>}
        {!loading && !err && rows.length === 0 && (
          <div style={{ fontSize: 13, color: '#64748b' }}>内核里还没有配方。去「inkform 运营台」建一条试算配方 → 校验 → 发布。</div>
        )}
        {rows.length > 0 && (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
            <thead><tr style={{ textAlign: 'left', color: '#64748b' }}>
              <th style={{ padding: '6px 8px' }}>编号</th><th>名称</th><th>状态</th><th>判定</th>
            </tr></thead>
            <tbody>
              {rows.map((r: any) => (
                <tr key={r.id} style={{ borderTop: '1px solid #e2e8f0' }}>
                  <td style={{ padding: '6px 8px', fontFamily: 'ui-monospace, monospace' }}>{r.id}</td>
                  <td>{r.name}</td>
                  <td>{r.state}</td>
                  <td><b style={{ color: r.verdict === 'pass' ? '#2f855a' : (r.verdict === 'reject' ? '#c53030' : '#b7791f') }}>{r.verdict}</b></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}

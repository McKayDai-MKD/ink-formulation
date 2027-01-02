/**
 * inkform 需求翻译页（/admin/plugins/inkform-request）。
 * 角色：调墨员/销售 —— 「客户的一句话 → 技术指标草案」。
 * 输入一句话，看翻译结果（基材/印刷方式/固化/权重/待确认）。
 */
import React, { useCallback, useEffect, useState } from 'react';
import { useFetchClient } from '@strapi/strapi/admin';
import { Card, PageShell, HealthBadge, METRIC_LABEL, authHeaders, msgOf } from './inkform-shared';

export default function RequestPage() {
  const { get, post } = useFetchClient();
  const [health, setHealth] = useState<any>(null);
  const [text, setText] = useState('');
  const [result, setResult] = useState<any>(null);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    (async () => {
      try { const h = await get('/api/inkform/health', { headers: authHeaders() }); setHealth(h.data || h); }
      catch (e: any) { setHealth({ inkform: 'down' }); }
    })();
  }, [get]);

  const run = async () => {
    setErr(''); setResult(null);
    const t = text.trim();
    if (!t) { setErr('先写一句需求，例如：在PE薄膜上用水性柔印印二维码，成本要低'); return; }
    setBusy(true);
    try {
      const res = await post('/api/inkform/clarify', { text: t }, { headers: authHeaders() });
      setResult(res.data || res);
    } catch (e: any) { setErr(msgOf(e)); }
    finally { setBusy(false); }
  };

  const d = result?.draft || {};
  const tr = result?.translation || {};
  const weights = Object.entries(tr.weights || {}).filter(([, v]) => typeof v === 'number');

  return (
    <PageShell title="需求翻译（一句话 → 技术指标）">
      <div style={{ display: 'flex', justifyContent: 'flex-end', marginBottom: 8 }}>
        <HealthBadge health={health} />
      </div>

      <Card title="说一句话">
        <div style={{ display: 'flex', gap: 8 }}>
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="例如：在PE薄膜上用水性柔印印二维码，成本要低"
            style={{ flex: 1, padding: '6px 10px', border: '1px solid #cbd5e1', borderRadius: 4 }}
          />
          <button type="button" disabled={busy} onClick={run}
            style={{ padding: '6px 16px', border: 'none', borderRadius: 4, background: '#7c3aed', color: '#fff', fontWeight: 600 }}>
            {busy ? '翻译中…' : '翻译需求'}
          </button>
        </div>
        {err && <div style={{ marginTop: 8, padding: 8, background: '#fff5f5', border: '1px solid #fed7d7', borderRadius: 6, color: '#c53030', fontSize: 12 }}>{err}</div>}
      </Card>

      {result && (
        <Card title="翻译结果">
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(180px, 1fr))', gap: 8 }}>
            <Box label="基材" value={d.substrate || '—'} />
            <Box label="印刷方式" value={d.print_type || '—'} />
            <Box label="固化" value={(tr.curing || []).join(' / ') || '—'} />
            <Box label="待确认" value={String((tr.pending || []).length) + ' 条'} />
          </div>

          {weights.length > 0 && (
            <div style={{ marginTop: 12 }}>
              <div style={{ fontSize: 13, fontWeight: 600, color: '#475569' }}>权重（越大越重要）</div>
              <div style={{ marginTop: 4, fontSize: 13, color: '#475569', wordBreak: 'break-all' }}>
                {weights.map(([k, v]) => `${METRIC_LABEL[k] || k} ${v}`).join(' · ')}
              </div>
            </div>
          )}

          {(tr.spec_draft || []).length > 0 && (
            <div style={{ marginTop: 12 }}>
              <div style={{ fontSize: 13, fontWeight: 600, color: '#475569' }}>指标草案</div>
              {(tr.spec_draft || []).map((s: any, i: number) => (
                <div key={i} style={{ marginTop: 4, fontSize: 12, color: '#475569' }}>
                  · {METRIC_LABEL[s.metric] || s.metric}：{s.source ? '有来源（' + s.source + '）' : '待补来源'} ·
                  {s.computable_now ? ' 引擎能算' : ' 引擎暂不能算'}
                </div>
              ))}
            </div>
          )}

          {(tr.pending || []).length > 0 && (
            <div style={{ marginTop: 12 }}>
              <div style={{ fontSize: 13, fontWeight: 600, color: '#b7791f' }}>待确认</div>
              {(tr.pending || []).map((p: string, i: number) => (
                <div key={i} style={{ marginTop: 4, fontSize: 12, color: '#92400e' }}>· {p}</div>
              ))}
            </div>
          )}
        </Card>
      )}
    </PageShell>
  );
}

function Box({ label, value }: { label: string; value: string }) {
  return (
    <div style={{ border: '1px solid #e2e8f0', borderRadius: 6, padding: '8px 10px', background: '#f8fafc' }}>
      <div style={{ fontSize: 12, color: '#64748b' }}>{label}</div>
      <div style={{ fontSize: 15, fontWeight: 700 }}>{value}</div>
    </div>
  );
}

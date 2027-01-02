/**
 * inkform 需求翻译页（/admin/plugins/inkform-request）。
 * 角色：调墨员/销售 —— 「客户的一句话 → 技术指标草案」。
 * 输入一句话，看翻译结果（基材/印刷方式/固化/权重/待确认）。
 */
import React, { useEffect, useState } from 'react';
import { useFetchClient } from '@strapi/strapi/admin';
import { Card, PageShell, Badge, METRIC_LABEL, authHeaders, msgOf } from './inkform-shared';

const EXAMPLES = [
  '在PE薄膜上用水性柔印印二维码，成本要低',
  '帮我算一个油墨配方，能够在卫生巾上打印出二维码',
  '铝罐上UV印刷，要耐高温',
];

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
      catch { setHealth({ inkform: 'down' }); }
    })();
  }, [get]);

  const run = async (override?: string) => {
    setErr(''); setResult(null);
    const t = (override ?? text).trim();
    if (!t) { setErr('先写一句需求，例如：在PE薄膜上用水性柔印印二维码，成本要低'); return; }
    setText(t);
    setBusy(true);
    try {
      const res = await post('/api/inkform/clarify', { text: t }, { headers: authHeaders() });
      setResult(res.data || res);
    } catch (e: any) { setErr(msgOf(e)); }
    finally { setBusy(false); }
  };

  const d = result?.draft || {};
  const tr = result?.translation || {};
  const weights = Object.entries(tr.weights || {}).filter(([, v]) => typeof v === 'number') as [string, number][];
  const maxW = weights.reduce((m, [, v]) => Math.max(m, v), 0) || 1;
  const pending = (tr.pending || []) as string[];
  const specDraft = (tr.spec_draft || []) as any[];
  const curing = (tr.curing || []) as string[];
  const curingLabel: Record<string, string> = { uv: 'UV 固化', bake: '高温烘烤', corona: '电晕处理' };

  return (
    <PageShell title="需求翻译" subtitle="客户一句话 → 基材 / 印刷方式 / 固化 / 权重 / 待确认（不猜，缺什么就列什么）" health={health}>
      <Card title="说一句话" desc="用大白话说需求；系统只翻译，不替你拍板。">
        <div style={{ display: 'flex', gap: 8 }}>
          <input
            className="inkf-input"
            style={{ flex: 1, height: 38 }}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') run(); }}
            placeholder="例如：在PE薄膜上用水性柔印印二维码，成本要低"
          />
          <button type="button" className="inkf-btn primary" disabled={busy} onClick={() => run()} style={{ height: 38, padding: '0 20px' }}>
            {busy ? '翻译中…' : '翻译需求'}
          </button>
        </div>
        <div className="inkf-row" style={{ marginTop: 10 }}>
          <span className="inkf-muted" style={{ fontSize: 12 }}>试试：</span>
          {EXAMPLES.map((ex) => (
            <button key={ex} type="button" className="inkf-btn sm" onClick={() => run(ex)} disabled={busy}
              style={{ fontWeight: 500, color: 'var(--inkf-muted)' }}>{ex.length > 22 ? ex.slice(0, 22) + '…' : ex}</button>
          ))}
        </div>
        {err && <div className="inkf-alert err">{err}</div>}
      </Card>

      {result && (
        <>
          <Card title="翻译结果" desc={d.text ? `需求原文：${d.text}` : undefined}>
            <div className="inkf-grid">
              <Box label="基材" value={d.substrate || '—'} tone={d.substrate ? 'brand' : 'mute'} />
              <Box label="印刷方式" value={d.print_type || '未识别'} tone={d.print_type ? 'brand' : 'mute'} />
              <Box label="固化方式" value={curing.length ? curing.map((c) => curingLabel[c] || c).join(' / ') : '—'} tone={curing.length ? 'brand' : 'mute'} />
              <Box label="待确认" value={`${pending.length} 条`} tone={pending.length ? 'warn' : 'ok'} />
            </div>

            {weights.length > 0 && (
              <div style={{ marginTop: 18 }}>
                <div className="inkf-sec">权重（越长越重要）</div>
                {weights.sort((a, b) => b[1] - a[1]).map(([k, v]) => (
                  <div key={k} style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 8 }}>
                    <div style={{ width: 130, fontSize: 13 }}>{METRIC_LABEL[k] || k}</div>
                    <div style={{ flex: 1 }}>
                      <div className="inkf-bar"><i style={{ width: `${Math.max(4, (v / maxW) * 100)}%` }} /></div>
                    </div>
                    <div className="inkf-mono" style={{ width: 40, textAlign: 'right', color: 'var(--inkf-muted)' }}>{v.toFixed(2)}</div>
                  </div>
                ))}
              </div>
            )}
          </Card>

          {specDraft.length > 0 && (
            <Card title={`指标草案（${specDraft.length}）`} desc="从需求推导出来的指标，未核实的阈值标「待补来源」，不编。">
              <table className="inkf-table">
                <thead><tr><th>指标</th><th>权重目标</th><th>来源</th><th>引擎能算吗</th></tr></thead>
                <tbody>
                  {specDraft.map((s: any, i: number) => (
                    <tr key={i}>
                      <td><b>{METRIC_LABEL[s.metric] || s.metric}</b></td>
                      <td>{s.value ?? '—'}</td>
                      <td>{s.source ? <span className="inkf-muted" style={{ fontSize: 12 }}>{s.source}</span> : <Badge tone="warn">待补来源</Badge>}</td>
                      <td>{s.computable_now ? <Badge tone="ok">能算</Badge> : <Badge tone="mute">暂不能</Badge>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}

          {pending.length > 0 && (
            <Card title={`待确认（${pending.length}）`} desc="这些是系统不确定的，需要你补一句或确认——不许瞎猜。">
              <div className="inkf-alert warn" style={{ margin: 0, flexDirection: 'column', gap: 6 }}>
                {pending.map((p, i) => <div key={i}>· {p}</div>)}
              </div>
            </Card>
          )}
        </>
      )}
    </PageShell>
  );
}

function Box({ label, value, tone }: { label: string; value: string; tone?: 'brand' | 'mute' | 'warn' | 'ok' }) {
  const color = tone === 'warn' ? 'var(--inkf-warn)' : tone === 'ok' ? 'var(--inkf-ok)' : tone === 'brand' ? 'var(--inkf-text)' : 'var(--inkf-muted)';
  return (
    <div className="inkf-stat">
      <div className="inkf-stat-l">{label}</div>
      <div className="inkf-stat-v" style={{ fontSize: 16, color }}>{value}</div>
    </div>
  );
}

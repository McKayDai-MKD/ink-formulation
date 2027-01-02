/**
 * inkform 导入与白名单页（/admin/plugins/inkform-import）。
 * 角色：仓库/采购 —— 厂家资料入库、供应商白名单。
 */
import React, { useCallback, useEffect, useState } from 'react';
import { useFetchClient } from '@strapi/strapi/admin';
import { Card, PageShell, Badge, METRIC_LABEL, authHeaders, msgOf } from './inkform-shared';

export default function ImportPage() {
  const { get } = useFetchClient();
  const [health, setHealth] = useState<any>(null);
  const [imports, setImports] = useState<any[]>([]);
  const [whitelist, setWhitelist] = useState<string[]>([]);
  const [wlInput, setWlInput] = useState('');
  const [impCode, setImpCode] = useState('');
  const [impName, setImpName] = useState('');
  const [impSolids, setImpSolids] = useState('0.45');
  const [impVoc, setImpVoc] = useState('0.35');
  const [msg, setMsg] = useState<{ text: string; ok: boolean } | null>(null);

  const refresh = useCallback(async () => {
    try { const h = await get('/api/inkform/health', { headers: authHeaders() }); setHealth(h.data || h); } catch { setHealth({ inkform: 'down' }); }
    try { const r = await fetch('/api/inkform/imports', { headers: authHeaders() }); const j = await r.json(); setImports(Array.isArray(j?.data) ? j.data : []); } catch { setImports([]); }
    try { const r = await fetch('/api/inkform/whitelist', { headers: authHeaders() }); const j = await r.json(); setWhitelist(Array.isArray(j?.data) ? j.data : []); } catch { setWhitelist([]); }
  }, [get]);

  useEffect(() => { refresh(); }, [refresh]);

  const fields = () => {
    const out: Record<string, number> = {};
    if (impSolids !== '' && !Number.isNaN(Number(impSolids))) out.solids = Number(impSolids);
    if (impVoc !== '' && !Number.isNaN(Number(impVoc))) out.voc = Number(impVoc);
    return out;
  };

  const stage = async () => {
    setMsg(null);
    try {
      const res = await fetch('/api/inkform/imports/stage', {
        method: 'POST', headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ datasheet: { name: impName.trim(), code: impCode.trim(), fields: fields() } }),
      });
      const j = await res.json();
      if (!res.ok) { setMsg({ text: '暂存失败：' + (j?.error?.message || res.status), ok: false }); return; }
      setMsg({ text: `已暂存：${impName}（${j.decision}）—— 还需在下方点「确认入档」`, ok: true });
      await refresh();
    } catch (e: any) { setMsg({ text: '暂存失败：' + msgOf(e), ok: false }); }
  };

  const confirm = async (index: number) => {
    setMsg(null);
    try {
      const res = await fetch('/api/inkform/imports/confirm', {
        method: 'POST', headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ index }),
      });
      const j = await res.json();
      if (!res.ok) { setMsg({ text: '确认失败：' + (j?.error?.message || j?.reason || res.status), ok: false }); return; }
      setMsg({ text: `已确认并写进料号档案：${j.code || ''} ${j.name || ''}`, ok: true });
      await refresh();
    } catch (e: any) { setMsg({ text: '确认失败：' + msgOf(e), ok: false }); }
  };

  const addWl = async () => {
    const sup = wlInput.trim();
    if (!sup) return;
    try {
      const res = await fetch('/api/inkform/whitelist', {
        method: 'POST', headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ supplier: sup }),
      });
      if (res.ok) { setWlInput(''); await refresh(); }
    } catch { /* */ }
  };

  const removeWl = async (sup: string) => {
    try {
      const res = await fetch('/api/inkform/whitelist/remove', {
        method: 'POST', headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ supplier: sup }),
      });
      if (res.ok) await refresh();
    } catch { /* */ }
  };

  const pending = imports.filter((x) => !x.confirmed_by).length;

  return (
    <PageShell title="导入确认 & 供应商白名单" subtitle="厂家资料 → 待确认区 → 人工确认 → 料号档案（导入不会直接进档案）" health={health}>
      <Card
        title="导入确认工作台"
        desc="先落在待确认区，点「确认入档」才写入料号档案（确认人 = 当前管理后台账号）。"
        right={<Badge tone={pending ? 'warn' : 'mute'}>{pending ? `${pending} 条待确认` : '无待确认'}</Badge>}
      >
        <div className="inkf-field-row" style={{ marginBottom: 14 }}>
          <label className="inkf-label">料号
            <input className="inkf-input" value={impCode} onChange={(e) => setImpCode(e.target.value)} placeholder="NEW-01" style={{ width: 110 }} />
          </label>
          <label className="inkf-label">名称
            <input className="inkf-input" value={impName} onChange={(e) => setImpName(e.target.value)} placeholder="新原料名" style={{ width: 180 }} />
          </label>
          <label className="inkf-label">固含
            <input className="inkf-input" type="number" step={0.01} value={impSolids} onChange={(e) => setImpSolids(e.target.value)} style={{ width: 100 }} />
          </label>
          <label className="inkf-label">VOC
            <input className="inkf-input" type="number" step={0.01} value={impVoc} onChange={(e) => setImpVoc(e.target.value)} style={{ width: 100 }} />
          </label>
          <button type="button" className="inkf-btn primary" disabled={!impName.trim() || !impCode.trim()} onClick={stage}>暂存到待确认区</button>
        </div>

        {msg && <div className={`inkf-alert ${msg.ok ? 'ok' : 'err'}`}>{msg.text}</div>}

        {imports.length === 0 ? (
          <div className="inkf-empty">待确认区是空的 —— 上面填一条厂家资料试试。</div>
        ) : (
          <table className="inkf-table">
            <thead><tr><th>名称 / 字段</th><th>料号</th><th>判定</th><th>状态</th><th style={{ width: 100 }}></th></tr></thead>
            <tbody>
              {imports.map((x, i) => (
                <tr key={i}>
                  <td>
                    <b>{x.name}</b>
                    <div className="inkf-muted" style={{ fontSize: 12, marginTop: 2 }}>
                      {Object.entries(x.fields || {}).map(([k, v]) => `${METRIC_LABEL[k] || k} ${v}`).join(' · ') || '（无字段）'}
                    </div>
                  </td>
                  <td className="inkf-mono">{x.code || '—'}</td>
                  <td>{x.decision ? <Badge tone={x.decision === 'new' ? 'brand' : 'mute'}>{x.decision}</Badge> : '—'}</td>
                  <td>
                    {x.confirmed_by
                      ? <Badge tone="ok">已确认 · {x.confirmed_by}</Badge>
                      : <Badge tone="warn">待确认</Badge>}
                  </td>
                  <td>
                    {!x.confirmed_by && (
                      <button type="button" className="inkf-btn sm" onClick={() => confirm(x.index ?? i)}>确认入档</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <Card title="供应商白名单" desc="L-10：只有在白名单里的供应商，其料号才被认。">
        <div className="inkf-row" style={{ marginBottom: 12 }}>
          <input className="inkf-input" value={wlInput} onChange={(e) => setWlInput(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') addWl(); }} placeholder="供应商名称" style={{ width: 220 }} />
          <button type="button" className="inkf-btn primary" onClick={addWl} disabled={!wlInput.trim()}>加白名单</button>
        </div>
        {whitelist.length === 0 ? (
          <div className="inkf-empty">白名单是空的。</div>
        ) : (
          <div className="inkf-row">
            {whitelist.map((w) => (
              <span key={w} className="inkf-chip">
                {w}
                <button type="button" onClick={() => removeWl(w)} title={`移除 ${w}`}>×</button>
              </span>
            ))}
          </div>
        )}
      </Card>
    </PageShell>
  );
}

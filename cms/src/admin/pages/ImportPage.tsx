/**
 * inkform 导入与白名单页（/admin/plugins/inkform-import）。
 * 角色：仓库/采购 —— 厂家资料入库、供应商白名单。
 */
import React, { useCallback, useEffect, useState } from 'react';
import { useFetchClient } from '@strapi/strapi/admin';
import { Card, PageShell, HealthBadge, METRIC_LABEL, authHeaders, msgOf } from './inkform-shared';

export default function ImportPage() {
  const { get } = useFetchClient();
  const [health, setHealth] = useState<any>(null);
  const [imports, setImports] = useState<any[]>([]);
  const [whitelist, setWhitelist] = useState<string[]>([]);
  const [wlInput, setWlInput] = useState('');
  const [impCode, setImpCode] = useState('');
  const [impName, setImpName] = useState('');
  const [impFields, setImpFields] = useState('solids=0.45, voc=0.35');
  const [msg, setMsg] = useState('');

  const refresh = useCallback(async () => {
    try { const h = await get('/api/inkform/health', { headers: authHeaders() }); setHealth(h.data || h); } catch { setHealth({ inkform: 'down' }); }
    try { const r = await fetch('/api/inkform/imports', { headers: authHeaders() }); const j = await r.json(); setImports(Array.isArray(j?.data) ? j.data : []); } catch { setImports([]); }
    try { const r = await fetch('/api/inkform/whitelist', { headers: authHeaders() }); const j = await r.json(); setWhitelist(Array.isArray(j?.data) ? j.data : []); } catch { setWhitelist([]); }
  }, [get]);

  useEffect(() => { refresh(); }, [refresh]);

  const parseFields = (txt: string) => {
    const out: Record<string, number> = {};
    txt.split(',').forEach((kv) => {
      const [k, v] = kv.split('=').map((x) => (x || '').trim());
      if (k && v !== undefined && v !== '' && !Number.isNaN(Number(v))) out[k] = Number(v);
    });
    return out;
  };

  const stage = async () => {
    setMsg('');
    try {
      const res = await fetch('/api/inkform/imports/stage', {
        method: 'POST', headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ datasheet: { name: impName.trim(), code: impCode.trim(), fields: parseFields(impFields) } }),
      });
      const j = await res.json();
      if (!res.ok) { setMsg('暂存失败：' + (j?.error?.message || res.status)); return; }
      setMsg(`已暂存：${impName}（${j.decision}）`);
      await refresh();
    } catch (e: any) { setMsg('暂存失败：' + msgOf(e)); }
  };

  const confirm = async (index: number) => {
    setMsg('');
    try {
      const res = await fetch('/api/inkform/imports/confirm', {
        method: 'POST', headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ index }),
      });
      const j = await res.json();
      if (!res.ok) { setMsg('确认失败：' + (j?.error?.message || j?.reason || res.status)); return; }
      setMsg(`已确认并写进料号档案：${j.code || ''} ${j.name || ''}`);
      await refresh();
    } catch (e: any) { setMsg('确认失败：' + msgOf(e)); }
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

  return (
    <PageShell title="导入确认 & 供应商白名单">
      <div style={{ display: 'flex', justifyContent: 'flex-end', marginBottom: 8 }}>
        <HealthBadge health={health} />
      </div>

      <Card title="导入确认工作台（厂家资料 → 待确认区 → 人工确认 → 料号档案）">
        <div style={{ fontSize: 12, color: '#64748b', marginBottom: 8 }}>
          导入的东西不会直接进档案：先落在待确认区，点「确认」才写入（确认人 = 当前管理后台账号）。
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'end', marginBottom: 10 }}>
          <label style={{ fontSize: 13 }}>料号
            <input value={impCode} onChange={(e) => setImpCode(e.target.value)} placeholder="NEW-01"
              style={{ display: 'block', marginTop: 2, padding: '4px 8px', border: '1px solid #cbd5e1', borderRadius: 4, width: 90 }} />
          </label>
          <label style={{ fontSize: 13 }}>名称
            <input value={impName} onChange={(e) => setImpName(e.target.value)} placeholder="新原料名"
              style={{ display: 'block', marginTop: 2, padding: '4px 8px', border: '1px solid #cbd5e1', borderRadius: 4, width: 180 }} />
          </label>
          <label style={{ fontSize: 13 }}>字段（k=v, 逗号分隔）
            <input value={impFields} onChange={(e) => setImpFields(e.target.value)} placeholder="solids=0.45, voc=0.35"
              style={{ display: 'block', marginTop: 2, padding: '4px 8px', border: '1px solid #cbd5e1', borderRadius: 4, width: 240 }} />
          </label>
          <button type="button" disabled={!impName.trim() || !impCode.trim()} onClick={stage}
            style={{ padding: '6px 14px', border: 'none', borderRadius: 4, background: '#2563eb', color: '#fff', fontWeight: 600,
              opacity: (!impName.trim() || !impCode.trim()) ? 0.5 : 1 }}>暂存到待确认区</button>
        </div>
        {msg && <div style={{ fontSize: 12, marginBottom: 8, color: msg.includes('失败') ? '#c53030' : '#2f855a' }}>{msg}</div>}
        {imports.length === 0 ? (
          <div style={{ fontSize: 13, color: '#64748b' }}>待确认区是空的</div>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
            <thead><tr style={{ textAlign: 'left', color: '#64748b' }}><th style={{ padding: 4 }}>名称</th><th>料号</th><th>判定</th><th>状态</th><th></th></tr></thead>
            <tbody>
              {imports.map((x, i) => (
                <tr key={i} style={{ borderTop: '1px solid #e2e8f0' }}>
                  <td style={{ padding: 4 }}>{x.name}
                    <div style={{ fontSize: 11, color: '#64748b' }}>
                      {Object.entries(x.fields || {}).map(([k, v]) => `${METRIC_LABEL[k] || k} ${v}`).join(' · ') || '（无字段）'}
                    </div>
                  </td>
                  <td>{x.code || '—'}</td>
                  <td>{x.decision || '—'}</td>
                  <td>{x.confirmed_by ? `已确认 by ${x.confirmed_by}` : '待确认'}</td>
                  <td>{x.confirmed_by ? '' : <button type="button" onClick={() => confirm(x.index ?? i)}
                    style={{ padding: '3px 10px', border: '1px solid #2f855a', borderRadius: 4, background: '#fff', color: '#2f855a', fontSize: 12 }}>确认入档</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <Card title="供应商白名单（L-10）">
        <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 8, flexWrap: 'wrap' }}>
          <input value={wlInput} onChange={(e) => setWlInput(e.target.value)} placeholder="供应商名称"
            style={{ padding: '4px 8px', border: '1px solid #cbd5e1', borderRadius: 4, width: 200 }} />
          <button type="button" onClick={addWl}
            style={{ padding: '6px 14px', border: 'none', borderRadius: 4, background: '#2563eb', color: '#fff', fontWeight: 600 }}>加白名单</button>
        </div>
        {whitelist.length === 0 ? (
          <div style={{ fontSize: 13, color: '#64748b' }}>白名单是空的</div>
        ) : (
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {whitelist.map((w) => (
              <span key={w} style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '3px 10px', border: '1px solid #cbd5e1', borderRadius: 999, fontSize: 12 }}>
                {w}
                <button type="button" onClick={() => removeWl(w)} style={{ background: 'none', border: 'none', color: '#c53030', cursor: 'pointer' }}>×</button>
              </span>
            ))}
          </div>
        )}
      </Card>
    </PageShell>
  );
}

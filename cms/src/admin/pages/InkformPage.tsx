/**
 * inkform 运营台 —— Strapi 后台里的一个自定义页（/admin/plugins/inkform）。
 *
 * 只做一件事：把「配方提交 -> 校验 -> 发布门禁 -> 阻断项」摆在一个屏幕上。
 * 所有结论都来自 inkform 内核（经 Strapi 的 /api/inkform/* 转发），这一页
 * 不判断对错、不修补数值 —— 它只是把内核的回答展示出来。
 *
 * 失败要看得见：拿不到内核就显示「内核离线」，绝不显示假绿灯。
 */
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useFetchClient } from '@strapi/strapi/admin';

const PRINT_TYPES = ['', '凹印油墨', '柔印油墨', '网印油墨', '喷墨油墨', '水性凹印油墨'];
const SUBSTRATES = ['', '吸收性', '非吸收性'];
const VERDICT: Record<string, { label: string; color: string }> = {
  pass: { label: '通过 PASS', color: '#2f855a' },
  warn: { label: '警告 WARN', color: '#b7791f' },
  reject: { label: '拒绝 REJECT', color: '#c53030' },
  advisory: { label: '仅提示 ADVISORY', color: '#4a5568' },
};

// P1：未校验项的中文化（英文 reason → 中文）
const UNVERIFIED_CN: Record<string, string> = {
  spec_scope_unclear: '需要先声明「印刷方式 / 承印物」才能判断这条限值（没声明就套不上）',
  spec_scope_note: '这条限值只在特定承印物下适用（未声明承印物）',
  viscosity: '粘度算不了 —— 需要实测值或非线性混料模型',
  surface_tension: '表面张力算不了 —— 需要实测值或模型',
  adhesion: '附着力算不了 —— 要做物理测试',
  drying_time: '干燥时间算不了 —— 要做物理测试',
  unregistered_material: '配方里有不在料号库的料（未计入）',
  rule_without_source: '有规则没写来源，不参与判定',
};
// 求解/校验用到的指标中文名（页面显示，不让用户看英文 key）
const METRIC_LABEL: Record<string, string> = {
  voc_pct: 'VOC 质量分数', cost_per_kg: '成本', solids_pct: '固含',
  density: '密度', voc_g_per_l: 'VOC（克/升）', viscosity_s: '粘度', adhesion: '附着力',
  surface_tension_mNm: '表面张力', fine_grinding_um: '细度', dry_speed: '干燥速度',
  curing_energy_mj_cm2: '固化能量', bake_temp_c: '烘烤温度', bake_time_s: '烘烤时间',
  // 导入字段用小写短名（solids/voc/price/…）
  solids: '固含', voc: 'VOC', price: '价格', density: '密度',
};
const CATEGORY_LABEL: Record<string, string> = {
  resin: '树脂', solvent: '溶剂', pigment: '颜料', additive: '助剂',
};
const METRIC_CN: Record<string, string> = {
  viscosity: '粘度', surface_tension: '表面张力', adhesion: '附着力', drying_time: '干燥时间',
  spec_scope_unclear: '限值适用条件', spec_scope_note: '限值适用条件',
  unregistered_material: '未登记料号', rule_without_source: '无来源规则',
};

function Line({ label, value, mono }: { label: string; value: any; mono?: boolean }) {
  return (
    <div style={{ display: 'flex', gap: 12, padding: '6px 0', borderBottom: '1px solid #e2e8f0' }}>
      <div style={{ width: 160, color: '#64748b', fontSize: 13 }}>{label}</div>
      <div style={{ flex: 1, fontSize: 13, fontFamily: mono ? 'ui-monospace, monospace' : undefined, wordBreak: 'break-word' }}>
        {value === undefined || value === null || value === '' ? '—' : String(value)}
      </div>
    </div>
  );
}

function adminToken(): string {
  try {
    // Strapi 5: token 在 cookie `jwtToken` 里（不再是 localStorage）；老版在 localStorage
    const ls = typeof localStorage !== 'undefined' ? localStorage.getItem('jwtToken') : '';
    if (ls) { try { return JSON.parse(ls); } catch { return ls; } }
    const cookie = (typeof document !== 'undefined' ? document.cookie : '') || '';
    const m = cookie.match(/(?:^|;)\s*jwtToken=([^;]+)/);
    if (m) return decodeURIComponent(m[1]);
    return '';
  } catch { return ''; }
}

const authHeaders = (extra: Record<string, string> = {}): Record<string, string> => {
  const jwt = adminToken();
  return { Accept: 'application/json', ...(jwt ? { Authorization: `Bearer ${jwt}` } : {}), ...extra };
};

function msgOf(e: any): string {
  // useFetchClient 抛出的不是普通 Error：真正的信息在 e.response.data
  const d = e?.response?.data;
  if (d?.error?.message) return d.error.message;
  if (d?.reason) return d.reason;
  return e?.message || String(e);
}

function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div style={{ border: '1px solid #cbd5e1', borderRadius: 8, padding: 16, marginBottom: 16, background: '#fff' }}>
      <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 10 }}>{title}</div>
      {children}
    </div>
  );
}

export default function InkformPage() {
  const { get, post } = useFetchClient();
  const [health, setHealth] = useState<any>(null);
  const [materials, setMaterials] = useState<{ code: string; name: string; status?: string }[]>([]);
  const [lines, setLines] = useState<{ code: string; parts: string }[]>([
    { code: 'ACR60', parts: '60' },
    { code: 'TIO2', parts: '20' },
    { code: 'BAC', parts: '10' },
    { code: 'PM', parts: '10' },
  ]);
  const [name, setName] = useState('运营台试算配方');
  const [printType, setPrintType] = useState('');
  const [substrate, setSubstrate] = useState('');
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState<string>('');
  const [busy, setBusy] = useState(false);
  const [publishResult, setPublishResult] = useState<any>(null);
  const [recent, setRecent] = useState<{ id: string; title: string; state: string; verdict: string; formulaId: string; versionsCount: number; diffCount: number }[]>([]);
  const [imports, setImports] = useState<any[]>([]);
  const [whitelist, setWhitelist] = useState<string[]>([]);
  const [wlInput, setWlInput] = useState('');
  const [runs, setRuns] = useState<any[]>([]);
  const [solveVocMax, setSolveVocMax] = useState('5');
  const [solveResinMin, setSolveResinMin] = useState('0.25');
  const [solveSolventMin, setSolveSolventMin] = useState('0.2');
  const [solveCostW, setSolveCostW] = useState('1');
  const [solveResult, setSolveResult] = useState<any>(null);
  const [solveErr, setSolveErr] = useState('');
  const [reqText, setReqText] = useState('');
  const [reqResult, setReqResult] = useState<any>(null);
  const [reqErr, setReqErr] = useState('');
  const [importMsg, setImportMsg] = useState<string>('');
  const [impCode, setImpCode] = useState('');
  const [impName, setImpName] = useState('');
  const [impFields, setImpFields] = useState('solids=0.45, voc=0.35');
  const linesRef = React.useRef(lines);
  linesRef.current = lines;

  const formula = useMemo(
    () => ({
      name,
      solutions: [{ title: '主配方', lines: lines.filter((l) => l.code && l.parts !== '').map((l) => ({ material_code: l.code, parts: Number(l.parts) })) }],
    }),
    [name, lines],
  );

  const refresh = useCallback(async () => {
    try {
      const h = await get('/api/inkform/health', { headers: authHeaders() });
      setHealth(h.data || h);
    } catch (e: any) {
      setHealth({ inkform: 'down', error: msgOf(e) });
    }
    try {
      // 料号档案活在内核里：下拉从 /api/materials 动态读，不再写死
      const res = await fetch('/api/inkform/materials', { headers: authHeaders() });
      const j = await res.json();
      const list = (j?.data ?? j ?? []).map((m: any) => ({
        code: m.code, name: m.name || '', status: m.status || m.lifecycle_status || '',
      })).filter((m: any) => m.code);
      setMaterials(list);
      // 已有行如果写的料号不在档案里，保留在选项里但不丢用户输入
      setMaterials((prev) => {
        const have = new Set(list.map((x: any) => x.code));
        const extra = linesRef.current.map((l) => l.code).filter((c) => c && !have.has(c));
        return [...list, ...extra.map((c) => ({ code: c, name: '(未建档)', status: '' }))];
      });
    } catch (e: any) {
      setMaterials([]);
    }
    try {
      const wlRes = await fetch('/api/inkform/whitelist', { headers: authHeaders() });
      if (wlRes.ok) { const j = await wlRes.json(); setWhitelist(Array.isArray(j?.data) ? j.data : []); }
    } catch { /* */ }
    try {
      const rRes = await fetch('/api/inkform/runs', { headers: authHeaders() });
      if (rRes.ok) { const j = await rRes.json(); setRuns(Array.isArray(j?.data) ? j.data : []); }
    } catch { /* */ }
    try {
      const res = await fetch('/api/inkform/imports', { headers: authHeaders() });
      if (res.ok) {
        const j = await res.json();
        setImports(Array.isArray(j?.data) ? j.data : []);
      }
    } catch { /* 导入区拿不到不影响主页 */ }
    try {
      // 配方只在内核 store.json 里（不镜像到 Strapi 集合）：直接读内核
      const r = await fetch('/api/inkform/formulas', { headers: authHeaders() });
      const j = await r.json();
      const raw = Array.isArray(j?.data) ? j.data : (Array.isArray(j) ? j : []);
      const rows = raw.slice(0, 5).map((d: any) => ({
        id: d.id || '',
        title: d.name || '(未命名)',
        state: d.state || '',
        verdict: d.verdict || '',
        formulaId: d.id || '',
        versionsCount: 0,
        diffCount: 0,
      }));
      // B-02：有内核记录的，顺手问一下版本数（最多 5 个，避免拖慢）
      await Promise.all(rows.slice(0, 5).filter((r) => r.formulaId).map(async (r: any) => {
        try {
          const res = await fetch(`/api/inkform/versions/${encodeURIComponent(r.formulaId)}`, { headers: authHeaders() });
          if (res.ok) {
            const j = await res.json();
            r.versionsCount = Array.isArray(j.versions) ? j.versions.length : 0;
            r.diffCount = Array.isArray(j.diff) ? j.diff.length : 0;
          }
        } catch { /* 拿不到版本数不影响列表 */ }
      }));
      setRecent(Array.isArray(rows) ? rows : []);
    } catch {
      setRecent([]);
    }
  }, [get]);

  useEffect(() => { refresh(); }, [refresh]);

  const runClarify = async () => {
    setReqErr(''); setReqResult(null);
    const text = reqText.trim();
    if (!text) { setReqErr('先写一句需求，例如：在PE薄膜上用水性柔印印二维码，成本要低'); return; }
    setBusy(true);
    try {
      const res = await post('/api/inkform/clarify', { text }, { headers: authHeaders() });
      const body = res.data || res;
      setReqResult(body);
      // 把翻译结果自动填进上面的 printType / substrate（用户可再改）
      const d = body?.draft || {};
      if (d.print_type) setPrintType(d.print_type);
      if (d.substrate) setSubstrate(d.substrate);
    } catch (e: any) {
      setReqErr(msgOf(e));
    } finally { setBusy(false); }
  };

  const runSolve = async () => {
    setBusy(true); setSolveErr(''); setSolveResult(null);
    try {
      const metrics: any = {};
      if (solveVocMax !== '') metrics.voc_pct = { max: Number(solveVocMax) };
      const categories: any = {};
      if (solveResinMin !== '') categories.resin = { min: Number(solveResinMin) };
      if (solveSolventMin !== '') categories.solvent = { min: Number(solveSolventMin) };
      const weights: any = {};
      if (solveCostW !== '' && Number(solveCostW) > 0) weights.cost_per_kg = Number(solveCostW);
      const res = await post('/api/inkform/solve', { metrics, categories, weights }, { headers: authHeaders() });
      const body = res.data || res;
      setSolveResult(body);
      // 把解填进配方行（只留份额>1%的料，份数按百分比取整到 0.1）
      if (body && body.x) {
        const rows = Object.entries(body.x as Record<string, number>)
          .filter(([, v]) => v > 0.01)
          .map(([code, v]) => ({ code, parts: String(Math.round(v * 1000) / 10) }));
        if (rows.length) setLines(rows);
      }
    } catch (e: any) {
      setSolveErr(msgOf(e));
    } finally { setBusy(false); }
  };

  const runValidate = async () => {
    setBusy(true); setError(''); setPublishResult(null);
    try {
      const res = await post('/api/inkform/validate', { formula, print_type: printType, substrate }, { headers: authHeaders() });
      setResult(res.data || res);
    } catch (e: any) {
      setResult(null);
      setError(msgOf(e));
    } finally { setBusy(false); }
  };

  const runPublish = async () => {
    setBusy(true); setError('');
    try {
      const res = await post('/api/inkform/publish', { formula, print_type: printType, substrate }, { headers: authHeaders() });
      setPublishResult(res.data || res);
    } catch (e: any) {
      const data = e?.response?.data;
      setPublishResult(data || { ok: false, reason: msgOf(e) });
    } finally { setBusy(false); }
  };

  const parseFields = (txt: string) => {
    const out: Record<string, number> = {};
    txt.split(',').forEach((kv) => {
      const [k, v] = kv.split('=').map((x) => (x || '').trim());
      if (k && v !== undefined && v !== '' && !Number.isNaN(Number(v))) out[k] = Number(v);
    });
    return out;
  };

  const stageImport = async () => {
    setImportMsg('');
    try {
      const res = await fetch('/api/inkform/imports/stage', {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ datasheet: { name: impName.trim(), code: impCode.trim(), fields: parseFields(impFields) } }),
      });
      const j = await res.json();
      if (!res.ok) { setImportMsg('暂存失败：' + (j?.error?.message || res.status)); return; }
      setImportMsg(`已暂存：${impName}（${j.decision}）`);
      await refresh();
    } catch (e: any) { setImportMsg('暂存失败：' + msgOf(e)); }
  };

  const confirmImport = async (index: number) => {
    setImportMsg('');
    try {
      const res = await fetch('/api/inkform/imports/confirm', {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ index }),
      });
      const j = await res.json();
      if (!res.ok) { setImportMsg('确认失败：' + (j?.error?.message || j?.reason || res.status)); return; }
      setImportMsg(`已确认并写进料号档案：${j.code || ''} ${j.name || ''}`);
      await refresh();
    } catch (e: any) { setImportMsg('确认失败：' + msgOf(e)); }
  };

  const addWhitelist = async () => {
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

  const removeWhitelist = async (sup: string) => {
    try {
      const res = await fetch('/api/inkform/whitelist/remove', {
        method: 'POST', headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ supplier: sup }),
      });
      if (res.ok) await refresh();
    } catch { /* */ }
  };

  // 翻译出来的 print_type 可能不在固定列表里（如「水性柔印油墨」）→ 临时并进选项，
  // 否则 <select> 的 value 对不上 <option>，浏览器会显示成「未声明」。
  const printTypeOptions = printType && !PRINT_TYPES.includes(printType)
    ? [...PRINT_TYPES, printType] : PRINT_TYPES;

  const verdict = result?.verdict as string | undefined;
  const v = verdict ? VERDICT[verdict] || { label: verdict, color: '#4a5568' } : null;
  const unverified = (result?.unverified || []) as any[];
  // P0：未声明印刷方式/承印物 → 有些 spec 根本判不了，此时不能显示绿色「通过」
  const scopeUnclear = unverified.some((u: any) => u?.metric === 'spec_scope_unclear');
  const scopeMissing: string[] = [];
  if (!printType) scopeMissing.push('印刷方式');
  if (!substrate) scopeMissing.push('承印物');
  const showScopeWarn = scopeUnclear || (scopeMissing.length > 0);
  const findings = (result?.findings || []) as any[];
  const props = result?.properties || {};

  return (
    <div style={{ padding: 24, maxWidth: 1080, margin: '0 auto', background: '#f8fafc', minHeight: '100%' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <div>
          <div style={{ fontSize: 20, fontWeight: 700 }}>inkform 运营台</div>
          <div style={{ fontSize: 13, color: '#64748b' }}>配方校验 · 发布门禁 · 阻断项 —— 判定来自 inkform 内核，这里只展示</div>
        </div>
        <div style={{ fontSize: 12, padding: '4px 10px', borderRadius: 999, border: '1px solid #cbd5e1', color: health?.inkform === 200 ? '#2f855a' : '#c53030' }}>
          {health?.inkform === 200 ? '内核在线' : '内核离线'}
        </div>
      </div>

      <Card title="一句话需求（先翻译，再求解/校验）">
        <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
          <input
            value={reqText}
            onChange={(e) => setReqText(e.target.value)}
            placeholder="例如：在PE薄膜上用水性柔印印二维码，成本要低"
            style={{ flex: 1, minWidth: 320, padding: '6px 10px', border: '1px solid #cbd5e1', borderRadius: 4 }}
          />
          <button type="button" disabled={busy} onClick={runClarify}
            style={{ padding: '6px 16px', border: '1px solid #7c3aed', borderRadius: 4, background: '#f5f3ff', color: '#7c3aed', fontWeight: 600 }}>
            {busy ? '翻译中…' : '翻译需求'}
          </button>
        </div>
        {reqErr && <div style={{ marginTop: 8, padding: 8, background: '#fff5f5', border: '1px solid #fed7d7', borderRadius: 6, color: '#c53030', fontSize: 12 }}>翻译失败：{reqErr}</div>}
        {reqResult && (
          <div style={{ marginTop: 10, padding: 10, border: '1px solid #ddd6fe', background: '#faf5ff', borderRadius: 6, fontSize: 13 }}>
            <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap' }}>
              <span>基材：<b>{reqResult.draft?.substrate || '—'}</b></span>
              <span>印刷方式：<b>{reqResult.draft?.print_type || '—'}</b></span>
              <span>固化：<b>{(reqResult.translation?.curing || []).join('/') || '—'}</b></span>
              <span style={{ wordBreak: 'break-all' }}>权重：<b>{Object.entries(reqResult.translation?.weights || {}).filter(([, v]) => typeof v === 'number').map(([k, v]) => `${METRIC_LABEL[k] || k} ${v}`).join(' · ') || '—'}</b></span>
            </div>
            {(reqResult.translation?.pending || []).length > 0 && (
              <div style={{ marginTop: 6, color: '#92400e', fontSize: 12 }}>
                待确认：{(reqResult.translation.pending || []).slice(0, 3).join('；')}
              </div>
            )}
          </div>
        )}
      </Card>

      <Card title="配方草稿（提交前先在这里算一遍）">
        <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', marginBottom: 10 }}>
          <label style={{ fontSize: 13 }}>名称
            <input value={name} onChange={(e) => setName(e.target.value)} style={{ display: 'block', marginTop: 2, padding: '4px 8px', border: '1px solid #cbd5e1', borderRadius: 4, width: 200 }} />
          </label>
          <label style={{ fontSize: 13 }}>印刷方式
            <select value={printType} onChange={(e) => setPrintType(e.target.value)} style={{ display: 'block', marginTop: 2, padding: '4px 8px', border: '1px solid #cbd5e1', borderRadius: 4 }}>
              {printTypeOptions.map((p) => <option key={p} value={p}>{p || '（未声明）'}</option>)}
            </select>
          </label>
          <label style={{ fontSize: 13 }}>承印物
            <select value={substrate} onChange={(e) => setSubstrate(e.target.value)} style={{ display: 'block', marginTop: 2, padding: '4px 8px', border: '1px solid #cbd5e1', borderRadius: 4 }}>
              {SUBSTRATES.map((p) => <option key={p} value={p}>{p || '（未声明）'}</option>)}
            </select>
          </label>
        </div>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
          <thead>
            <tr style={{ textAlign: 'left', color: '#64748b' }}>
              <th style={{ padding: 4 }}>料号</th><th style={{ padding: 4 }}>份数</th><th />
            </tr>
          </thead>
          <tbody>
            {lines.map((l, i) => (
              <tr key={i}>
                <td style={{ padding: 4 }}>
                  <select value={l.code} onChange={(e) => setLines(lines.map((x, j) => (j === i ? { ...x, code: e.target.value } : x)))} style={{ padding: '3px 6px' }}>
                    {materials.length === 0 && <option value={l.code}>{l.code}</option>}
                    {materials.map((m) => <option key={m.code} value={m.code}>{m.code}{m.name ? ' · ' + m.name : ''}</option>)}
                  </select>
                </td>
                <td style={{ padding: 4 }}>
                  <input value={l.parts} onChange={(e) => setLines(lines.map((x, j) => (j === i ? { ...x, parts: e.target.value } : x)))} style={{ padding: '3px 6px', width: 80 }} />
                </td>
                <td style={{ padding: 4 }}>
                  <button type="button" onClick={() => setLines(lines.filter((_, j) => j !== i))} style={{ color: '#c53030', background: 'none', border: 'none', cursor: 'pointer' }}>删</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div style={{ display: 'flex', gap: 8, marginTop: 10, flexWrap: 'wrap', alignItems: 'center' }}>
          <button type="button" disabled={busy} onClick={runSolve} style={{ padding: '6px 16px', border: '1px solid #7c3aed', borderRadius: 4, background: '#f5f3ff', color: '#7c3aed', fontWeight: 600, opacity: busy ? 0.6 : 1 }}>{busy ? '求解中…' : '求解（按约束反推配比）'}</button>
          <span style={{ fontSize: 12, color: '#64748b' }}>按约束求配比；不填就当没约束</span>
        </div>
        <div style={{ display: 'flex', gap: 10, marginTop: 8, flexWrap: 'wrap', alignItems: 'end' }}>
          <label style={{ fontSize: 12 }}>指标上限
            <select value={solveVocMax} onChange={(e) => setSolveVocMax(e.target.value)} style={{ display: 'block', padding: '3px 6px', border: '1px solid #cbd5e1', borderRadius: 4, fontSize: 12 }}>
              <option value="">不限</option>
              {[5, 10, 30, 50, 75, 100].map((v) => <option key={v} value={String(v)}>VOC ≤ {v}%</option>)}
            </select>
          </label>
          <label style={{ fontSize: 12 }}>树脂最少占比
            <input type="number" min={0} max={1} step={0.05} value={solveResinMin}
              onChange={(e) => setSolveResinMin(e.target.value)} placeholder="0.25"
              style={{ display: 'block', width: 90, padding: '3px 6px', border: '1px solid #cbd5e1', borderRadius: 4, fontSize: 12 }} />
          </label>
          <label style={{ fontSize: 12 }}>溶剂最少占比
            <input type="number" min={0} max={1} step={0.05} value={solveSolventMin}
              onChange={(e) => setSolveSolventMin(e.target.value)} placeholder="0.2"
              style={{ display: 'block', width: 90, padding: '3px 6px', border: '1px solid #cbd5e1', borderRadius: 4, fontSize: 12 }} />
          </label>
          <label style={{ fontSize: 12 }}>成本权重
            <input type="number" min={0} max={1} step={0.1} value={solveCostW}
              onChange={(e) => setSolveCostW(e.target.value)} placeholder="0.5"
              style={{ display: 'block', width: 90, padding: '3px 6px', border: '1px solid #cbd5e1', borderRadius: 4, fontSize: 12 }} />
          </label>
        </div>
        {solveErr && <div style={{ marginTop: 8, padding: 8, background: '#fff5f5', border: '1px solid #fed7d7', borderRadius: 6, color: '#c53030', fontSize: 12 }}>求解失败：{solveErr}</div>}
        {solveResult && (
          <div style={{ marginTop: 10, padding: 10, border: '1px solid #ddd6fe', background: '#faf5ff', borderRadius: 6, fontSize: 13 }}>
            <div style={{ fontWeight: 600, color: solveResult.ok ? '#2f855a' : '#c53030' }}>
              {solveResult.ok ? '求解完成，已填入配方行' : '求解未满足全部约束'}
            </div>
            <div style={{ color: '#475569', fontSize: 12, marginTop: 4 }}>
              {solveResult.properties ? Object.entries(solveResult.properties).map(([k, val]) =>
                `${METRIC_LABEL[k] || k} ${typeof val === 'number' ? Math.round(val * 100) / 100 : val}`).join(' · ') : ''}
            </div>
            {Array.isArray(solveResult.violations) && solveResult.violations.length > 0 && (
              <div style={{ color: '#c53030', fontSize: 12, marginTop: 4 }}>违约：{solveResult.violations.join('；')}</div>
            )}
          </div>
        )}
        <div style={{ display: 'flex', gap: 8, marginTop: 10 }}>
          <button type="button" onClick={() => setLines([...lines, { code: 'ACR60', parts: '' }])} style={{ padding: '6px 12px', border: '1px solid #cbd5e1', borderRadius: 4, background: '#fff' }}>+ 加一行</button>
          <button type="button" disabled={busy} onClick={runValidate} style={{ padding: '6px 16px', border: 'none', borderRadius: 4, background: '#2563eb', color: '#fff', fontWeight: 600, opacity: busy ? 0.6 : 1 }}>{busy ? '计算中…' : '校验'}</button>
          <button type="button" disabled={busy} onClick={runPublish} style={{ padding: '6px 16px', border: '1px solid #2563eb', borderRadius: 4, background: '#fff', color: '#2563eb', fontWeight: 600, opacity: busy ? 0.6 : 1 }}>提交发布（过门禁）</button>
        </div>
        {error && <div style={{ marginTop: 10, padding: 10, background: '#fff5f5', border: '1px solid #fed7d7', borderRadius: 6, color: '#c53030', fontSize: 13 }}>内核调用失败：{error}</div>}
      </Card>

      {result && (
        <Card title="校验结果">
          <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 10, flexWrap: 'wrap' }}>
            <span style={{ padding: '4px 12px', borderRadius: 999, background: scopeUnclear && verdict === 'pass' ? '#6b7280' : v?.color, color: '#fff', fontWeight: 700, fontSize: 13 }}>{scopeUnclear && verdict === 'pass' ? '待定（未声明印刷方式/承印物）' : v?.label}</span>
            <span style={{ fontSize: 13, color: '#475569' }}>覆盖率 {result.coverage_pct}%</span>
            {result.snapshot?.unverified_demo && <span style={{ fontSize: 12, color: '#b7791f' }}>D0 水印：演示数据，结论不可当正式依据</span>}
          </div>
          {showScopeWarn && (
            <div style={{ marginBottom: 10, padding: 8, background: '#fffbeb', border: '1px solid #fde68a', borderRadius: 6, fontSize: 12, color: '#92400e' }}>
              ⚠ 没声明「{scopeMissing.length ? scopeMissing.join(' / ') : '印刷方式 / 承印物'}」—— GB 38507 的限值按它们分档，
              未声明时这些限值套不上（只是「没数据可判」，不是「通过了」）。请在上面选好再校验。
            </div>
          )}
          <Line label="规则/版本" value={`${result.snapshot?.rules_version || '（无）'} · engine ${result.snapshot?.engine_version || ''}`} mono />
          <Line label="输入指纹" value={result.snapshot?.input_hash} mono />
          <div style={{ marginTop: 10, fontSize: 13, fontWeight: 600, color: '#475569' }}>算出来的性质</div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(170px, 1fr))', gap: 8, marginTop: 6 }}>
            {Object.entries(props).filter(([k]) => k !== 'cannot_compute' && typeof props[k] === 'number').map(([k, val]) => (
              <div key={k} style={{ border: '1px solid #e2e8f0', borderRadius: 6, padding: '8px 10px', background: '#f8fafc' }}>
                <div style={{ fontSize: 12, color: '#64748b' }}>{METRIC_LABEL[k] || k}</div>
                <div style={{ fontSize: 16, fontWeight: 700 }}>{typeof val === 'number' ? Math.round(val * 100) / 100 : String(val)}</div>
              </div>
            ))}
          </div>
          {findings.length > 0 && (
            <>
              <div style={{ marginTop: 12, fontSize: 13, fontWeight: 600, color: '#c53030' }}>发现（{findings.length}）</div>
              {findings.map((f, i) => (
                <div key={i} style={{ marginTop: 6, padding: 8, borderLeft: '3px solid #c53030', background: '#fff5f5', fontSize: 13 }}>
                  <div><b>{f.severity}</b> {f.message}</div>
                  <div style={{ color: '#64748b', fontSize: 12 }}>{f.rule_id} · 来源：{f.source || '（无）'}</div>
                </div>
              ))}
            </>
          )}
          {unverified.length > 0 && (
            <>
              <div style={{ marginTop: 12, fontSize: 13, fontWeight: 600, color: '#b7791f' }}>未校验（{unverified.length}）—— 没算的东西不假装算过</div>
              {unverified.slice(0, 12).map((u, i) => (
                <div key={i} style={{ marginTop: 4, fontSize: 12, color: '#475569' }}>
                  · {METRIC_CN[u.metric] || u.metric}：{UNVERIFIED_CN[u.metric] || u.reason}
                  {(u.merged_count || 1) > 1 && <span style={{ color: '#94a3b8' }}>（合并了 {u.merged_count} 条同类）</span>}
                </div>
              ))}
              {unverified.length > 12 && <div style={{ fontSize: 12, color: '#64748b' }}>… 还有 {unverified.length - 12} 条</div>}
            </>
          )}
        </Card>
      )}

      {publishResult && (
        <Card title="发布结果">
          <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
            <span style={{ padding: '4px 12px', borderRadius: 999, fontWeight: 700, fontSize: 13, color: '#fff',
              background: publishResult.ok ? '#2f855a' : '#c53030' }}>
              {publishResult.ok ? '发布成功' : '被门禁拦住'}
            </span>
            {publishResult.id && <span style={{ fontSize: 13, color: '#475569' }}>配方 {publishResult.id}</span>}
            {publishResult.state && <span style={{ fontSize: 13, color: '#475569' }}>状态 {publishResult.state}</span>}
          </div>
          {publishResult.reason && <div style={{ marginTop: 6, fontSize: 13, color: '#b7791f' }}>原因：{publishResult.reason}</div>}
          {Array.isArray(publishResult.blockers) && publishResult.blockers.length > 0 && (
            <div style={{ marginTop: 8 }}>
              <div style={{ fontSize: 13, fontWeight: 600, color: '#c53030' }}>阻断项（{publishResult.blockers.length}）</div>
              {publishResult.blockers.map((b: any, i: number) => (
                <div key={i} style={{ marginTop: 4, fontSize: 12 }}>
                  <b>{b.message}</b>{b.fix ? <span style={{ color: '#64748b' }}> —— 修法：{b.fix}</span> : null}
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      <Card title="导入确认工作台（厂家资料 -> 待确认区 -> 人工确认 -> 料号档案）">
        <div style={{ fontSize: 12, color: '#64748b', marginBottom: 8 }}>
          导入的东西不会直接进档案：先落在待确认区，点「确认」才写入（确认人 = 当前管理后台账号）。
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'end', marginBottom: 10 }}>
          <label style={{ fontSize: 13 }}>料号
            <input value={impCode} onChange={(e) => setImpCode(e.target.value)} placeholder="NEW-01" style={{ display: 'block', marginTop: 2, padding: '4px 8px', border: '1px solid #cbd5e1', borderRadius: 4, width: 90 }} />
          </label>
          <label style={{ fontSize: 13 }}>名称
            <input value={impName} onChange={(e) => setImpName(e.target.value)} placeholder="新原料名" style={{ display: 'block', marginTop: 2, padding: '4px 8px', border: '1px solid #cbd5e1', borderRadius: 4, width: 180 }} />
          </label>
          <label style={{ fontSize: 13 }}>字段（k=v, 逗号分隔）
            <input value={impFields} onChange={(e) => setImpFields(e.target.value)} placeholder="solids=0.45, voc=0.35" style={{ display: 'block', marginTop: 2, padding: '4px 8px', border: '1px solid #cbd5e1', borderRadius: 4, width: 240 }} />
          </label>
          <button type="button" disabled={!impName.trim() || !impCode.trim()} onClick={stageImport} style={{ padding: '6px 14px', border: 'none', borderRadius: 4, background: '#2563eb', color: '#fff', fontWeight: 600, opacity: (!impName.trim() || !impCode.trim()) ? 0.5 : 1 }}>暂存到待确认区</button>
        </div>
        {importMsg && <div style={{ fontSize: 12, marginBottom: 8, color: importMsg.includes('失败') ? '#c53030' : '#2f855a' }}>{importMsg}</div>}
        {imports.length === 0 ? (
          <div style={{ fontSize: 13, color: '#64748b' }}>待确认区是空的</div>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
            <thead><tr style={{ textAlign: 'left', color: '#64748b' }}><th style={{ padding: 4 }}>名称</th><th>料号</th><th>判定</th><th>状态</th><th></th></tr></thead>
            <tbody>
              {imports.map((x, i) => (
                <tr key={i} style={{ borderTop: '1px solid #e2e8f0' }}>
                  <td style={{ padding: 4 }}>{x.name}<div style={{ fontSize: 11, color: '#64748b' }}>{Object.entries(x.fields || {}).map(([k, v]) => `${METRIC_LABEL[k] || k} ${v}`).join(' · ') || '（无字段）'}</div></td>
                  <td>{x.code || '—'}</td>
                  <td>{x.decision || '—'}</td>
                  <td>{x.confirmed_by ? `已确认 by ${x.confirmed_by}` : '待确认'}</td>
                  <td>{x.confirmed_by ? '' : <button type="button" onClick={() => confirmImport(x.index ?? i)} style={{ padding: '3px 10px', border: '1px solid #2f855a', borderRadius: 4, background: '#fff', color: '#2f855a', fontSize: 12 }}>确认入档</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <Card title="供应商白名单（L-10：白名单的 new/revision 免复核，conflict 仍要确认）">
        <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 8, flexWrap: 'wrap' }}>
          <input value={wlInput} onChange={(e) => setWlInput(e.target.value)} placeholder="供应商名称"
                 style={{ padding: '4px 8px', border: '1px solid #cbd5e1', borderRadius: 4, width: 200 }} />
          <button type="button" onClick={addWhitelist} style={{ padding: '6px 14px', border: 'none', borderRadius: 4, background: '#2563eb', color: '#fff', fontWeight: 600 }}>加白名单</button>
        </div>
        {whitelist.length === 0 ? (
          <div style={{ fontSize: 13, color: '#64748b' }}>白名单是空的</div>
        ) : (
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {whitelist.map((w) => (
              <span key={w} style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '3px 10px', border: '1px solid #cbd5e1', borderRadius: 999, fontSize: 12 }}>
                {w}
                <button type="button" onClick={() => removeWhitelist(w)} style={{ background: 'none', border: 'none', color: '#c53030', cursor: 'pointer' }}>×</button>
              </span>
            ))}
          </div>
        )}
      </Card>

      <Card title="运行日志（C-03：每次校验一条）">
        {runs.length === 0 ? (
          <div style={{ fontSize: 13, color: '#64748b' }}>还没有运行记录</div>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
            <thead><tr style={{ textAlign: 'left', color: '#64748b' }}><th>时间</th><th>谁</th><th>配方</th><th>判定</th><th>覆盖率</th><th>耗时</th></tr></thead>
            <tbody>
              {runs.slice(-8).reverse().map((r, i) => (
                <tr key={i} style={{ borderTop: '1px solid #e2e8f0' }}>
                  <td style={{ padding: 3 }}>{String(r.at || '').slice(11, 19)}</td>
                  <td>{r.who}</td>
                  <td>{r.name}</td>
                  <td>{r.verdict}</td>
                  <td>{r.coverage_pct}%</td>
                  <td>{r.ms != null ? r.ms + 'ms' : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <Card title="最近的配方记录">
        {recent.length === 0 ? (
          <div style={{ fontSize: 13, color: '#64748b' }}>还没有记录</div>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
            <thead><tr style={{ textAlign: 'left', color: '#64748b' }}><th style={{ padding: 4 }}>名称</th><th>状态</th><th>判定</th><th>内核记录</th><th>版本</th></tr></thead>
            <tbody>
              {recent.map((r) => (
                <tr key={r.id} style={{ borderTop: '1px solid #e2e8f0' }}>
                  <td style={{ padding: 4 }}>{r.title}</td>
                  <td>{r.state}</td>
                  <td>{r.verdict}</td>
                  <td style={{ fontFamily: 'ui-monospace, monospace', fontSize: 12, color: '#64748b' }}>{r.formulaId || '—'}</td>
                  <td style={{ fontSize: 12 }}>
                    {r.versionsCount > 0 ? `v×${r.versionsCount}` : '—'}
                    {r.diffCount > 0 ? <span style={{ color: '#b7791f' }}> · {r.diffCount} 行变动</span> : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <div style={{ marginTop: 8 }}><button type="button" onClick={refresh} style={{ fontSize: 12, padding: '4px 10px', border: '1px solid #cbd5e1', borderRadius: 4, background: '#fff' }}>刷新</button></div>
      </Card>
    </div>
  );
}

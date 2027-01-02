/**
 * inkform 配方门禁页（/admin/plugins/inkform）。
 *
 * 只做一件事：把「配方提交 -> 校验 -> 发布门禁 -> 阻断项」摆在一个屏幕上。
 * 所有结论都来自 inkform 内核（经 Strapi 的 /api/inkform/* 转发），这一页
 * 不判断对错、不修补数值 —— 它只是把内核的回答展示出来。
 *
 * 失败要看得见：拿不到内核就显示「内核离线」，绝不显示假绿灯。
 * 2027-01-02 晚：统一视觉（共用 inkform-shared 的卡片/徽章/表格样式）。
 */
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useFetchClient } from '@strapi/strapi/admin';
import {
  Card, PageShell, Badge, VerdictBadge, PRINT_TYPES, SUBSTRATES, VERDICT,
  UNVERIFIED_CN, METRIC_LABEL, METRIC_CN, authHeaders, msgOf,
} from './inkform-shared';

function Line({ label, value }: { label: string; value: any }) {
  return (
    <div style={{ display: 'flex', gap: 12, padding: '7px 0', borderBottom: '1px solid var(--inkf-border)' }}>
      <div style={{ width: 120, color: 'var(--inkf-muted)', fontSize: 12 }}>{label}</div>
      <div style={{ flex: 1, fontSize: 12, wordBreak: 'break-all' }} className="inkf-mono">
        {value === undefined || value === null || value === '' ? '—' : String(value)}
      </div>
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
  const [runs, setRuns] = useState<any[]>([]);
  const [solveVocMax, setSolveVocMax] = useState('5');
  const [solveResinMin, setSolveResinMin] = useState('0.25');
  const [solveSolventMin, setSolveSolventMin] = useState('0.2');
  const [solveCostW, setSolveCostW] = useState('1');
  const [solveResult, setSolveResult] = useState<any>(null);
  const [solveErr, setSolveErr] = useState('');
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
      const res = await fetch('/api/inkform/materials', { headers: authHeaders() });
      const j = await res.json();
      const list = (j?.data ?? j ?? []).map((m: any) => ({
        code: m.code, name: m.name || '', status: m.status || m.lifecycle_status || '',
      })).filter((m: any) => m.code);
      setMaterials(list);
      setMaterials((prev) => {
        const have = new Set(list.map((x: any) => x.code));
        const extra = linesRef.current.map((l) => l.code).filter((c) => c && !have.has(c));
        return [...list, ...extra.map((c) => ({ code: c, name: '(未建档)', status: '' }))];
      });
    } catch {
      setMaterials([]);
    }
    try {
      const rRes = await fetch('/api/inkform/runs', { headers: authHeaders() });
      if (rRes.ok) { const j = await rRes.json(); setRuns(Array.isArray(j?.data) ? j.data : []); }
    } catch { /* */ }
    try {
      const r = await fetch('/api/inkform/formulas', { headers: authHeaders() });
      const j = await r.json();
      const raw = Array.isArray(j?.data) ? j.data : (Array.isArray(j) ? j : []);
      const rows = raw.slice(0, 5).map((d: any) => ({
        id: d.id || '', title: d.name || '(未命名)', state: d.state || '', verdict: d.verdict || '',
        formulaId: d.id || '', versionsCount: 0, diffCount: 0,
      }));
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

  const printTypeOptions = printType && !PRINT_TYPES.includes(printType) ? [...PRINT_TYPES, printType] : PRINT_TYPES;

  const verdict = result?.verdict as string | undefined;
  const unverified = (result?.unverified || []) as any[];
  const scopeUnclear = unverified.some((u: any) => u?.metric === 'spec_scope_unclear');
  const scopeMissing: string[] = [];
  if (!printType) scopeMissing.push('印刷方式');
  if (!substrate) scopeMissing.push('承印物');
  const showScopeWarn = scopeUnclear || (scopeMissing.length > 0);
  const findings = (result?.findings || []) as any[];
  const props = result?.properties || {};

  return (
    <PageShell title="配方门禁" subtitle="配方草稿 → 求解 → 校验 → 发布（门禁）—— 判定来自内核，这里只展示" health={health}>
      <Card title="配方草稿" desc="提交前先在这里算一遍；求解器会按约束反推配比并填进下面的表格。">
        <div className="inkf-field-row" style={{ marginBottom: 12 }}>
          <label className="inkf-label">名称
            <input className="inkf-input" value={name} onChange={(e) => setName(e.target.value)} style={{ width: 220 }} />
          </label>
          <label className="inkf-label">印刷方式
            <select className="inkf-select" value={printType} onChange={(e) => setPrintType(e.target.value)} style={{ width: 150 }}>
              {printTypeOptions.map((p) => <option key={p} value={p}>{p || '（未声明）'}</option>)}
            </select>
          </label>
          <label className="inkf-label">承印物
            <select className="inkf-select" value={substrate} onChange={(e) => setSubstrate(e.target.value)} style={{ width: 120 }}>
              {SUBSTRATES.map((p) => <option key={p} value={p}>{p || '（未声明）'}</option>)}
            </select>
          </label>
          <div className="inkf-spacer" />
          <Badge tone={printType && substrate ? 'ok' : 'warn'}>{printType && substrate ? '已声明 scope' : '未声明 scope'}</Badge>
        </div>

        <div style={{ border: '1px solid var(--inkf-border)', borderRadius: 10, overflow: 'hidden' }}>
          <table className="inkf-table">
            <thead>
              <tr><th style={{ width: '52%' }}>料号</th><th style={{ width: 120 }}>份数</th><th style={{ width: 60 }}></th></tr>
            </thead>
            <tbody>
              {lines.map((l, i) => (
                <tr key={i}>
                  <td>
                    <select className="inkf-select" style={{ width: '100%' }} value={l.code}
                      onChange={(e) => setLines(lines.map((x, j) => (j === i ? { ...x, code: e.target.value } : x)))}>
                      {materials.length === 0 && <option value={l.code}>{l.code}</option>}
                      {materials.map((m) => <option key={m.code} value={m.code}>{m.code}{m.name ? ' · ' + m.name : ''}</option>)}
                    </select>
                  </td>
                  <td>
                    <input className="inkf-input" style={{ width: 96 }} value={l.parts}
                      onChange={(e) => setLines(lines.map((x, j) => (j === i ? { ...x, parts: e.target.value } : x)))} />
                  </td>
                  <td>
                    <button type="button" className="inkf-btn ghost-danger sm" onClick={() => setLines(lines.filter((_, j) => j !== i))}>删</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div style={{ marginTop: 10 }}>
          <button type="button" className="inkf-btn" onClick={() => setLines([...lines, { code: 'ACR60', parts: '' }])}>+ 加一行</button>
        </div>

        <div className="inkf-sec">求解器（按约束反推配比）</div>
        <div className="inkf-field-row">
          <label className="inkf-label">VOC 上限
            <select className="inkf-select" value={solveVocMax} onChange={(e) => setSolveVocMax(e.target.value)} style={{ width: 130 }}>
              <option value="">不限</option>
              {[5, 10, 30, 50, 75, 100].map((v) => <option key={v} value={String(v)}>VOC ≤ {v}%</option>)}
            </select>
          </label>
          <label className="inkf-label">树脂最少占比
            <input className="inkf-input" type="number" min={0} max={1} step={0.05} value={solveResinMin}
              onChange={(e) => setSolveResinMin(e.target.value)} style={{ width: 96 }} />
          </label>
          <label className="inkf-label">溶剂最少占比
            <input className="inkf-input" type="number" min={0} max={1} step={0.05} value={solveSolventMin}
              onChange={(e) => setSolveSolventMin(e.target.value)} style={{ width: 96 }} />
          </label>
          <label className="inkf-label">成本权重
            <input className="inkf-input" type="number" min={0} max={1} step={0.1} value={solveCostW}
              onChange={(e) => setSolveCostW(e.target.value)} style={{ width: 96 }} />
          </label>
          <button type="button" className="inkf-btn" disabled={busy} onClick={runSolve}
            style={{ borderColor: 'var(--inkf-brand)', color: 'var(--inkf-brand)' }}>{busy ? '求解中…' : '求解并填入'}</button>
        </div>
        {solveErr && <div className="inkf-alert err">求解失败：{solveErr}</div>}
        {solveResult && (
          <div className={`inkf-alert ${solveResult.ok ? 'ok' : 'err'}`} style={{ flexDirection: 'column', gap: 4 }}>
            <div><b>{solveResult.ok ? '求解完成，已填入配方行' : '求解未满足全部约束'}</b></div>
            <div style={{ fontSize: 12 }}>
              {solveResult.properties ? Object.entries(solveResult.properties).map(([k, val]) =>
                `${METRIC_LABEL[k] || k} ${typeof val === 'number' ? Math.round(val * 100) / 100 : val}`).join(' · ') : ''}
            </div>
            {Array.isArray(solveResult.violations) && solveResult.violations.length > 0 && (
              <div style={{ fontSize: 12 }}>违约：{solveResult.violations.join('；')}</div>
            )}
          </div>
        )}

        <div className="inkf-sec">校验与发布</div>
        <div className="inkf-row">
          <button type="button" className="inkf-btn primary" disabled={busy} onClick={runValidate}>{busy ? '计算中…' : '校验'}</button>
          <button type="button" className="inkf-btn" disabled={busy} onClick={runPublish}>提交发布（过门禁）</button>
          <span className="inkf-muted" style={{ fontSize: 12 }}>只有判定通过才发得出去，否则门禁会拦下并说明卡在哪。</span>
        </div>
        {error && <div className="inkf-alert err">内核调用失败：{error}</div>}
      </Card>

      {result && (
        <Card title="校验结果" right={<VerdictBadge verdict={verdict} scopeUnclear={scopeUnclear} />}>
          <div className="inkf-row" style={{ marginBottom: 12 }}>
            <div style={{ flex: 1, minWidth: 260 }}>
              <div className="inkf-row" style={{ justifyContent: 'space-between', fontSize: 12 }}>
                <span className="inkf-muted">覆盖率</span><b>{result.coverage_pct}%</b>
              </div>
              <div className="inkf-bar"><i style={{ width: `${result.coverage_pct || 0}%` }} /></div>
            </div>
            {result.snapshot?.unverified_demo && <Badge tone="warn">D0 水印：演示数据，结论不可当正式依据</Badge>}
          </div>

          {showScopeWarn && (
            <div className="inkf-alert warn">
              ⚠ 没声明「{scopeMissing.length ? scopeMissing.join(' / ') : '印刷方式 / 承印物'}」—— GB 38507 的限值按它们分档，
              未声明时这些限值套不上（只是「没数据可判」，不是「通过了」）。请在上面选好再校验。
            </div>
          )}

          <div style={{ marginTop: 10 }}>
            <Line label="规则/版本" value={`${result.snapshot?.rules_version || '（无）'} · engine ${result.snapshot?.engine_version || ''}`} />
            <Line label="输入指纹" value={result.snapshot?.input_hash} />
          </div>

          <div className="inkf-sec">算出来的性质</div>
          <div className="inkf-grid">
            {Object.entries(props).filter(([k]) => k !== 'cannot_compute' && typeof (props as any)[k] === 'number').map(([k, val]) => (
              <div key={k} className="inkf-stat">
                <div className="inkf-stat-l">{METRIC_LABEL[k] || k}</div>
                <div className="inkf-stat-v">{Math.round((val as number) * 100) / 100}</div>
              </div>
            ))}
          </div>

          {findings.length > 0 && (
            <>
              <div className="inkf-sec" style={{ color: 'var(--inkf-bad)' }}>发现（{findings.length}）</div>
              {findings.map((f, i) => (
                <div key={i} style={{ marginTop: 6, padding: '8px 10px', borderLeft: `3px solid var(--inkf-bad)`, background: 'var(--inkf-bad-soft)', borderRadius: '0 8px 8px 0', fontSize: 13 }}>
                  <div className="inkf-row"><Badge tone="bad">{f.severity}</Badge><span>{f.message}</span></div>
                  <div className="inkf-muted" style={{ fontSize: 12, marginTop: 2 }}>{f.rule_id} · 来源：{f.source || '（无）'}</div>
                </div>
              ))}
            </>
          )}

          {unverified.length > 0 && (
            <>
              <div className="inkf-sec" style={{ color: 'var(--inkf-warn)' }}>未校验（{unverified.length}）—— 没算的东西不假装算过</div>
              {unverified.slice(0, 12).map((u, i) => (
                <div key={i} style={{ marginTop: 4, fontSize: 12, color: 'var(--inkf-muted)' }}>
                  · {METRIC_CN[u.metric] || u.metric}：{UNVERIFIED_CN[u.metric] || u.reason}
                  {(u.merged_count || 1) > 1 && <span style={{ opacity: 0.7 }}>（合并了 {u.merged_count} 条同类）</span>}
                </div>
              ))}
              {unverified.length > 12 && <div className="inkf-muted" style={{ fontSize: 12 }}>… 还有 {unverified.length - 12} 条</div>}
            </>
          )}
        </Card>
      )}

      {publishResult && (
        <Card title="发布结果" right={<Badge tone={publishResult.ok ? 'ok' : 'bad'}>{publishResult.ok ? '发布成功' : '被门禁拦住'}</Badge>}>
          <div className="inkf-row" style={{ marginBottom: 8 }}>
            {publishResult.id && <span className="inkf-muted" style={{ fontSize: 13 }}>配方 <b className="inkf-mono">{publishResult.id}</b></span>}
            {publishResult.state && <span className="inkf-muted" style={{ fontSize: 13 }}>状态 {publishResult.state}</span>}
          </div>
          {publishResult.reason && <div className="inkf-alert warn" style={{ marginTop: 0 }}>原因：{publishResult.reason}</div>}
          {Array.isArray(publishResult.blockers) && publishResult.blockers.length > 0 && (
            <div style={{ marginTop: 8 }}>
              <div className="inkf-sec" style={{ color: 'var(--inkf-bad)', marginTop: 4 }}>阻断项（{publishResult.blockers.length}）</div>
              {publishResult.blockers.map((b: any, i: number) => (
                <div key={i} style={{ marginTop: 6, padding: '8px 10px', borderLeft: `3px solid var(--inkf-bad)`, background: 'var(--inkf-bad-soft)', borderRadius: '0 8px 8px 0', fontSize: 13 }}>
                  <b>{b.message}</b>{b.fix ? <span className="inkf-muted"> —— 修法：{b.fix}</span> : null}
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      <Card title={`运行日志（${runs.length}）`} desc="C-03：每次校验一条，谁在什么时候校了什么、结果如何。"
        right={<button type="button" className="inkf-btn sm" onClick={refresh}>刷新</button>}>
        {runs.length === 0 ? (
          <div className="inkf-empty">还没有运行记录 —— 点上面的「校验」就会产生一条。</div>
        ) : (
          <table className="inkf-table">
            <thead><tr><th>时间</th><th>谁</th><th>配方</th><th>判定</th><th>覆盖率</th><th>耗时</th></tr></thead>
            <tbody>
              {runs.slice(-8).reverse().map((r, i) => (
                <tr key={i}>
                  <td className="inkf-mono">{String(r.at || '').slice(11, 19) || '—'}</td>
                  <td>{r.who}</td>
                  <td>{r.name}</td>
                  <td><VerdictBadge verdict={r.verdict} /></td>
                  <td>{r.coverage_pct}%</td>
                  <td className="inkf-mono">{r.ms != null ? r.ms + 'ms' : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <Card title={`最近的配方记录（${recent.length}）`} desc="配方活在内核 store.json 里，这里直接读内核。" right={<button type="button" className="inkf-btn sm" onClick={refresh}>刷新</button>}>
        {recent.length === 0 ? (
          <div className="inkf-empty">还没有记录 —— 发布一条配方就会出现在这里。</div>
        ) : (
          <table className="inkf-table">
            <thead><tr><th>名称</th><th>状态</th><th>判定</th><th>内核记录</th><th>版本</th></tr></thead>
            <tbody>
              {recent.map((r) => (
                <tr key={r.id}>
                  <td><b>{r.title}</b></td>
                  <td><Badge tone="mute">{r.state}</Badge></td>
                  <td><VerdictBadge verdict={r.verdict} /></td>
                  <td className="inkf-mono">{r.formulaId || '—'}</td>
                  <td style={{ fontSize: 12 }}>
                    {r.versionsCount > 0 ? `v×${r.versionsCount}` : '—'}
                    {r.diffCount > 0 ? <span style={{ color: 'var(--inkf-warn)' }}> · {r.diffCount} 行变动</span> : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </PageShell>
  );
}

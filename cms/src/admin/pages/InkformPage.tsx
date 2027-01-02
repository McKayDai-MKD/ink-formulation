/**
 * inkform 配方门禁页（/admin/plugins/inkform）。
 *
 * 只做一件事：把「配方提交 -> 校验 -> 发布门禁 -> 阻断项」摆在一个屏幕上。
 * 所有结论都来自 inkform 内核（经 Strapi 的 /api/inkform/* 转发），这一页
 * 不判断对错、不修补数值 —— 它只是把内核的回答展示出来。
 * 2027-01-03：改用 Strapi 官方设计系统组件（视觉与 Content Manager 一致）。
 */
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useFetchClient } from '@strapi/strapi/admin';
import {
  Card, PageShell, Notice, LInput, VerdictBadge, Status, ProgressBar, Button,
  Flex, Box, Typography, DSTable, Tbody, Tr, Td, Th, Thead, Field,
  SingleSelect, SingleSelectOption, Badge,
  PRINT_TYPES, SUBSTRATES, VERDICT, UNVERIFIED_CN, METRIC_LABEL, METRIC_CN,
  authHeaders, msgOf,
} from './inkform-shared';

function KV({ label, value }: { label: string; value: any }) {
  return (
    <Flex gap={2} paddingTop={2} paddingBottom={2} style={{ borderBottom: '1px solid var(--strapi-neutral-200, #e5e5e5)' }}>
      <Box style={{ width: 110 }}><Typography variant="pi" textColor="neutral600">{label}</Typography></Box>
      <Box flex="1"><Typography variant="pi">{value === undefined || value === null || value === '' ? '—' : String(value)}</Typography></Box>
    </Flex>
  );
}

export default function InkformPage() {
  const { get, post } = useFetchClient();
  const [health, setHealth] = useState<any>(null);
  const [materials, setMaterials] = useState<{ code: string; name: string; status?: string }[]>([]);
  const [lines, setLines] = useState<{ code: string; parts: string }[]>([
    { code: 'ACR60', parts: '60' }, { code: 'TIO2', parts: '20' },
    { code: 'BAC', parts: '10' }, { code: 'PM', parts: '10' },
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
    try { const h = await get('/api/inkform/health', { headers: authHeaders() }); setHealth(h.data || h); }
    catch (e: any) { setHealth({ inkform: 'down', error: msgOf(e) }); }
    try {
      const res = await fetch('/api/inkform/materials', { headers: authHeaders() });
      const j = await res.json();
      const list = (j?.data ?? j ?? []).map((m: any) => ({ code: m.code, name: m.name || '', status: m.status || m.lifecycle_status || '' })).filter((m: any) => m.code);
      setMaterials(list);
      setMaterials((prev) => {
        const have = new Set(list.map((x: any) => x.code));
        const extra = linesRef.current.map((l) => l.code).filter((c) => c && !have.has(c));
        return [...list, ...extra.map((c) => ({ code: c, name: '(未建档)', status: '' }))];
      });
    } catch { setMaterials([]); }
    try {
      const rRes = await fetch('/api/inkform/runs', { headers: authHeaders() });
      if (rRes.ok) { const j = await rRes.json(); setRuns(Array.isArray(j?.data) ? j.data : []); }
    } catch { /* */ }
    try {
      const r = await fetch('/api/inkform/formulas', { headers: authHeaders() });
      const j = await r.json();
      const raw = Array.isArray(j?.data) ? j.data : (Array.isArray(j) ? j : []);
      const rows = raw.slice(0, 5).map((d: any) => ({ id: d.id || '', title: d.name || '(未命名)', state: d.state || '', verdict: d.verdict || '', formulaId: d.id || '', versionsCount: 0, diffCount: 0 }));
      await Promise.all(rows.slice(0, 5).filter((r) => r.formulaId).map(async (r: any) => {
        try {
          const res = await fetch(`/api/inkform/versions/${encodeURIComponent(r.formulaId)}`, { headers: authHeaders() });
          if (res.ok) { const j = await res.json(); r.versionsCount = Array.isArray(j.versions) ? j.versions.length : 0; r.diffCount = Array.isArray(j.diff) ? j.diff.length : 0; }
        } catch { /* */ }
      }));
      setRecent(Array.isArray(rows) ? rows : []);
    } catch { setRecent([]); }
  }, [get]);

  // 需求翻译页「带到配方门禁」会带 ?substrate=...&print_type=... 过来，这里预填
  useEffect(() => {
    try {
      const q = new URLSearchParams(window.location.search);
      const sub = q.get('substrate'); const pt = q.get('print_type');
      if (sub) setSubstrate(sub);
      if (pt && pt.trim() && !/^\(未声明\)$/.test(pt.trim())) setPrintType(pt);
    } catch { /* */ }
  }, []);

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
        const rows = Object.entries(body.x as Record<string, number>).filter(([, v]) => v > 0.01).map(([code, v]) => ({ code, parts: String(Math.round(v * 1000) / 10) }));
        if (rows.length) setLines(rows);
      }
    } catch (e: any) { setSolveErr(msgOf(e)); }
    finally { setBusy(false); }
  };

  const runValidate = async () => {
    setBusy(true); setError(''); setPublishResult(null);
    try { const res = await post('/api/inkform/validate', { formula, print_type: printType, substrate }, { headers: authHeaders() }); setResult(res.data || res); }
    catch (e: any) { setResult(null); setError(msgOf(e)); }
    finally { setBusy(false); }
  };

  const runPublish = async () => {
    setBusy(true); setError('');
    try { const res = await post('/api/inkform/publish', { formula, print_type: printType, substrate }, { headers: authHeaders() }); setPublishResult(res.data || res); }
    catch (e: any) { setPublishResult(e?.response?.data || { ok: false, reason: msgOf(e) }); }
    finally { setBusy(false); }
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
        <Flex gap={3} wrap="wrap" alignItems="flex-end" paddingBottom={3}>
          <Box style={{ minWidth: 200 }}><LInput label="名称" value={name} onChange={setName} /></Box>
          <Box>
            <Field.Root>
              <Field.Label>印刷方式</Field.Label>
              <SingleSelect value={printType === '' ? '*' : printType} onChange={(v: any) => setPrintType(String(v) === '*' ? '' : String(v))} placeholder="（未声明）">
                {printTypeOptions.map((p) => <SingleSelectOption key={p} value={p || '*'}>{p || '（未声明）'}</SingleSelectOption>)}
              </SingleSelect>
            </Field.Root>
          </Box>
          <Box>
            <Field.Root>
              <Field.Label>承印物</Field.Label>
              <SingleSelect value={substrate === '' ? '*' : substrate} onChange={(v: any) => setSubstrate(String(v) === '*' ? '' : String(v))} placeholder="（未声明）">
                {SUBSTRATES.map((p) => <SingleSelectOption key={p} value={p || '*'}>{p || '（未声明）'}</SingleSelectOption>)}
              </SingleSelect>
            </Field.Root>
          </Box>
          <Box paddingBottom={1}>
            <Status variant={printType && substrate ? 'success' : 'warning'}>{printType && substrate ? '已声明 scope' : '未声明 scope'}</Status>
          </Box>
        </Flex>

        <DSTable colCount={3}>
          <Thead>
            <Tr>
              <Th><Typography variant="sigma">料号</Typography></Th>
              <Th><Typography variant="sigma">份数</Typography></Th>
              <Th><Typography variant="sigma">操作</Typography></Th>
            </Tr>
          </Thead>
          <Tbody>
            {lines.map((l, i) => (
              <Tr key={i}>
                <Td>
                  <SingleSelect value={l.code} onChange={(v: any) => setLines(lines.map((x, j) => (j === i ? { ...x, code: String(v ?? '') } : x)))}>
                    {materials.length === 0 && <SingleSelectOption value={l.code}>{l.code}</SingleSelectOption>}
                    {materials.map((m) => <SingleSelectOption key={m.code} value={m.code}>{m.code}{m.name ? ' · ' + m.name : ''}</SingleSelectOption>)}
                  </SingleSelect>
                </Td>
                <Td>
                  <Field.Root>
                    <Field.Input type="number" value={l.parts} onChange={(e: any) => setLines(lines.map((x, j) => (j === i ? { ...x, parts: e.target.value } : x)))} />
                  </Field.Root>
                </Td>
                <Td>
                  <Button variant="ghost" size="S" onClick={() => setLines(lines.filter((_, j) => j !== i))}>删</Button>
                </Td>
              </Tr>
            ))}
          </Tbody>
        </DSTable>
        <Box paddingTop={2}>
          <Button variant="tertiary" size="S" onClick={() => setLines([...lines, { code: 'ACR60', parts: '' }])}>+ 加一行</Button>
        </Box>

        <Box paddingTop={4} paddingBottom={2}>
          <Typography variant="sigma" textColor="neutral600">求解器（按约束反推配比）</Typography>
        </Box>
        <Flex gap={3} wrap="wrap" alignItems="flex-end">
          <Box>
            <Field.Root>
              <Field.Label>VOC 上限</Field.Label>
              <SingleSelect value={solveVocMax} onChange={(v: any) => setSolveVocMax(String(v ?? ''))}>
                <SingleSelectOption value="">不限</SingleSelectOption>
                {[5, 10, 30, 50, 75, 100].map((v) => <SingleSelectOption key={v} value={String(v)}>VOC ≤ {v}%</SingleSelectOption>)}
              </SingleSelect>
            </Field.Root>
          </Box>
          <Box style={{ width: 110 }}><LInput label="树脂最少占比" value={solveResinMin} onChange={setSolveResinMin} type="number" /></Box>
          <Box style={{ width: 110 }}><LInput label="溶剂最少占比" value={solveSolventMin} onChange={setSolveSolventMin} type="number" /></Box>
          <Box style={{ width: 110 }}><LInput label="成本权重" value={solveCostW} onChange={setSolveCostW} type="number" /></Box>
          <Button variant="secondary" loading={busy} onClick={runSolve}>{busy ? '求解中…' : '求解并填入'}</Button>
        </Flex>
        {solveErr && <Box paddingTop={2}><Notice variant="danger" header="求解失败">{solveErr}</Notice></Box>}
        {solveResult && (
          <Box paddingTop={2}>
            <Notice variant={solveResult.ok ? 'success' : 'danger'} header={solveResult.ok ? '求解完成，已填入配方行' : '求解未满足全部约束'}>
              <Typography variant="pi">
                {solveResult.properties ? Object.entries(solveResult.properties).map(([k, val]) => `${METRIC_LABEL[k] || k} ${typeof val === 'number' ? Math.round(val * 100) / 100 : val}`).join(' · ') : ''}
              </Typography>
              {Array.isArray(solveResult.violations) && solveResult.violations.length > 0 && (
                <Typography variant="pi" style={{ display: 'block' }}>违约：{solveResult.violations.join('；')}</Typography>
              )}
            </Notice>
          </Box>
        )}

        <Box paddingTop={4} paddingBottom={2}>
          <Typography variant="sigma" textColor="neutral600">校验与发布</Typography>
        </Box>
        <Flex gap={2} wrap="wrap" alignItems="center">
          <Button variant="default" loading={busy} onClick={runValidate}>{busy ? '计算中…' : '校验'}</Button>
          <Button variant="secondary" disabled={busy} onClick={runPublish}>提交发布（过门禁）</Button>
          <Typography variant="pi" textColor="neutral600">只有判定通过才发得出去，否则门禁会拦下并说明卡在哪。</Typography>
        </Flex>
        {error && <Box paddingTop={2}><Notice variant="danger" header="内核调用失败">{error}</Notice></Box>}
      </Card>

      {result && (
        <Card title="校验结果" right={<VerdictBadge verdict={verdict} scopeUnclear={scopeUnclear || scopeMissing.length > 0} />}>
          <Box>
            <Flex justifyContent="space-between" paddingBottom={1}>
              <Typography variant="pi" textColor="neutral600">覆盖率</Typography>
              <Typography variant="pi" fontWeight="bold">{result.coverage_pct}%</Typography>
            </Flex>
            <ProgressBar value={result.coverage_pct || 0} size="S" />
          </Box>
          {result.snapshot?.unverified_demo && <Flex paddingTop={2}><Status variant="warning">D0 水印：演示数据，结论不可当正式依据</Status></Flex>}

          {showScopeWarn && (
            <Box paddingTop={3}>
              <Notice variant="warning" header="未声明 scope">
                没声明「{scopeMissing.length ? scopeMissing.join(' / ') : '印刷方式 / 承印物'}」—— GB 38507 的限值按它们分档，
                未声明时这些限值套不上（只是「没数据可判」，不是「通过了」）。请在上面选好再校验。
              </Notice>
            </Box>
          )}

          <Box paddingTop={3}>
            <KV label="规则/版本" value={`${result.snapshot?.rules_version || '（无）'} · engine ${result.snapshot?.engine_version || ''}`} />
            <KV label="输入指纹" value={result.snapshot?.input_hash} />
          </Box>

          <Box paddingTop={3}>
            <Typography variant="sigma" textColor="neutral600">算出来的性质</Typography>
          </Box>
          <Flex gap={2} wrap="wrap" paddingTop={2}>
            {Object.entries(props).filter(([k]) => k !== 'cannot_compute' && typeof (props as any)[k] === 'number').map(([k, val]) => (
              <Box key={k} background="neutral100" hasRadius padding={3} style={{ minWidth: 130 }}>
                <Typography variant="pi" textColor="neutral600">{METRIC_LABEL[k] || k}</Typography>
                <Typography variant="omega" fontWeight="bold">{Math.round((val as number) * 100) / 100}</Typography>
              </Box>
            ))}
          </Flex>

          {findings.length > 0 && (
            <Box paddingTop={4}>
              <Typography variant="sigma" textColor="danger600">发现（{findings.length}）</Typography>
              <Box paddingTop={2}>
                {findings.map((f, i) => (
                  <Box key={i} paddingBottom={2}>
                    <Notice variant="danger" header={String(f.severity || 'finding')}>
                      {f.message}
                      <Typography variant="pi" textColor="neutral600" style={{ display: 'block' }}>{f.rule_id} · 来源：{f.source || '（无）'}</Typography>
                    </Notice>
                  </Box>
                ))}
              </Box>
            </Box>
          )}

          {unverified.length > 0 && (
            <Box paddingTop={3}>
              <Typography variant="sigma" textColor="warning600">未校验（{unverified.length}）—— 没算的东西不假装算过</Typography>
              <Box paddingTop={2}>
                {unverified.slice(0, 12).map((u, i) => (
                  <Typography key={i} variant="pi" textColor="neutral700" style={{ display: 'block' }}>
                    · {METRIC_CN[u.metric] || u.metric}：{UNVERIFIED_CN[u.metric] || u.reason}
                    {(u.merged_count || 1) > 1 && <span style={{ color: 'var(--strapi-neutral-500, #8e8e8e)' }}>（合并了 {u.merged_count} 条同类）</span>}
                  </Typography>
                ))}
                {unverified.length > 12 && <Typography variant="pi" textColor="neutral600">… 还有 {unverified.length - 12} 条</Typography>}
              </Box>
            </Box>
          )}
        </Card>
      )}

      {publishResult && (
        <Card title="发布结果" right={<Status variant={publishResult.ok ? 'success' : 'danger'}>{publishResult.ok ? '发布成功' : '被门禁拦住'}</Status>}>
          <Flex gap={3} paddingTop={2} paddingBottom={2}>
            {publishResult.id && <Typography variant="pi" textColor="neutral600">配方 <b>{publishResult.id}</b></Typography>}
            {publishResult.state && <Typography variant="pi" textColor="neutral600">状态 {publishResult.state}</Typography>}
          </Flex>
          {publishResult.reason && <Notice variant="warning" header="原因">{publishResult.reason}</Notice>}
          {Array.isArray(publishResult.blockers) && publishResult.blockers.length > 0 && (
            <Box paddingTop={2}>
              <Typography variant="sigma" textColor="danger600">阻断项（{publishResult.blockers.length}）</Typography>
              <Box paddingTop={2}>
                {publishResult.blockers.map((b: any, i: number) => (
                  <Box key={i} paddingBottom={2}>
                    <Notice variant="danger" header={String(b.code || 'blocker')}>
                      {b.message}
                      {b.fix ? <Typography variant="pi" textColor="neutral600" style={{ display: 'block' }}>修法：{b.fix}</Typography> : null}
                    </Notice>
                  </Box>
                ))}
              </Box>
            </Box>
          )}
        </Card>
      )}

      <Card title={`运行日志（${runs.length}）`} desc="C-03：每次校验一条，谁在什么时候校了什么、结果如何。"
        right={<Button variant="tertiary" size="S" onClick={refresh}>刷新</Button>}>
        {runs.length === 0 ? (
          <Typography variant="pi" textColor="neutral600">还没有运行记录 —— 点上面的「校验」就会产生一条。</Typography>
        ) : (
          <DSTable colCount={6}>
            <Thead>
              <Tr>
                <Th><Typography variant="sigma">时间</Typography></Th>
                <Th><Typography variant="sigma">谁</Typography></Th>
                <Th><Typography variant="sigma">配方</Typography></Th>
                <Th><Typography variant="sigma">判定</Typography></Th>
                <Th><Typography variant="sigma">覆盖率</Typography></Th>
                <Th><Typography variant="sigma">耗时</Typography></Th>
              </Tr>
            </Thead>
            <Tbody>
              {runs.slice(-8).reverse().map((r, i) => (
                <Tr key={i}>
                  <Td><Typography variant="pi">{String(r.at || '').slice(11, 19) || '—'}</Typography></Td>
                  <Td><Typography variant="pi">{r.who}</Typography></Td>
                  <Td><Typography variant="pi">{r.name}</Typography></Td>
                  <Td><VerdictBadge verdict={r.verdict} /></Td>
                  <Td><Typography variant="pi">{r.coverage_pct}%</Typography></Td>
                  <Td><Typography variant="pi">{r.ms != null ? r.ms + 'ms' : '—'}</Typography></Td>
                </Tr>
              ))}
            </Tbody>
          </DSTable>
        )}
      </Card>

      <Card title={`最近的配方记录（${recent.length}）`} desc="配方活在内核 store.json 里，这里直接读内核。"
        right={<Button variant="tertiary" size="S" onClick={refresh}>刷新</Button>}>
        {recent.length === 0 ? (
          <Typography variant="pi" textColor="neutral600">还没有记录 —— 发布一条配方就会出现在这里。</Typography>
        ) : (
          <DSTable colCount={5}>
            <Thead>
              <Tr>
                <Th><Typography variant="sigma">名称</Typography></Th>
                <Th><Typography variant="sigma">状态</Typography></Th>
                <Th><Typography variant="sigma">判定</Typography></Th>
                <Th><Typography variant="sigma">内核记录</Typography></Th>
                <Th><Typography variant="sigma">版本</Typography></Th>
              </Tr>
            </Thead>
            <Tbody>
              {recent.map((r) => (
                <Tr key={r.id}>
                  <Td><Typography fontWeight="bold">{r.title}</Typography></Td>
                  <Td><Badge variant="neutral">{r.state}</Badge></Td>
                  <Td><VerdictBadge verdict={r.verdict} /></Td>
                  <Td><Typography variant="pi">{r.formulaId || '—'}</Typography></Td>
                  <Td>
                    <Typography variant="pi">
                      {r.versionsCount > 0 ? `v×${r.versionsCount}` : '—'}
                      {r.diffCount > 0 ? ` · ${r.diffCount} 行变动` : ''}
                    </Typography>
                  </Td>
                </Tr>
              ))}
            </Tbody>
          </DSTable>
        )}
      </Card>
    </PageShell>
  );
}

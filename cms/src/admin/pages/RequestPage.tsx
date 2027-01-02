/**
 * inkform 需求翻译页（/admin/plugins/inkform-request）。
 * 角色：调墨员/销售 —— 「客户的一句话 → 技术指标草案」。
 */
import React, { useEffect, useState } from 'react';
import { useFetchClient } from '@strapi/strapi/admin';
import {
  Card, PageShell, Notice, LInput, Status, Button, Flex, Box, Typography,
  ProgressBar, DSTable, Tbody, Tr, Td, Th, Thead, TableScroll, METRIC_LABEL, authHeaders, msgOf,
} from './inkform-shared';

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
        <Flex gap={2} alignItems="flex-end">
          <Box flex="1">
            <Flex gap={2} alignItems="flex-end">
              <Box flex="1"><LInput label="客户需求" value={text} onChange={setText} placeholder="例如：在PE薄膜上用水性柔印印二维码，成本要低" /></Box>
              <Button variant="default" loading={busy} onClick={() => run()}>{busy ? '翻译中…' : '翻译需求'}</Button>
            </Flex>
          </Box>
        </Flex>
        <Box paddingTop={2}>
          <Typography variant="pi" textColor="neutral600">试试：</Typography>
          {EXAMPLES.map((ex) => (
            <Box key={ex} paddingRight={2} paddingTop={1} display="inline-block">
              <Button variant="tertiary" size="S" onClick={() => run(ex)} disabled={busy}>
                {ex.length > 22 ? ex.slice(0, 22) + '…' : ex}
              </Button>
            </Box>
          ))}
        </Box>
        {err ? <Box paddingTop={2}><Notice variant="danger" header="翻译失败">{err}</Notice></Box> : null}
      </Card>

      {result && (
        <>
          <Card title="翻译结果" desc={d.text ? `需求原文：${d.text}` : undefined}
            right={<Button variant="secondary" size="S" onClick={() => {
              const q: string[] = [];
              if (d.substrate) q.push('substrate=' + encodeURIComponent(d.substrate));
              if (d.print_type) q.push('print_type=' + encodeURIComponent(d.print_type));
              window.location.href = '/admin/plugins/inkform' + (q.length ? '?' + q.join('&') : '');
            }}>带到配方门禁 →</Button>}>
            <Flex gap={4} wrap="wrap" paddingBottom={4}>
              <Stat label="基材" value={d.substrate || '—'} tone={d.substrate ? 'success' : 'neutral'} />
              <Stat label="印刷方式" value={d.print_type || '未识别'} tone={d.print_type ? 'success' : 'neutral'} />
              <Stat label="固化方式" value={curing.length ? curing.map((c) => curingLabel[c] || c).join(' / ') : '—'} tone={curing.length ? 'success' : 'neutral'} />
              <Stat label="待确认" value={`${pending.length} 条`} tone={pending.length ? 'warning' : 'success'} />
            </Flex>

            {weights.length > 0 && (
              <Box>
                <Typography variant="sigma" textColor="neutral600">权重（越长越重要）</Typography>
                {weights.sort((a, b) => b[1] - a[1]).map(([k, v]) => (
                  <Flex key={k} gap={2} alignItems="center" paddingTop={2}>
                    <Box style={{ width: 120 }}><Typography variant="pi" textColor="neutral700">{METRIC_LABEL[k] || k}</Typography></Box>
                    <Box flex="1"><ProgressBar value={Math.round((v / maxW) * 100)} size="S" /></Box>
                    <Box style={{ width: 40 }}><Typography variant="pi" textColor="neutral600" style={{ textAlign: 'right' }}>{v.toFixed(2)}</Typography></Box>
                  </Flex>
                ))}
              </Box>
            )}
          </Card>

          {specDraft.length > 0 && (
            <Card title={`指标草案（${specDraft.length}）`} desc="从需求推导出来的指标，未核实的阈值标「待补来源」，不编。">
              <TableScroll>
                <DSTable colCount={4}>
                  <Thead>
                    <Tr>
                      <Th><Typography variant="sigma">指标</Typography></Th>
                      <Th><Typography variant="sigma">权重目标</Typography></Th>
                      <Th><Typography variant="sigma">来源</Typography></Th>
                      <Th><Typography variant="sigma">引擎能算吗</Typography></Th>
                    </Tr>
                  </Thead>
                  <Tbody>
                    {specDraft.map((s: any, i: number) => (
                      <Tr key={i}>
                        <Td><Typography fontWeight="bold">{METRIC_LABEL[s.metric] || s.metric}</Typography></Td>
                        <Td><Typography variant="pi">{s.value ?? '—'}</Typography></Td>
                        <Td>{s.source ? <Typography variant="pi" textColor="neutral600">{s.source}</Typography> : <Status variant="warning">待补来源</Status>}</Td>
                        <Td>{s.computable_now ? <Status variant="success">能算</Status> : <Status variant="neutral">暂不能</Status>}</Td>
                      </Tr>
                    ))}
                  </Tbody>
                </DSTable>
              </TableScroll>
            </Card>
          )}

          {pending.length > 0 && (
            <Card title={`待确认（${pending.length}）`} desc="这些是系统不确定的，需要你补一句或确认——不许瞎猜。">
              <Notice variant="warning" header="待确认">
                {pending.map((p, i) => <div key={i}>· {p}</div>)}
              </Notice>
            </Card>
          )}
        </>
      )}
    </PageShell>
  );
}

function Stat({ label, value, tone }: { label: string; value: string; tone?: 'success' | 'neutral' | 'warning' }) {
  return (
    <Box background="neutral100" hasRadius padding={3} style={{ minWidth: 150 }}>
      <Typography variant="pi" textColor="neutral600">{label}</Typography>
      <div style={{ marginTop: 2 }}>
        {tone === 'warning'
          ? <Status variant="warning">{value}</Status>
          : tone === 'success'
            ? <Typography variant="omega" fontWeight="bold">{value}</Typography>
            : <Typography variant="omega" textColor="neutral600">{value}</Typography>}
      </div>
    </Box>
  );
}

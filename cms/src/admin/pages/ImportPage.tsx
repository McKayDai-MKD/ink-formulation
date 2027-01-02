/**
 * inkform 导入与白名单页（/admin/plugins/inkform-import）。
 * 角色：仓库/采购 —— 厂家资料入库、供应商白名单。
 * 2027-01-03：改用 Strapi 官方设计系统组件。
 */
import React, { useCallback, useEffect, useState } from 'react';
import { useFetchClient } from '@strapi/strapi/admin';
import {
  Card, PageShell, Notice, LInput, Status, Badge, Button, Flex, Box, Typography,
  DSTable, Tbody, Tr, Td, Th, Thead, METRIC_LABEL, authHeaders, msgOf,
} from './inkform-shared';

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
        right={<Badge variant={pending ? 'warning' : 'neutral'}>{pending ? `${pending} 条待确认` : '无待确认'}</Badge>}
      >
        <Flex gap={3} wrap="wrap" alignItems="flex-end" paddingBottom={3}>
          <Box><LInput label="料号" value={impCode} onChange={setImpCode} placeholder="NEW-01" /></Box>
          <Box><LInput label="名称" value={impName} onChange={setImpName} placeholder="新原料名" /></Box>
          <Box><LInput label="固含" value={impSolids} onChange={setImpSolids} type="number" /></Box>
          <Box><LInput label="VOC" value={impVoc} onChange={setImpVoc} type="number" /></Box>
          <Button variant="default" disabled={!impName.trim() || !impCode.trim()} onClick={stage}>暂存到待确认区</Button>
        </Flex>

        {msg && <Box paddingBottom={2}><Notice variant={msg.ok ? 'success' : 'danger'} header={msg.ok ? '成功' : '失败'}>{msg.text}</Notice></Box>}

        {imports.length === 0 ? (
          <Box padding={3}><Typography variant="pi" textColor="neutral600">待确认区是空的 —— 上面填一条厂家资料试试。</Typography></Box>
        ) : (
          <DSTable colCount={5}>
            <Thead>
              <Tr>
                <Th><Typography variant="sigma">名称 / 字段</Typography></Th>
                <Th><Typography variant="sigma">料号</Typography></Th>
                <Th><Typography variant="sigma">判定</Typography></Th>
                <Th><Typography variant="sigma">状态</Typography></Th>
                <Th><Typography variant="sigma">操作</Typography></Th>
              </Tr>
            </Thead>
            <Tbody>
              {imports.map((x, i) => (
                <Tr key={i}>
                  <Td>
                    <Typography fontWeight="bold">{x.name}</Typography>
                    <Typography variant="pi" textColor="neutral600">
                      {Object.entries(x.fields || {}).map(([k, v]) => `${METRIC_LABEL[k] || k} ${v}`).join(' · ') || '（无字段）'}
                    </Typography>
                  </Td>
                  <Td><Typography variant="pi">{x.code || '—'}</Typography></Td>
                  <Td>{x.decision ? <Badge variant={x.decision === 'new' ? 'primary' : 'neutral'}>{x.decision}</Badge> : '—'}</Td>
                  <Td>
                    {x.confirmed_by
                      ? <Badge variant="success">已确认 · {x.confirmed_by}</Badge>
                      : <Badge variant="warning">待确认</Badge>}
                  </Td>
                  <Td>
                    {!x.confirmed_by && (
                      <Button variant="tertiary" size="S" onClick={() => confirm(x.index ?? i)}>确认入档</Button>
                    )}
                  </Td>
                </Tr>
              ))}
            </Tbody>
          </DSTable>
        )}
      </Card>

      <Card title="供应商白名单" desc="L-10：只有在白名单里的供应商，其料号才被认。">
        <Flex gap={2} alignItems="flex-end" paddingBottom={3} wrap="wrap">
          <Box style={{ minWidth: 240 }}><LInput label="供应商名称" value={wlInput} onChange={setWlInput} placeholder="供应商名称" /></Box>
          <Button variant="default" onClick={addWl} disabled={!wlInput.trim()}>加白名单</Button>
        </Flex>
        {whitelist.length === 0 ? (
          <Typography variant="pi" textColor="neutral600">白名单是空的。</Typography>
        ) : (
          <Flex gap={2} wrap="wrap">
            {whitelist.map((w) => (
              <Box key={w} background="neutral100" hasRadius padding={2}>
                <Flex gap={1} alignItems="center">
                  <Typography variant="pi">{w}</Typography>
                  <Button variant="ghost" size="S" onClick={() => removeWl(w)}>移除</Button>
                </Flex>
              </Box>
            ))}
          </Flex>
        )}
      </Card>
    </PageShell>
  );
}

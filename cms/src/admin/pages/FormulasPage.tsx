/**
 * 配方（内核）列表页（/admin/plugins/inkform-formulas）。
 * 直接读内核 /api/formulas —— 不镜像到 Strapi 集合，避免两份数据打架。
 * 2027-01-03：改用 Strapi 官方设计系统组件。
 */
import React, { useCallback, useEffect, useState } from 'react';
import {
  PageShell, Card, Status, Badge, VerdictBadge, DSTable, Tbody, Tr, Td, Th, Thead,
  Button, Flex, Box, Typography, authHeaders,
} from './inkform-shared';

export default function FormulasPage() {
  const [rows, setRows] = useState<any[]>([]);
  const [err, setErr] = useState('');
  const [loading, setLoading] = useState(false);
  const [health, setHealth] = useState<any>(null);

  useEffect(() => {
    (async () => {
      try {
        const r = await fetch('/api/inkform/health', { headers: authHeaders() });
        setHealth(await r.json());
      } catch { setHealth({ inkform: 'down' }); }
    })();
  }, []);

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

  const passed = rows.filter((r) => r.verdict === 'pass').length;

  return (
    <PageShell title="配方（内核）" subtitle="配方只活在内核（store.json），这里直接读内核 —— 不镜像到 Strapi 集合，避免两份数据打架。" health={health}>
      <Card
        title={`配方记录（${rows.length}）`}
        right={<Button variant="tertiary" size="S" onClick={load} loading={loading}>刷新</Button>}
      >
        {rows.length > 0 && (
          <Flex gap={3} wrap="wrap" paddingBottom={3}>
            <Box background="neutral100" hasRadius padding={3} style={{ minWidth: 130 }}>
              <Typography variant="pi" textColor="neutral600">总配方</Typography>
              <Typography variant="alpha" fontWeight="bold">{rows.length}</Typography>
            </Box>
            <Box background="neutral100" hasRadius padding={3} style={{ minWidth: 130 }}>
              <Typography variant="pi" textColor="neutral600">判定通过</Typography>
              <Typography variant="alpha" fontWeight="bold" textColor="success600">{passed}</Typography>
            </Box>
            <Box background="neutral100" hasRadius padding={3} style={{ minWidth: 130 }}>
              <Typography variant="pi" textColor="neutral600">未通过 / 待定</Typography>
              <Typography variant="alpha" fontWeight="bold" textColor="warning600">{rows.length - passed}</Typography>
            </Box>
          </Flex>
        )}
        {err && <Status variant="danger">{err}</Status>}
        {loading && rows.length === 0 && <Typography variant="pi" textColor="neutral600">加载中…</Typography>}
        {!loading && !err && rows.length === 0 && (
          <Typography variant="pi" textColor="neutral600">内核里还没有配方。去「配方门禁」建一条试算配方 → 校验 → 发布。</Typography>
        )}
        {rows.length > 0 && (
          <DSTable colCount={4}>
            <Thead>
              <Tr>
                <Th><Typography variant="sigma">编号</Typography></Th>
                <Th><Typography variant="sigma">名称</Typography></Th>
                <Th><Typography variant="sigma">状态</Typography></Th>
                <Th><Typography variant="sigma">判定</Typography></Th>
              </Tr>
            </Thead>
            <Tbody>
              {rows.map((r: any) => (
                <Tr key={r.id}>
                  <Td><Typography variant="pi">{r.id}</Typography></Td>
                  <Td><Typography fontWeight="bold">{r.name}</Typography></Td>
                  <Td><Badge variant="neutral">{r.state}</Badge></Td>
                  <Td><VerdictBadge verdict={r.verdict} /></Td>
                </Tr>
              ))}
            </Tbody>
          </DSTable>
        )}
      </Card>
    </PageShell>
  );
}

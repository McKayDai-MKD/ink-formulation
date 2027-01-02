/**
 * inkform 运营台公共工具。
 *
 * 2027-01-03：改用 Strapi 官方设计系统（@strapi/design-system）—— 卡片/按钮/输入框/
 * 表格/徽章/状态/进度条/空态 全部走官方组件，视觉与 Content Manager 同一条线。
 * 这里只做「业务语义 → 官方组件」的薄适配，不再自己写 CSS 样式。
 */
import React from 'react';
import {
  Box, Flex, Typography, Field, Button, Status, ProgressBar,
  Table as DSTable, Tbody, Tr, Td, Th, Thead, Alert, EmptyStateLayout,
  SingleSelect, SingleSelectOption, Badge,
} from '@strapi/design-system';
import { Information } from '@strapi/icons';

/* ----------------------------------------------------------------------------
 * 常量 / 映射
 * -------------------------------------------------------------------------- */
export const PRINT_TYPES = ['', '凹印油墨', '柔印油墨', '网印油墨', '喷墨油墨', '水性凹印油墨'];
export const SUBSTRATES = ['', '吸收性', '非吸收性'];

export const VERDICT: Record<string, { label: string; tone: string }> = {
  pass: { label: '通过 PASS', tone: 'ok' },
  warn: { label: '警告 WARN', tone: 'warn' },
  reject: { label: '拒绝 REJECT', tone: 'bad' },
  advisory: { label: '仅提示 ADVISORY', tone: 'mute' },
};

export const UNVERIFIED_CN: Record<string, string> = {
  spec_scope_unclear: '需要先声明「印刷方式 / 承印物」才能判断这条限值（没声明就套不上）',
  spec_scope_note: '这条限值只在特定承印物下适用（未声明承印物）',
  viscosity: '粘度算不了 —— 需要实测值或非线性混料模型',
  surface_tension: '表面张力算不了 —— 需要实测值或模型',
  adhesion: '附着力算不了 —— 要做物理测试',
  drying_time: '干燥时间算不了 —— 要做物理测试',
  unregistered_material: '配方里有不在料号库的料（未计入）',
  rule_without_source: '有规则没写来源，不参与判定',
};

export const METRIC_LABEL: Record<string, string> = {
  voc_pct: 'VOC 质量分数', cost_per_kg: '成本', solids_pct: '固含',
  density: '密度', voc_g_per_l: 'VOC（克/升）', viscosity_s: '粘度', adhesion: '附着力',
  surface_tension_mNm: '表面张力', fine_grinding_um: '细度', dry_speed: '干燥速度',
  curing_energy_mj_cm2: '固化能量', bake_temp_c: '烘烤温度', bake_time_s: '烘烤时间',
  solids: '固含', voc: 'VOC', price: '价格', density_g_cm3: '密度', cost: '成本',
};

export const METRIC_CN: Record<string, string> = {
  viscosity: '粘度', surface_tension: '表面张力', adhesion: '附着力', drying_time: '干燥时间',
  spec_scope_unclear: '限值适用条件', spec_scope_note: '限值适用条件',
  unregistered_material: '未登记料号', rule_without_source: '无来源规则',
};

/* ----------------------------------------------------------------------------
 * 工具函数
 * -------------------------------------------------------------------------- */
export function adminToken(): string {
  try {
    const ls = typeof localStorage !== 'undefined' ? localStorage.getItem('jwtToken') : '';
    if (ls) { try { return JSON.parse(ls); } catch { return ls; } }
    const cookie = (typeof document !== 'undefined' ? document.cookie : '') || '';
    const m = cookie.match(/(?:^|;)\s*jwtToken=([^;]+)/);
    if (m) return decodeURIComponent(m[1]);
    return '';
  } catch { return ''; }
}

export const authHeaders = (extra: Record<string, string> = {}): Record<string, string> => {
  const jwt = adminToken();
  return { Accept: 'application/json', ...(jwt ? { Authorization: `Bearer ${jwt}` } : {}), ...extra };
};

export function msgOf(e: any): string {
  const d = e?.response?.data;
  if (d?.error?.message) return d.error.message;
  if (d?.reason) return d.reason;
  return e?.message || String(e);
}

/* ----------------------------------------------------------------------------
 * 业务语义 → 官方组件
 * -------------------------------------------------------------------------- */

/** 判定徽章：verdict → 官方 Badge（Status 在表格里会被撑成整行，所以用 Badge） */
export function VerdictBadge({ verdict, scopeUnclear }: { verdict?: string; scopeUnclear?: boolean }) {
  if (scopeUnclear && verdict === 'pass') return <Badge variant="neutral">待定（未声明印刷方式/承印物）</Badge>;
  const v = verdict ? VERDICT[verdict] : null;
  if (!v) return null;
  return <Badge variant={v.tone === 'ok' ? 'success' : v.tone === 'warn' ? 'warning' : v.tone === 'bad' ? 'danger' : 'neutral'}>{v.label}</Badge>;
}

/** 卡片：官方 Box + Flex + Typography */
export function Card({ title, desc, right, children }: { title: string; desc?: string; right?: React.ReactNode; children: React.ReactNode }) {
  return (
    <Box background="neutral0" hasRadius shadow="tableShadow" padding={6} marginBottom={4}>
      <Flex justifyContent="space-between" alignItems="flex-start" paddingBottom={3} gap={3}>
        <div>
          <Typography variant="delta" tag="h3">{title}</Typography>
          {desc ? <Typography variant="pi" textColor="neutral600">{desc}</Typography> : null}
        </div>
        {right}
      </Flex>
      {children}
    </Box>
  );
}

/** 页面外壳：标题 + 副标题 + 内核状态 */
export function PageShell({ title, subtitle, health, children }: { title: string; subtitle?: string; health?: any; children: React.ReactNode }) {
  return (
    <Box paddingTop={8} paddingBottom={8} paddingLeft={8} paddingRight={8}>
      <Box paddingBottom={4}>
        <Flex justifyContent="space-between" alignItems="center" gap={4} paddingBottom={1}>
          <Typography variant="alpha" tag="h1">{title}</Typography>
          <HealthBadge health={health} />
        </Flex>
        <Typography variant="omega" textColor="neutral600">
          {subtitle || '判定来自 inkform 内核 —— 这一页只把内核的回答展示出来，不判断对错。'}
        </Typography>
      </Box>
      {children}
    </Box>
  );
}

/** 内核在线/离线 */
export function HealthBadge({ health }: { health: any }) {
  const on = health?.inkform === 200;
  return <Status variant={on ? 'success' : 'danger'}>{on ? '内核在线' : '内核离线'}</Status>;
}

/** 空态：官方 EmptyStateLayout */
export function Empty({ text }: { text: string }) {
  return (
    <Box padding={6}>
      <EmptyStateLayout icon={<Information />} content={text} />
    </Box>
  );
}

/** 提示条：官方 Alert */
export function Notice({ variant = 'default', header, children }: { variant?: 'success' | 'danger' | 'default' | 'warning'; header?: string; children: React.ReactNode }) {
  return (
    <Box paddingBottom={3}>
      <Alert variant={variant} title={header} closeLabel="关闭">{children}</Alert>
    </Box>
  );
}

/** 带标签输入框：官方 Field */
export function LInput({ label, value, onChange, placeholder, type = 'text' }: { label: string; value: string; onChange: (v: string) => void; placeholder?: string; type?: string }) {
  return (
    <Field.Root>
      <Field.Label>{label}</Field.Label>
      <Field.Input type={type} value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} />
    </Field.Root>
  );
}

export { DSTable, Tbody, Tr, Td, Th, Thead, ProgressBar, Button, Flex, Box, Typography, Status, Alert, Field, SingleSelect, SingleSelectOption, Badge };

/** 表格横向滚动包裹（Content Manager 的表格永远包在滚动容器里） */
export function TableScroll({ children }: { children: React.ReactNode }) {
  return <div style={{ overflowX: 'auto' }}>{children}</div>;
}

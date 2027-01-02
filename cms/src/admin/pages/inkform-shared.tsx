/**
 * inkform 运营台公共工具（2027-01-02 拆页时抽出）。
 * 每个页面都从这拿 authHeaders / 中文映射 / Card 等，避免 4 个页面各抄一份。
 */
import React from 'react';

export const PRINT_TYPES = ['', '凹印油墨', '柔印油墨', '网印油墨', '喷墨油墨', '水性凹印油墨'];
export const SUBSTRATES = ['', '吸收性', '非吸收性'];

export const VERDICT: Record<string, { label: string; color: string }> = {
  pass: { label: '通过 PASS', color: '#2f855a' },
  warn: { label: '警告 WARN', color: '#b7791f' },
  reject: { label: '拒绝 REJECT', color: '#c53030' },
  advisory: { label: '仅提示 ADVISORY', color: '#4a5568' },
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
  solids: '固含', voc: 'VOC', price: '价格',
};

export const METRIC_CN: Record<string, string> = {
  viscosity: '粘度', surface_tension: '表面张力', adhesion: '附着力', drying_time: '干燥时间',
  spec_scope_unclear: '限值适用条件', spec_scope_note: '限值适用条件',
  unregistered_material: '未登记料号', rule_without_source: '无来源规则',
};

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

export function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div style={{ border: '1px solid #cbd5e1', borderRadius: 8, padding: 16, marginBottom: 16, background: '#fff' }}>
      <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 10 }}>{title}</div>
      {children}
    </div>
  );
}

export function PageShell({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div style={{ padding: 24, maxWidth: 1080, margin: '0 auto', background: '#f8fafc', minHeight: '100%' }}>
      <div style={{ fontSize: 20, fontWeight: 700, marginBottom: 4 }}>{title}</div>
      <div style={{ fontSize: 13, color: '#64748b', marginBottom: 16 }}>
        判定来自 inkform 内核 —— 这一页只把内核的回答展示出来，不判断对错。
      </div>
      {children}
    </div>
  );
}

export function HealthBadge({ health }: { health: any }) {
  return (
    <div style={{ fontSize: 12, padding: '4px 10px', borderRadius: 999, border: '1px solid #cbd5e1',
      color: health?.inkform === 200 ? '#2f855a' : '#c53030' }}>
      {health?.inkform === 200 ? '内核在线' : '内核离线'}
    </div>
  );
}

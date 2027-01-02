/**
 * inkform 运营台公共工具（2027-01-02 拆页时抽出）。
 * 每个页面都从这拿 authHeaders / 中文映射 / Card / 样式类，避免 4 个页面各抄一份。
 *
 * 2027-01-02 晚：统一视觉——一份 CSS + 一套 token（颜色/圆角/间距），
 * 页面不再各写内联样式，深浅色都跟 Strapi 主题走（用 CSS 变量兜底）。
 */
import React from 'react';

/* ----------------------------------------------------------------------------
 * 视觉 token（一份，别处只引用 var）
 * -------------------------------------------------------------------------- */
export const INKF_CSS = `
.inkf-page{max-width:1120px;margin:0 auto;padding:20px 24px 56px;font-size:14px;line-height:1.6;}
.inkf-head{display:flex;align-items:flex-start;justify-content:space-between;gap:16px;margin-bottom:18px;flex-wrap:wrap;}
.inkf-title{font-size:22px;font-weight:700;letter-spacing:.2px;margin:0;}
.inkf-sub{font-size:13px;color:var(--inkf-muted);margin-top:4px;}
.inkf-card{background:var(--inkf-surface);border:1px solid var(--inkf-border);border-radius:12px;padding:18px 20px;margin-bottom:16px;box-shadow:0 1px 2px rgba(15,23,42,.04);}
.inkf-card-h{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:12px;flex-wrap:wrap;}
.inkf-card-t{font-size:15px;font-weight:700;margin:0;}
.inkf-card-d{font-size:12px;color:var(--inkf-muted);}
.inkf-badge{display:inline-flex;align-items:center;gap:6px;padding:3px 10px;border-radius:999px;font-size:12px;font-weight:600;line-height:18px;white-space:nowrap;}
.inkf-badge.ok{background:var(--inkf-ok-soft);color:var(--inkf-ok);}
.inkf-badge.warn{background:var(--inkf-warn-soft);color:var(--inkf-warn);}
.inkf-badge.bad{background:var(--inkf-bad-soft);color:var(--inkf-bad);}
.inkf-badge.mute{background:var(--inkf-mute-soft);color:var(--inkf-mute);}
.inkf-badge.brand{background:var(--inkf-brand-soft);color:var(--inkf-brand);}
.inkf-btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;height:34px;padding:0 14px;border-radius:8px;border:1px solid var(--inkf-border);background:var(--inkf-surface);color:var(--inkf-text);font-size:13px;font-weight:600;cursor:pointer;transition:background .12s,border-color .12s,opacity .12s;white-space:nowrap;}
.inkf-btn:hover{border-color:var(--inkf-brand);color:var(--inkf-brand);}
.inkf-btn:disabled{opacity:.5;cursor:not-allowed;}
.inkf-btn.primary{background:var(--inkf-brand);border-color:var(--inkf-brand);color:#fff;}
.inkf-btn.primary:hover{filter:brightness(1.06);color:#fff;}
.inkf-btn.ghost-danger{border-color:transparent;background:transparent;color:var(--inkf-bad);padding:0 8px;height:28px;}
.inkf-btn.sm{height:28px;padding:0 10px;font-size:12px;border-radius:6px;}
.inkf-input,.inkf-select{height:34px;padding:0 10px;border-radius:8px;border:1px solid var(--inkf-border);background:var(--inkf-surface);color:var(--inkf-text);font-size:13px;outline:none;}
.inkf-input:focus,.inkf-select:focus{border-color:var(--inkf-brand);box-shadow:0 0 0 3px var(--inkf-brand-soft);}
.inkf-label{display:flex;flex-direction:column;gap:4px;font-size:12px;color:var(--inkf-muted);}
.inkf-field-row{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end;}
.inkf-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:10px;}
.inkf-stat{background:var(--inkf-soft);border:1px solid var(--inkf-border);border-radius:10px;padding:10px 12px;}
.inkf-stat-l{font-size:12px;color:var(--inkf-muted);}
.inkf-stat-v{font-size:20px;font-weight:700;letter-spacing:.2px;margin-top:2px;}
.inkf-table{width:100%;border-collapse:collapse;font-size:13px;}
.inkf-table th{text-align:left;font-size:12px;font-weight:600;color:var(--inkf-muted);padding:8px 10px;border-bottom:1px solid var(--inkf-border);background:var(--inkf-soft);white-space:nowrap;}
.inkf-table td{padding:9px 10px;border-bottom:1px solid var(--inkf-border);vertical-align:middle;}
.inkf-table tr:last-child td{border-bottom:none;}
.inkf-table tr:hover td{background:var(--inkf-hover);}
.inkf-alert{display:flex;gap:8px;padding:10px 12px;border-radius:10px;font-size:13px;margin:10px 0;line-height:1.5;}
.inkf-alert.err{background:var(--inkf-bad-soft);color:var(--inkf-bad);}
.inkf-alert.warn{background:var(--inkf-warn-soft);color:var(--inkf-warn);}
.inkf-alert.ok{background:var(--inkf-ok-soft);color:var(--inkf-ok);}
.inkf-alert.info{background:var(--inkf-brand-soft);color:var(--inkf-brand);}
.inkf-sec{font-size:12px;font-weight:700;color:var(--inkf-muted);text-transform:none;letter-spacing:.3px;margin:16px 0 8px;}
.inkf-chip{display:inline-flex;align-items:center;gap:6px;padding:3px 10px;border-radius:999px;border:1px solid var(--inkf-border);background:var(--inkf-soft);font-size:12px;color:var(--inkf-text);}
.inkf-chip button{background:none;border:none;color:var(--inkf-bad);cursor:pointer;font-size:14px;line-height:1;padding:0 0 0 2px;}
.inkf-dot{width:8px;height:8px;border-radius:50%;display:inline-block;flex:none;}
.inkf-dot.on{background:var(--inkf-ok);}
.inkf-dot.off{background:var(--inkf-bad);}
.inkf-bar{height:6px;border-radius:999px;background:var(--inkf-border);overflow:hidden;margin-top:5px;}
.inkf-bar > i{display:block;height:100%;background:var(--inkf-brand);border-radius:999px;}
.inkf-muted{color:var(--inkf-muted);}
.inkf-mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px;}
.inkf-empty{font-size:13px;color:var(--inkf-muted);padding:10px 0;}
.inkf-row{display:flex;align-items:center;gap:10px;flex-wrap:wrap;}
.inkf-spacer{flex:1;}
`;

/* ----------------------------------------------------------------------------
 * 语义色：写在 :root 上（默认浅色），后面跟 Strapi 深色主题的 data-theme 也能用
 * -------------------------------------------------------------------------- */
export const INKF_TOKENS = `
.inkf-scope{
  --inkf-text:#1e293b;
  --inkf-muted:#64748b;
  --inkf-border:#e2e8f0;
  --inkf-surface:#ffffff;
  --inkf-soft:#f8fafc;
  --inkf-hover:#f1f5f9;
  --inkf-brand:#4f46e5;
  --inkf-brand-soft:#eef2ff;
  --inkf-ok:#15803d;   --inkf-ok-soft:#dcfce7;
  --inkf-warn:#b45309; --inkf-warn-soft:#fef3c7;
  --inkf-bad:#b91c1c;  --inkf-bad-soft:#fee2e2;
  --inkf-mute:#475569; --inkf-mute-soft:#e2e8f0;
  color:var(--inkf-text);
}
[data-theme="dark"] .inkf-scope{
  --inkf-text:#e2e8f0;
  --inkf-muted:#94a3b8;
  --inkf-border:#334155;
  --inkf-surface:#1e293b;
  --inkf-soft:#0f172a;
  --inkf-hover:#273449;
  --inkf-brand:#818cf8;
  --inkf-brand-soft:#312e81;
  --inkf-ok:#4ade80;   --inkf-ok-soft:#14532d;
  --inkf-warn:#fbbf24; --inkf-warn-soft:#451a03;
  --inkf-bad:#f87171;  --inkf-bad-soft:#450a0a;
  --inkf-mute:#cbd5e1; --inkf-mute-soft:#334155;
}
@media (prefers-color-scheme: dark){
  .inkf-scope{
    --inkf-text:#e2e8f0;
    --inkf-muted:#94a3b8;
    --inkf-border:#334155;
    --inkf-surface:#1e293b;
    --inkf-soft:#0f172a;
    --inkf-hover:#273449;
    --inkf-brand:#818cf8;
    --inkf-brand-soft:#312e81;
    --inkf-ok:#4ade80;   --inkf-ok-soft:#14532d;
    --inkf-warn:#fbbf24; --inkf-warn-soft:#451a03;
    --inkf-bad:#f87171;  --inkf-bad-soft:#450a0a;
    --inkf-mute:#cbd5e1; --inkf-mute-soft:#334155;
  }
}
`;

/* ----------------------------------------------------------------------------
 * 全局注入样式（只注入一次）
 * -------------------------------------------------------------------------- */
export function installInkformStyles() {
  if (typeof document === 'undefined') return;
  if (document.getElementById('inkform-styles')) return;
  const el = document.createElement('style');
  el.id = 'inkform-styles';
  el.textContent = INKF_TOKENS + INKF_CSS;
  document.head.appendChild(el);
}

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

/** 一个语义徽章 */
export function Badge({ tone = 'mute', children }: { tone?: 'ok' | 'warn' | 'bad' | 'mute' | 'brand'; children: React.ReactNode }) {
  return <span className={`inkf-badge ${tone}`}>{children}</span>;
}

/** 验证结果 → 徽章（核心的 verdict 展示，统一走这里） */
export function VerdictBadge({ verdict, scopeUnclear }: { verdict?: string; scopeUnclear?: boolean }) {
  if (scopeUnclear && verdict === 'pass') return <Badge tone="mute">待定（未声明印刷方式/承印物）</Badge>;
  const v = verdict ? VERDICT[verdict] || { label: verdict, tone: 'mute' } : null;
  if (!v) return null;
  return <Badge tone={v.tone as any}>{v.label}</Badge>;
}

/** 卡片（统一圆角/阴影/标题栏） */
export function Card({ title, desc, right, children }: { title: string; desc?: string; right?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="inkf-card">
      <div className="inkf-card-h">
        <div>
          <h3 className="inkf-card-t">{title}</h3>
          {desc && <div className="inkf-card-d" style={{ marginTop: 2 }}>{desc}</div>}
        </div>
        {right}
      </div>
      {children}
    </section>
  );
}

/** 页面外壳（标题 + 副标题 + 内核状态） */
export function PageShell({ title, subtitle, health, children }: { title: string; subtitle?: string; health?: any; children: React.ReactNode }) {
  return (
    <div className="inkf-scope inkf-page">
      <div className="inkf-head">
        <div>
          <h1 className="inkf-title">{title}</h1>
          <div className="inkf-sub">{subtitle || '判定来自 inkform 内核 —— 这一页只把内核的回答展示出来，不判断对错。'}</div>
        </div>
        <HealthBadge health={health} />
      </div>
      {children}
    </div>
  );
}

export function HealthBadge({ health }: { health: any }) {
  const on = health?.inkform === 200;
  return <Badge tone={on ? 'ok' : 'bad'}><i className={`inkf-dot ${on ? 'on' : 'off'}`} />{on ? '内核在线' : '内核离线'}</Badge>;
}

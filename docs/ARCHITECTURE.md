# Architecture

> 这块是「地基长什么样」的总图。分档见 [MODULES.md](MODULES.md)，现状见 [STATUS.md](STATUS.md)。
> 最后更新：2026-12-24。

---

## 1. 一句话

**四层：数据 → 计算 → 判定 → 反馈。AI 挂在「计算」这一层的外面，永远不进判定。**

- 配方的可信度来自**数据**（料号 / TDS / 规则来源）与**计算**（确定性算式）；
- 判定（通过 / 警告 / 拒绝）只由**规则 + 计算**产生；
- AI 只产出「候选 / 解释」，且必须回到数据层核对；
- 反馈把「通过之后实际怎么样」写回去，改的是数据，不是结论。

---

## 2. 分层图

```
                 ┌─────────────────────────── 反馈层（改档案）───────────────────────────┐
                 │  ① 通过 → 上产线 / 打样 → 结果（成功 / 失败 / 微调）→ 改「料号 / 规则」        │
                 └───────────────────────────────────────────────────────────────────────┘
                                              ↑ 回写（带版本、可审计）
┌───────────────────────┐      ┌──────────────────────────────┐      ┌──────────────────────────┐
│ 数据层（D 轴）          │      │ 计算层（确定性）              │      │ 判定层（G 轴）            │
│ 料号档案  ·  TDS  · 标签 │ ───▶ │ core / engine：              │ ───▶ │ gate：状态机 · 门禁 · 审计 │
│ 规格 / 规则（带来源、版本）│      │ 固含 / 密度 / VOC / 成本     │      │ 通过→入正式历史；否则拒/待审│
└───────────────────────┘      │ 覆盖率 · 未校验项 · 求解器    │      └──────────────────────────┘
        ↑                      └──────────────────────────────┘                ↓
        │ 核对（料号是否存在）                                                │ 输出
        │                                                                    ▼
┌───────┴───────────────┐                                        ┌──────────────────────────┐
│ AI 层（可拔掉）        │  给建议、给理由、给解释                  │  Result：判定 + 依据 + 快照 │
│ 只提建议，不判定、不算数 │ ────────────────────────────────────▶ │  （每一条都要能回放到         │
└───────────────────────┘                                        │   输入/规则/算法 版本）       │
                                                                 └──────────────────────────┘
```

---

## 3. 五个铁律（改架构时先看这五条）

| # | 铁律 | 意味着什么 |
|---|---|---|
| 1 | **判定只能来自规则与计算** | 任何「通过」都不是模型说的；关掉 AI 系统仍能出判定 |
| 2 | **AI 产出是「提交物」不是「结论」** | 模型给的原料名必须回料号档案核对，对不上就标记「未建档」、不参与计算 |
| 3 | **数据没到，判定要盖「不可信」水印** | D0 时每条判定带 `unverified_demo: true`，不能被下游引用（见 MODULES.md §3） |
| 4 | **导入不直连档案** | 外部资料一律进待确认区，人工确认是唯一入口 |
| 5 | **每个结果都能回放** | 输入快照 + 规则版本 + 算法版本 + 模型版本 + 提示词版本 |

---

## 4. 数据模型（骨架）

```
料号（material）:
  code, name, aliases[], supplier, category, tags[]
  tds: { version, doc, source(page), values{ solids, density, voc, viscosity... } }
  status: active | retired | replaced-by
  version

配方（formula）:
  id, name, status（状态机）
  solutions[]:
    title, lines[]: { material_code, parts, unit, stage, range{min,max} }
  process: { steps[]... }
  version

规格（spec）:  { metric, min, max, unit, scope{ substrate, printType }, source, rule_version }
规则（rule）:  { rule_id, kind（6 类）, when, then, message, source, version }
校验（validation）: { input_hash, rules_version, engine_version, verdict, coverage_pct, unverified[], findings[] }
实验（experiment）: { formula_version, params, results[], spec_verdict }
反馈（feedback）: { experiment_id, type, target{ material_code | rule_id }, change, by, at }
```

**一条约束**：`formula.lines[].material_code` 必须是 `material.code` 的外键——**不允许自由文本的原料名进配方**。
AI 给的原料名只是「提交物」，必须经过匹配才能变成 `material_code`。

---

## 5. 怎么读今天这个仓库

| 目录 | 是什么 | 在架构里的位置 |
|---|---|---|
| `calc-service/` | 确定性计算 + HTTP | 计算层（已存在，5 条硬限值） |
| `cms/` | Strapi 5：料表 / 规则库 / 运行记录 | 数据层（**仅示例数据**） |
| `dify/` | Dify 工作流（AI 草稿流程）+ 插件 | AI 层（**该退到建议**） |
| `infra/` | compose（CMS 侧） | 部署 |
| `docs/` | MODULES / ROADMAP / STATUS / 本文 | — |

**今天缺的层**：判定层的 gate（门禁 / 状态机 / 审计）、反馈层（ELN / Production_Feedback）、
导入（mod-import）、API/MCP（mod-mcp）、D×G 分档机制。

---

## 6. 模块与依赖

| 模块 | 依赖 | 是否必需 |
|---|---|---|
| `core`（料号 / 配方 / 规格规则） | — | 永远在 |
| `engine`（计算 + 校验） | `core` | 永远在 |
| `gate`（判定 + 门禁 + 审计） | `engine` | 永远在 |
| `mod-import` | `core` | D1 起 |
| `mod-eln` / `mod-feedback` | `gate` | D3 起 |
| `mod-ai` | `core`（只读）+ `engine`（校验） | G3 起，可拔 |
| `mod-mcp` | 全部只读 + gate 写 | G3 起 |
| `mod-bom` / `mod-compliance` | 外部 | 按需 |

**装配规则**：核心三件永远在、跑同一套判定逻辑；可选模块只「加」不「减」核心判定。

---

## 7. 和 codeqc 的差别（给接手的人）

| codeqc（有硬件） | 本项目（无硬件） |
|---|---|
| 分档按「装几台机器」 | 分档按「数据成熟度 × 治理强度」（D×G） |
| 低档功能不减（检测逻辑同一套） | **判定逻辑同一套，但可信度标注随档变** |
| 硬件不会撒谎 | **数据会撒谎 → 必须发明 D0「不可信」水印** |
| 适配的是板型 / 相机 | 适配的是**资料源**（PDF / Excel / 纸质 / 邮件） |

# 架构细图 · 完成项与缺失项

> 这是 [ARCHITECTURE.md](ARCHITECTURE.md) 的**细图版**：每一层现在有什么、缺什么，对着需求清单 A~L / I 逐条标。
> 口径同 `docs/ink-formulation-需求对照-2026-12-24.md`（同一套数据，别改一个忘另一个）。
> **更新：2026-12-28 · 165 个测试 · CI 绿**
> 想要「蓝图 vs 现在」一张总图，看 [ARCHITECTURE-BLUEPRINT.md](ARCHITECTURE-BLUEPRINT.md)。

---

## 1. 总览（分层 + 状态标记）

```mermaid
flowchart TB
    subgraph EXT["系统外部（要人/要依赖）"]
      AI["AI 模型（外部工人）<br/>契约已定 · 真调模型未接 · F-01 ⚠"]
      DS["厂家资料 TDS / SDS / CoA<br/>CSV/JSON/文本 ✓ · PDF/OCR ✗ · 定时拉取 ✗"]
    end

    subgraph CORE["src/inkform（纯 Python · 零依赖）"]
      direction TB
      L["L 导入 · 暂存→确认→入档<br/>L-01~09 ✓ ｜ GUI ⚠ 原件留档 ⚠ 定时 ⚠"]
      A["A 数据层 · 料号档案<br/>A-03 ✓ A-04 ✓ A-05 ✓ ｜ 版本历史 ⚠ 录入人/时间 ⚠"]
      B["B 配方对象<br/>B-01 ✓ B-03 ✓ B-04 ✓ B-05 ✓ B-06 ✓ ｜ B-02 版本 diff ⚠"]
      C["C 规格与约束<br/>C-01 ✓ C-02 ✓ C-04 ✓ ｜ C-03 完整快照 ⚠"]
      D["D 确定性计算<br/>D-01~05 ✓ · 算不了 → 未校验"]
      E["E 判定与门禁<br/>E-01 ✓ E-02 ✓ E-03 ✓ E-05 ✓ ｜ E-04 字段级 ⚠"]
      F["F AI 协同（契约侧）<br/>F-03/04/05/06/07/08/09 ✓ ｜ F-01 ⚠ F-02 ⚠"]
      G["G 实验与反馈<br/>G-01~05 ✓ · 无真实数据回流"]
      H["H 对外 · 可编程<br/>REST 48 路由 · MCP 11 工具 · HTTP POST /mcp"]
    end

    AI -->|"提案（只提建议）"| F
    DS -->|"CSV / JSON / 文本"| L
    L --> A --> B --> C --> D --> E
    E -->|"只 pass 可发布"| H
    D -->|"verdict（引擎算）"| E
    F -->|"核对后再进"| D
    G -->|"反馈改档案"| A
    E -.->|"审计 events"| H

    classDef ok fill:#e6f4ea,stroke:#1e8e3e,color:#0b3d16
    classDef weak fill:#fef3d6,stroke:#b26a00,color:#4a2c00
    classDef miss fill:#fce8e6,stroke:#c5221f,color:#5c0f0c,stroke-dasharray:4 3
    class L,A,B,C,D,E,H ok
    class F,G weak
    class AI,DS miss
```

> 图注：绿色 = 做了且能验；琥珀 = 做了但弱（模型在、流程没接满）；红色虚线 = 没做。
> 逐条明细见下面的表。

---

## 2. 模块 × 文件 × 状态

| 层 | 模块 | 文件 | 状态 |
|---|---|---|---|
| 数据 | 料号 / 别名归一 / 生命周期 / 字典 | `model/material.py` `model/match.py` `model/status.py` `model/dicts.py` | ✅（版本历史、录入人 ⚠） |
| 数据 | 规则 / 规则库加载 | `model/rule.py` `model/rule_load.py` | ✅ |
| 数据 | 导入暂存 | `model/importing.py` | ✅ |
| 配方 | 配方 / 两视图 / 预混料 / 工艺 | `model/formula.py` | ✅（B-02 diff ⚠） |
| 配方 | BOM | `model/bom.py` | ✅ |
| 配方 | 状态机 / 门禁 / 审计 | `gate/gate.py` | ✅ |
| 配方 | 实验 / 反馈 / 谱系 | `model/experiment.py` `model/feedback.py` `model/lineage.py` | ✅ |
| 计算 | 确定性计算 / 求解器 | `engine/compute.py` | ✅ |
| 计算 | 校验引擎 | `engine/validate.py` | ✅ |
| 计算 | 禁用溶剂硬规则 | `engine/banned.py` | ✅ |
| 计算 | 阻断项 / 可解释 / 试算 | `engine/blockers.py` `engine/explain.py` `engine/trial.py` | ✅ |
| 判定 | 门禁判定 | `gate/gate.py` | ✅ |
| 判定 | 角色权限 | `api/roles.py` | ✅（字段级保密 ⚠） |
| 对外 | REST 调度 | `api/dispatcher.py` | ✅ |
| 对外 | 配方存储 | `api/formulas.py` | ✅ |
| 对外 | MCP server / HTTP | `mcp/server.py` `mcp/http.py` | ✅ |
| AI | 契约层（澄清/候选/核对/版本） | `modules/ai.py` | ⚠（**不调模型**） |
| AI | 厂家资料抽取 | `modules/extract.py` | ⚠（纯文本；PDF/OCR ✗） |
| 导入 | 装载 / 流程 | `modules/import_loader.py` `modules/import_flow.py` | ✅ |
| 对外 | Webhook | `modules/webhook.py` | ✅ |
| 分档 | Profile 装载 | `profiles/profile.py` `modules/loader.py` | ✅ |
| 入口 | CLI | `cli.py` | ✅（validate / gate / import / mcp-serve） |

---

## 3. 逐条对照（A~L / I）

### A 基础数据层
| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| A-01 | 料号档案 | ⚠️ | 模型 + 料号 + 别名 + TDS + 标签 + status；**缺**版本历史 |
| A-02 | TDS 落档（数值/单位/来源/录入人/时间） | ✅ | value/unit/source_page/tds_version + **audited_by/audited_at**（导入确认时写）；**陈旧条目回填**没做 |
| A-03 | 别名归一化 | ✅ | 全半角/空格/括号/破折号折叠 |
| A-04 | 原料状态（新增/停用/替代/禁用） | ✅ | `Lifecycle`：retire / replace(replaced_by) / reinstate，必须 who |
| A-05 | 字典（基材/印刷/标签/工序） | ✅ | `Dictionary` + 别名；未知标签 → warning |

### B 配方对象层
| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| B-01 | 配方结构化 + 归一 100% + 多层级 | ✅ | stage / range / normalized / premixes.expand |
| B-02 | 配方版本与对比 | ✅ | `compare_versions`（逐行 added/removed/changed）+ `GET /api/formulas/<id>/versions`；**界面没露出**（管理端只显示编号） |
| B-03 | 两套视图（研发/生产） | ✅ | `to_production(solution, batch_kg, loss_pct)` |
| B-04 | 配方↔BOM 映射 | ✅ | `bom_from_solution` + `diff`；缺 BOM 进阻断项 |
| B-05 | 状态机 | ✅ | draft→designing→validating→reviewing→published→frozen→retired |
| B-06 | 工艺参数 | ✅ | `ProcessStep(stage, params, note)` |

### C 规格与约束层
| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| C-01 | 规格/指标库（带来源） | ✅ | Spec + GB 38507 19 行（全带 source） |
| C-02 | 规则库（六类） | ✅ | mutual_exclusion / dependency / conditional / ratio / quantity / no_upper_limit |
| C-03 | 规则版本与快照 | ⚠️ | `rules_version` / `input_hash`；**缺**算法/运行日志 |
| C-04 | 规则试算 | ✅ | `trial_rule`：未知标签/料号 → problem |

### D 计算与校验层
| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| D-01 | 确定性计算 | ✅ | 固含 / 密度 / VOC（g/L + 质量%）/ 成本 |
| D-02 | 算不了 → 未校验 | ✅ | viscosity / surface_tension / adhesion / drying_time |
| D-03 | 校验结论 | ✅ | 规则 → pass/warn/reject/advisory；不含模型 |
| D-04 | 覆盖率 + 降级 | ✅ | `< threshold → advisory` |
| D-05 | 求解器 | ✅ | `reduce_solvent`，达不到报 floor |

### E 判定与门禁层
| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| E-01 | 发布门禁 | ✅ | 只 pass；否则 422 + reason |
| E-02 | 阻断项清单 | ✅ | `checklist`；`/api/formulas/<id>/blockers` |
| E-03 | 审计追踪 | ✅ | `AuditLog` 只增不改 |
| E-04 | 权限与保密 | ⚠️ | 角色表 + approve 门；**缺**字段级保密 |
| E-05 | 可复算与可解释 | ✅ | `explain()` + `replay()` |

### F AI 层（契约侧）
| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| F-01 | 需求澄清 | ⚠️ | `clarify()` 列 missing；**不调模型** |
| F-02 | 受约束候选 | ⚠️ | 只接受模型建议、逐行核对；**不自己生成** |
| F-03 | AI 只做建议 | ✅ | engine 不 import AI；`advisory_only` |
| F-04 | 输出可核查 | ✅ | 每行 resolved / unregistered |
| F-05 | AI 溯源 | ✅ | provenance（model/prompt_version/snippets） |
| F-06 | 纠偏（改名→料号） | ✅ | 接进 validate / import / 候选核对 |
| F-07 | 反馈纠偏 | ✅ | `/api/feedback` apply=true |
| F-08 | 负面偏好学习 | ✅ | `RejectionLog` + `suggestions` 抑制（多次被否决的候选会被压掉）；阈值 2 |
| F-09 | 建议版本化 | ✅ | `SuggestionLog` |

### G 实验与反馈层
| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| G-01 | 实验记录 | ✅ | `Experiment` + `/api/experiments` |
| G-02 | 检测结果判定 | ✅ | `judge()`；缺检测 = unverified |
| G-03 | 试产反馈 | ✅ | 必须指向真实料号/规则 |
| G-04 | 反馈到档案 | ✅ | `apply_feedback` |
| G-05 | 样品/批次谱系 | ✅ | `BatchRecord` / `LotRecord` + `trace_result` |

### H / I / L
| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| H-01 | REST API | ✅ | 48 条路由 |
| H-02 | 校验 API | ✅ | `/api/validate`、`/api/formulas/<id>/validate` |
| H-03 | AI 调用 API | ✅ | `/api/ai/clarify|candidates|correct` |
| H-04 | MCP Server | ✅ | 11 工具 + HTTP `POST /mcp` |
| H-05 | MCP 安全 | ✅ | token 401、写 403、审计 `mcp:<caller>` |
| H-06 | Webhook | ✅ | `WebhookDispatcher` + `/api/webhooks/emit` |
| I-01 | 可追溯 | ⚠️ | 模型/提示词版本随快照带上（AI 没接就空） |
| I-02 | 可复现 | ✅ | 确定性 + `input_hash` |
| I-03 | 性能 | ✅ | `/api/benchmark` |
| I-04 | 权限 | ⚠️ | 同 E-04 |
| I-05 | 合规（审计不可改） | ✅ | 只增不改 |
| L-01~03 | 字典 / 模板 / 抽取 | ✅ | CSV / JSON / 文本；**PDF/OCR ✗** |
| L-04 | 确认工作台 | ✅ | CLI + 运营台「导入确认工作台」卡片（暂存→待确认区→确认入档） |
| L-05 | 新料/改版识别 | ✅ | new / revision / conflict |
| L-06 | 资料历史 | ✅ | `evidence`/`evidence_hash` + `EvidenceArchive`（sha256 内容寻址、可校验篡改）；`GET /api/evidence/<sha>` |
| L-07 | 冲突复核 | ✅ | conflict 必须人名确认 |
| L-08 | 批量自动化 | ⚠️ | 多份 CSV；无定时拉取 |
| L-09 | API / MCP | ✅ | `/api/imports` + MCP 工具 |
| L-10 | 执行细节 | ⚠️ | 单位归一已做；白名单等未做 |

---

## 4. 2026-12-28 补上的（之前的「还差」里这几条已消）

- **B-02 版本 diff**：`compare_versions` 已在一周前落地，接口 `GET /api/formulas/<id>/versions` 可查（界面未露）
- **A-02 录入人/时间**：`TdsValue.audited_by / audited_at` 在导入确认时写入
- **F-08 负面偏好**：`RejectionLog` + 候选抑制（阈值 2 次否决即压掉）
- **Strapi 管理端**：运营台页 + 配方编辑页两个动作 + 带管理后台会话校验的转发端点
- **持久化**：`store.json` 快照（`serve --store`），重启不丢；`formula_id` 回写把两边对上
- **`serve --governance`**：G0 一律 403、G1 可发布（之前 CLI 没暴露）
- **`/api/config`、`/api/settings/async`**：内核自报档位/数据量/数据源
- **承印物提示去重**：同一条 GB 限值不再吐 19 条一样的「needs substrate」
- 测试：**149 → 155**（+6 个持久化测试）

## 5. 还差的（按能否靠代码解决分）

**能靠代码补的（小）**
- 字段级保密（E-04/I-04）；C-03 完整快照（算法/运行日志）；A-01 料号版本历史；L-04 工作台 GUI；L-06 原件留档；L-08 定时拉取；**管理端还是简化页**（料号下拉写死，没从档案动态读）

**必须外部依赖（不是代码问题）**
- **企标 / 合同条款来源** —— 没有来源的规则按设计不投票（现在只有 GB 38507）
- **真模型**（LLM 调用、PDF/OCR 抽取）—— 这是 AI 层的「外部工人」，契约已就位
- **真实工厂 TDS** —— 本项目没有厂，研究数据只是公开来源典型值

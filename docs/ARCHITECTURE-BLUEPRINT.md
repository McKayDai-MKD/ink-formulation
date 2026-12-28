# 整体清单 · 已做 / 未做

> 这是**原始蓝图**（工程化实施方案 + 架构细图 + 需求清单 A~L / I）合成一张总图，对照 **2026-12-28** 的真实状态。
> 原方案不在本仓库里（在内部工作区），这里把它提到的每件东西逐条兑出来标 ✅ / ⚠️ / ❌。
> 逐条对齐 `docs/STATUS.md`（**187 tests**）。**没验证过的写「没做」，不写「支持」。**
> 最后更新：**2026-12-28**（187 个测试，CI 绿；管理端已接 Strapi；持久化 + 原件留档 + ADR 已上）。

---

## 0. 总图（四层 + 界面 + 外部）

```mermaid
flowchart TB
    subgraph EXT["外部（要人 / 要依赖）"]
      AI["LLM 模型<br/>契约已就位 · 真调用未接 ⚠"]
      DS["厂家资料<br/>CSV/JSON/文本 ✓ · PDF 文本层 ✓ · OCR 没接 ⚠ · 定时拉取 ✗"]
    end

    subgraph UI["界面层（Strapi 管理端）"]
      UI1["运营台 /admin/plugins/inkform ✓<br/>校验 · 发布门禁 · 阻断项"]
      UI2["配方编辑页 3 个动作 ✓<br/>校验 · 过门禁发布 · 看版本历史"]
      UI3["导入确认工作台 ✓<br/>暂存 → 待确认 → 确认入档"]
    end

    subgraph CORE["src/inkform（纯 Python · 零依赖 · 187 tests）"]
      A["A 数据层 · 料号档案<br/>A-03 ✓ A-04 ✓ A-05 ✓ ｜ A-01 版本历史 ⚠ · A-02 ✓"]
      B["B 配方对象<br/>B-01 ✓ B-02 ✓ B-03 ✓ B-04 ✓ B-05 ✓ B-06 ✓"]
      C["C 规格与约束<br/>C-01 ✓ C-02 ✓ C-04 ✓ ｜ C-03 运行日志 ⚠"]
      D["D 确定性计算<br/>D-01~05 ✓ · 算不了 → 未校验"]
      E["E 判定与门禁<br/>E-01 ✓ E-02 ✓ E-03 ✓ E-05 ✓ ｜ E-04 字段级 ⚠"]
      F["F AI 协同（契约侧）<br/>F-03~09 ✓ ｜ F-01 ⚠ · F-02 ⚠"]
      G["G 实验与反馈<br/>G-01~05 ✓ · 无真实数据回流 ⚠"]
      L["L 导入<br/>L-01~07 ✓ L-09 ✓ ｜ L-08 定时 ✗ · L-10 白名单 ✗"]
      H["H 对外 · 可编程<br/>REST 48 路由 ✓ · MCP 11 工具 ✓ · Webhook ✓"]
    end

    P["持久化 ✓<br/>store.json：配方+审计+料号档案+导入暂存；原件归档 data/evidence"]

    AI -->|"提案（只提建议）"| F
    DS -->|"CSV / JSON / 文本 / PDF"| L
    L --> A --> B --> C --> D --> E
    E -->|"只 pass 可发布"| H
    D -->|"verdict（引擎算）"| E
    F -->|"核对后再进"| D
    G -->|"反馈改档案"| A
    UI1 --> H
    UI2 --> H
    UI3 --> L
    H --- P
    E -.->|"审计 events"| H

    classDef ok fill:#e6f4ea,stroke:#1e8e3e,color:#0b3d16
    classDef weak fill:#fef3d6,stroke:#b26a00,color:#4a2c00
    classDef miss fill:#fce8e6,stroke:#c5221f,color:#5c0f0c,stroke-dasharray:4 3
    class A,B,D,H,UI1,UI2,UI3,P ok
    class C,E,F,G,L,AI,DS weak
```

> 图例：**绿 = 做完且能验** ｜ **琥珀 = 做了但不够完整 / 在等外部输入** ｜ **红虚线 = 没做**（这一版没有红框：剩下的是「小缺口」和「等外部」）。

---

## 1. 逐条清单（A~L / I）

### A 基础数据层
| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| A-01 | 料号档案（唯一料号 / 名称 / 别名 / TDS / 标签 / 状态） | ⚠️ | 全有；**版本历史**（`history` 字段在，未填）没做 |
| A-02 | TDS 落档（数值/单位/来源/**录入人/时间**） | ✅ | `TdsValue.audited_by / audited_at`，导入确认时写 |
| A-03 | 别名归一化 | ✅ | 全半角 / 空格 / 括号 / 破折号折叠 |
| A-04 | 原料状态（新增 / 停用 / 替代 / 禁用） | ✅ | `Lifecycle`：retire / replace / reinstate，必须 who |
| A-05 | 字典（基材 / 印刷 / 标签 / 工序） | ✅ | `Dictionary` + 别名 |

### B 配方对象层
| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| B-01 | 配方结构化 + 归一 100% + 多层级 | ✅ | stage / range / normalized / premixes.expand |
| B-02 | 配方版本与对比 | ✅ | `compare_versions`（逐行 diff）+ 编辑页「看版本历史」+ 运营台版本列 |
| B-03 | 两套视图（研发 / 生产） | ✅ | `to_production(solution, batch_kg, loss_pct)` |
| B-04 | 配方 ↔ BOM 映射 | ✅ | `bom_from_solution` + `diff`；缺 BOM 进阻断项 |
| B-05 | 状态机 | ✅ | draft→designing→validating→reviewing→published→frozen→retired |
| B-06 | 工艺参数 | ✅ | `ProcessStep(stage, params, note)` |

### C 规格与约束层
| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| C-01 | 规格/指标库（带来源） | ✅ | Spec + GB 38507 19 行（全带 source） |
| C-02 | 规则库（六类） | ✅ | mutual_exclusion / dependency / conditional / ratio / quantity / no_upper_limit |
| C-03 | 规则版本与快照 | ⚠️ | `rules_version` / `input_hash` 有；**缺**算法/运行日志 |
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
| E-04 | 权限与保密 | ⚠️ | 角色表 + approve 门 + 字段脱敏（price）；**字段级保密**还弱 |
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
| F-08 | 负面偏好学习 | ✅ | `RejectionLog` + 抑制，阈值 2 |
| F-09 | 建议版本化 | ✅ | `SuggestionLog` |

### G 实验与反馈层
| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| G-01 | 实验记录 | ✅ | `Experiment` + `/api/experiments` |
| G-02 | 检测结果判定 | ✅ | `judge()`；缺检测 = unverified |
| G-03 | 试产反馈 | ✅ | 必须指向真实料号/规则 |
| G-04 | 反馈到档案 | ✅ | `apply_feedback` |
| G-05 | 样品/批次谱系 | ✅ | `BatchRecord` / `LotRecord` + `trace_result` |

### H 对外 · 可编程
| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| H-01 | REST API | ✅ | 48 条路由 |
| H-02 | 校验 API | ✅ | `/api/validate`、`/api/formulas/<id>/validate` |
| H-03 | AI 调用 API | ✅ | `/api/ai/clarify|candidates|correct` |
| H-04 | MCP Server | ✅ | 11 工具 + HTTP `POST /mcp` |
| H-05 | MCP 安全 | ✅ | token 401、写 403、审计 `mcp:<caller>` |
| H-06 | Webhook | ✅ | `WebhookDispatcher` + `/api/webhooks/emit` |

### I 非功能
| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| I-01 | 可追溯 | ⚠️ | 模型/提示词版本随快照带上（AI 没接就空） |
| I-02 | 可复现 | ✅ | 确定性 + `input_hash` |
| I-03 | 性能 | ✅ | `/api/benchmark` |
| I-04 | 权限 | ⚠️ | 同 E-04 |
| I-05 | 合规（审计不可改） | ✅ | 只增不改 |

### L 厂家资料导入
| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| L-01~03 | 字典 / 模板 / 抽取 | ✅ | CSV / JSON / 文本 / 文本层 PDF；**扫描件 OCR 没接** |
| L-04 | 确认工作台（GUI） | ✅ | 运营台「导入确认工作台」：暂存 → 待确认区 → 确认入档（确认人=会话账号） |
| L-05 | 新料/改版识别 | ✅ | new / revision / conflict |
| L-06 | 资料历史（**原件留档**） | ✅ | `EvidenceArchive`：sha256 内容寻址、去重、可查篡改；`GET /api/evidence/<sha>`；REST 与目录批量两条路都归档 |
| L-07 | 冲突复核 | ✅ | conflict 必须人名确认 |
| L-08 | 批量与自动化（**定时拉取**） | ⚠️ | 目录批量能跑；**没有定时/轮询** |
| L-09 | API / MCP 接口 | ✅ | `/api/imports` + MCP 工具 |
| L-10 | 导入执行细节（**白名单免复核**） | ⚠️ | 单位归一已做；白名单等未做 |

---

## 2. 蓝图（工程化实施方案）逐条对照

| 蓝图里的东西 | 现在 | 说明 |
|---|---|---|
| §2 纯 Python 核心包 `src/inkform`（零依赖，可 pip install） | ✅ | `model/ engine/ gate/ profiles/ api/ mcp/ modules/` 全在；165 tests |
| §3.1 model 四个 dataclass | ✅ | `material.py / formula.py / rule.py`（validation 结果在 `rule.py`） |
| §3.2 校验 API（入出契约） | ✅ | `/api/validate` + dispatcher 48 条路由 |
| §3.3 模块契约（mod-* 可拔） | ✅ | `profiles/profile.py` 的 `module_enabled`；D×G 四档进代码 |
| §4 四层测试 + 不变量守卫 | ✅ | 「关掉 AI 仍能判定」「只有 pass 能发布」「D0 必带水印」都有测试 |
| §5 CI 与门禁 | ✅ | 4 job 全绿 |
| §6 里程碑 M0~M4 | ✅ | 从 D0×G0 走到 D1×G1 |
| §6 PR-0~PR-6 | ✅ | 含 PR-6「calc-service 接进 engine」 |
| §6 P1 / P2 / P3 | ✅ | 规则库+版本+审计 / 导入+反馈 / API/MCP+AI 归位+纠偏 |
| §7 版本控制 / ADR / 迁移 | ✅ | git 主题提交；**`decisions/ADR-001~008`**（索引 + 模板 + 守卫测试） |
| §8 质量门 | ⚠️ | 测试/不变量门有；ADR 已建（`tests/test_adr.py` 守着）；文档门仍靠人 |
| §9 风险与对策 | ✅ | 主要几条对上 |
| §11 独立站（inkformulation.dev） | ⚠️ | `site/` 6 页 + sitemap 写好并已同步到 **187 tests / D1×G1**；**域名未注册、未发布**；一致性由 `tests/test_site_consistency.py` 守着 |

---

## 3. 蓝图之后新增（2026-12-27 ~ 12-28，原来没写）

| 新增 | 状态 | 说明 |
|---|---|---|
| Strapi 管理端 | ✅ | 运营台页（校验/发布/阻断项/导入工作台/版本列）+ 编辑页 3 个动作 + 带管理后台会话校验的转发端点 |
| 持久化 `store.json` | ✅ | `serve --store`：每次 POST 成功落盘、启动读回；存配方+版本+审计+**料号档案**+导入暂存 |
| Strapi ↔ inkform 对应 | ✅ | 配方 `formula_id` 回写（`F-xxxx` + 判定），列表能对号 |
| 原件留档 `data/evidence` | ✅ | 内容寻址归档 + 篡改校验（L-06） |
| `serve --governance` / `--evidence-dir` | ✅ | 档位进 CLI；原件目录 |
| `/api/config` `/api/settings/async` | ✅ | 内核自报档位/数据量/数据源 |
| 承印物提示去重 | ✅ | 同一条 GB 限值不再吐 19 条「needs substrate」 |

---

## 4. 还差的（按能否靠代码解决分）

### 能靠代码补的（小，按优先级）
| 项 | 编号 | 说明 |
|---|---|---|
| 定时拉取 | L-08 | 目录批量能跑，**没有定时/轮询**（cron + import_directory） |
| 白名单免复核 | L-10 | 没做 |
| 字段级保密 | E-04 / I-04 | 只有 price 脱敏 |
| 运行日志 | C-03 | 有 `engine_version`，没有完整运行日志 |
| 料号版本历史 | A-01 | `history` 字段在，未填 |

| 导入档案写回 Strapi | — | 导入确认的新料只在 inkform 快照里（Strapi `materials_x` 还是 15 条），两边没同步 |


### 必须外部给（不是代码问题）
| 项 | 不给会怎样 | 现在 |
|---|---|---|
| 企标 / 合同条款来源 | 只有 GB 38507 有来源，其余规则按设计不投票 | ❌ 等 |
| 真实工厂 TDS | 用公开来源典型值 | ❌ 等 |
| 模型地址 `INKFORM_LLM_ENDPOINT` | `use_llm` 返回 503 | ❌ 等 |
| OCR 后端 `INKFORM_OCR_ENDPOINT` | 扫描件读不了；文本层 PDF 能读 | ❌ 等 |
| 域名注册 + 站发布 | 站只在仓库里 | ⚠️ 未发布 |

---

## 5. 现在到哪了

| 维度 | 现在 | 依据 |
|---|---|---|
| 数据成熟度 | **D1**（研究数据 + GB 38507） | `/api/config` |
| 治理强度 | **G1**（可发布、有人拍板） | `serve --governance G1` |
| 测试 | **187 passed** | `pytest tests -q` |
| 管理端 | ✅ 运营台 + 3 个动作 + 导入工作台 | Strapi 5.68 + inkform-rest |
| 重启不丢 | ✅ | `store.json`（配方+审计+料号+暂存）+ `data/evidence` 原件 |
| 真模型 / 真工厂数据 / 企标 / 定时拉取 | ❌ 见上 | — |

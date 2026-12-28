# 架构蓝图 · 已做 / 未做

> 这是**原始蓝图**（工程化实施方案 + 架构细图 + 需求清单 A~L/I）合成一张总图，对照 **2026-12-28** 的真实状态。
> 原方案不在本仓库里（在内部工作区），这里把它提到的每件东西逐条兑出来标 ✓/⚠️/✗。
> 逐条对齐 `docs/STATUS.md`（155 tests）与需求清单 A~L / I。**没验证过的写「没做」，不写「支持」。**
> 最后更新：**2026-12-28**（155 个测试，CI 绿；管理端已接 Strapi；持久化已上）。

---

## 0. 总图（四层 + 两个外部工人）

```mermaid
flowchart TB
    subgraph EXT["外部（要人 / 要依赖）"]
      AI["LLM 模型<br/>契约已就位 · 真调用未接 ⚠"]
      DS["厂家资料<br/>CSV/JSON/文本 ✓ · PDF 文本层 ✓ · OCR ⚠ · 定时拉取 ✗"]
    end

    subgraph UI["界面层（管理端）"]
      UI1["Strapi 运营台 /admin/plugins/inkform<br/>校验 · 发布门禁 · 阻断项 ✓"]
      UI2["配方编辑页两个动作<br/>用 inkform 校验 / 过门禁发布 ✓"]
      UI3["导入确认工作台（GUI）✗ 只有 CLI"]
    end

    subgraph CORE["src/inkform（纯 Python · 零依赖 · 155 tests）"]
      A["A 数据层 · 料号档案<br/>A-03 ✓ A-04 ✓ A-05 ✓ ｜ A-01 版本历史 ⚠ · A-02 录入人 ⚠"]
      B["B 配方对象<br/>B-01 ✓ B-03 ✓ B-04 ✓ B-05 ✓ B-06 ✓ ｜ B-02 版本 diff ⚠"]
      C["C 规格与约束<br/>C-01 ✓ C-02 ✓ C-04 ✓ ｜ C-03 运行日志 ⚠"]
      D["D 确定性计算<br/>D-01~05 ✓ · 算不了 → 未校验"]
      E["E 判定与门禁<br/>E-01 ✓ E-02 ✓ E-03 ✓ E-05 ✓ ｜ E-04 字段级 ⚠"]
      F["F AI 协同（契约侧）<br/>F-03/04/05/06/07/09 ✓ ｜ F-01 ⚠ · F-02 ⚠ · F-08 ✓"]
      G["G 实验与反馈<br/>G-01~05 ✓ · 无真实数据回流 ⚠"]
      L["L 导入<br/>L-01~03 ✓ L-05 ✓ L-07 ✓ L-09 ✓ ｜ L-04 ✗(无GUI) L-06 ⚠ L-08 ⚠ L-10 ⚠"]
      H["H 对外 · 可编程<br/>REST 48 路由 ✓ · MCP 11 工具 ✓ · Webhook ✓"]
    end

    P["持久化<br/>store.json 快照（重启不丢）✓ · Strapi formula_id 回写 ✓"]

    AI -->|"提案（只提建议）"| F
    DS -->|"CSV / JSON / 文本 / PDF"| L
    L --> A --> B --> C --> D --> E
    E -->|"只 pass 可发布"| H
    D -->|"verdict（引擎算）"| E
    F -->|"核对后再进"| D
    G -->|"反馈改档案"| A
    UI1 --> H
    UI2 --> H
    H --- P
    E -.->|"审计 events"| H

    classDef ok fill:#e6f4ea,stroke:#1e8e3e,color:#0b3d16
    classDef weak fill:#fef3d6,stroke:#b26a00,color:#4a2c00
    classDef miss fill:#fce8e6,stroke:#c5221f,color:#5c0f0c,stroke-dasharray:4 3
    class A,D,H ok
    class B,C,E,F,G,L,AI,DS,UI3,P weak
    class UI1,UI2 ok
```

> 图例：**绿 = 做完且能验** ｜ **琥珀 = 做了但不够完整 / 只差外部输入** ｜ **红虚线 = 没做**。
> 「⚠」只表示「能力在、但这一格不完整」——不表示整项没意义。

---

## 1. 原始蓝图（工程化实施方案）逐条对照

| 蓝图里的东西 | 现在 | 说明 |
|---|---|---|
| §2 纯 Python 核心包 `src/inkform`（零依赖，可 pip install） | ✅ | `model/ engine/ gate/ profiles/ api/ mcp/ modules/` 全部在；155 tests |
| §3.1 model 四个 dataclass（material/formula/rule/validation） | ✅ | 实际拆成 `material.py / formula.py / rule.py`（validation 结果在 `rule.py` 的 ValidationResult） |
| §3.2 校验 API（入出契约） | ✅ | `/api/validate` + `dispatcher` 48 条路由；输入输出 JSON 稳定 |
| §3.3 模块契约（mod-* 可拔） | ✅ | `profiles/profile.py` 的 `module_enabled`；D×G 四档进代码 |
| §4 四层测试 + 不变量守卫 | ✅ | 「关掉 AI 仍能判定」「只有 pass 能发布」「D0 必带水印」都有测试 |
| §5 CI 与门禁（core job） | ✅ | 4 job 全绿；PR 合并前 core 绿 + 冒烟退出 0 |
| §6 里程碑 M0~M4（P0） | ✅ | 从 D0×G0 走到 D1×G1，可走 |
| §6 PR-0~PR-6 | ✅ | 含 PR-6「把 calc-service 接进 engine」（`engine/compute.py` + `engine/trial.py`） |
| §6 P1（规则库+版本+审计） | ✅ | 六类规则真读、无 source 不投票、审计只增不改 |
| §6 P2（导入+反馈） | ✅ | 导入暂存→人工确认→入档；实验/反馈/谱系 |
| §6 P3（API/MCP+AI 归位+纠偏） | ✅ | REST + MCP 11 工具 + 纠偏（F-06/F-07） |
| §7 版本控制 / ADR / 迁移 | ⚠️ | git 主题提交有；**ADR 目录 `decisions/` 没建**；schema 迁移靠 Strapi 自动 |
| §8 质量门（测试/契约/不变量/文档） | ✅ | 测试/不变量门有；「文档门」靠人（`STATUS.md` 手更）；契约门（ADR）还没建 |
| §9 风险与对策 | ✅ | 主要几条对上：AI 不写 verdict、契约小、不画饼、D0 水印、旧件保留 |
| §10 PR-0~PR-6 排期 | ✅ | 已走完 |
| §11 独立站（inkformulation.dev） | ⚠️ | `site/` 6 页 + sitemap 已写；**域名未注册、未发布** |
| §11.5 站与代码不脱节 | ⚠️ | 还没有「CI 检查 STATUS 与站一致」的自动校验 |

---

## 2. 新增（蓝图之后做的，原来没写）

这三块是 12-27~12-28 新长的，原蓝图里没有：

| 新增 | 状态 | 说明 |
|---|---|---|
| **Strapi 管理端**（比原「cms 是示例库」更进一步） | ⚠️ | 侧边栏「inkform 运营台」页 + 配方编辑页两个动作 + `/api/inkform/validate|publish|health` 转发端点（带管理后台会话校验） |
| **持久化** | ⚠️ | `persist.py`：`serve --store data/store.json`；每次 POST 成功落盘；重启读回；配方 + 审计都留。差：只存 **inkform 自己那半边**（Strapi 的 MySQL 是另一份），两边靠 `formula_id` 对号 |
| **Strapi ↔ inkform 双向对应** | ✅ | 配方 `formula_id` 字段：校验/发布时写回 `F-xxxx` + 判定；运营台列表能看 |
| **`serve --governance`** | ✅ | 档位进 CLI（之前只能默认 D1/G1）；G0 一律 403 |
| **`/api/config` + `/api/settings/async`** | ✅ | 内核自报「现在按什么规则说话」「从哪读料号」 |
| **承印物范围提示去重** | ✅ | 同一条 GB 限值不再吐 19 条一样的「needs substrate」 |

---

## 3. 还差的（代码 vs 外部，分开列）

### 能靠代码补的（小，按优先级）

| 项 | 编号 | 说明 |
|---|---|---|
| 导入确认工作台（GUI） | L-04 | **没做**（不是弱，是没有）；现在只有 CLI |
| 管理端完整化 | — | 运营台是简化页：料号下拉是写死的 9 个（ACR60 等），还没从档案动态读；判定结果只在小弹窗/文本框 |
| 原件留档 | L-06 | 只存 `tds_version` / `source_page`，没存原件文件 |
| 定时拉取 | L-08 | 只有目录批量，没有 cron |
| 白名单免复核 | L-10 | 没做 |
| 配方版本 diff 上管理端 | B-02 | 引擎有 `compare_versions`，界面没露出来 |
| 运行日志（算法/版本） | C-03 | 快照有 `engine_version`，没有完整运行日志 |
| 字段级保密 / 审计 | E-04 / I-04 | `api/roles.py` 有字段脱敏（price），真实字段级保密还弱 |
| 料号版本历史 / 录入人时间 | A-01 / A-02 | TdsValue 有 audited_by/at，但没做完整版本历史 |
| ADR 目录 | §7 | `decisions/ADR-*.md` 还没建 |

### 必须外部给（不是代码问题）

| 项 | 不给会怎样 | 现在 |
|---|---|---|
| 企标 / 合同条款来源 | 只有 GB 38507 有来源，其余规则按设计不投票 | ❌ 等 |
| 真实工厂 TDS | 现在用公开来源典型值（D1 起点） | ❌ 等 |
| 模型地址（`INKFORM_LLM_ENDPOINT`） | `use_llm` 返回 503，不假装有模型 | ❌ 等 |
| OCR 后端（`INKFORM_OCR_ENDPOINT`） | 扫描件读不了；文本层 PDF 能读 | ❌ 等 |
| 域名注册 + 站发布 | 站只在仓库里，公网打不开 | ⚠️ 未发布 |

---

## 4. 诚实标注：现在到哪了

| 维度 | 现在 | 依据 |
|---|---|---|
| 数据成熟度 | **D1**（研究数据 + GB 38507） | `/api/config` |
| 治理强度 | **G1**（可发布、有人拍板） | `serve --governance G1` |
| 测试 | **155 passed** | `pytest tests -q` |
| 管理端可用 | ✅ 能跑（运营台 + 编辑页动作），但页面还是简化版 | Strapi 5.68 + inkform-rest |
| 重启不丢 | ✅ | `store.json` 快照（inkform 侧）；两库靠 `formula_id` 对号 |
| 真模型 / 真工厂数据 / 企标 | ❌ 等外部 | 见上表 |

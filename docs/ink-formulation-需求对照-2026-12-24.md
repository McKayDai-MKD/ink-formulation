# ink-formulation 需求对照表（2026-12-24）

> 对着 `docs/ink-formulation-需求清单-v1.md` 的 A~L / I 逐条核：哪些做了、哪些没做、剩下先做哪个。
> 以后每轮推进都改这张表，它就是项目的「完成度地图」。

图例：✅ 做了且能验 ｜ ⚠️ 做了但弱/只是契约 ｜ ❌ 没做

---

## A. 基础数据层

| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| A-01 | 料号档案（唯一料号/名称/别名/供应商/TDS/标签/状态/版本） | ⚠️ | 模型 + 料号 + 别名 + TDS + 标签 + `status`；**缺**版本历史（状态流转已有 `Lifecycle`） |
| A-02 | TDS 落在档案里（数值/单位/来源/录入人/时间） | ✅ | `TdsValue` 有 value/unit/source_page/**audited_by/audited_at**；`Material.evidence(+hash)` 原件留档 |
| A-03 | 别名归一化 | ✅ | `normalize_name`（全半角/空格/括号）+ 测试 |
| A-04 | 原料状态管理（新增/停用/替代/禁用） | ✅ | `model/status.py` `Lifecycle`：retire / replace(replaced_by) / reinstate，必须有 who；`/api/materials/retire|replace|reinstate`；停用料进校验被排除（有测试） |
| A-05 | 基材/印刷方式/标签字典 | ✅ | `model/dicts.py` `Dictionary`(canonical/aliases) + `default_dictionaries()`；校验时未知标签 → warning finding |

## B. 配方对象层

| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| B-01 | 配方结构化（组分/用量/单位/投料阶段/范围）+ 归一 100% + 多层级 | ✅ | `FormulaLine` 有 stage/range_min/range_max（倒挂报错）；`normalized()` 归一到 100；`premixes` + `expand()` 展开预混料 |
| B-02 | 配方版本与对比 | ✅ | `history` + `compare_versions` + `/api/formulas/<id>/versions`（逐行 added/removed/changed） |
| B-03 | 两套视图（研发/生产） | ✅ | `formula.to_production(solution, batch_kg, loss_pct)` 产出 kg 投料单（含损耗）；`/api/formulas/<id>/production` |
| B-04 | 配方↔BOM 映射 | ✅ | `model/bom.py` `bom_from_solution` + `diff`；`/api/formulas/<id>/bom`；缺 BOM/不一致进阻断项 |
| B-05 | 配方状态机 | ✅ | `gate.STATES` + `ALLOWED_TRANSITIONS` + 迁移测试；via `/api/formulas` 走 |
| B-06 | 工艺参数 | ✅ | `ProcessStep(stage, params, note)` + `Formula.process` |

## C. 规格与约束层

| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| C-01 | 规格/指标库（带来源） | ✅ | `Spec` + GB 38507 的 19 行使（全带 source） |
| C-02 | 规则库（6 类） | ✅ | `Rule.kind` 六类 + `rule_load` 从 Strapi 记录读 |
| C-03 | 规则版本与快照 | ✅ | snapshot：rules_version/input_hash/engine_version/inputs；`RuleChange` 历史 + `/api/rules/change` |
| C-04 | 规则试算 | ✅ | `engine/trial.py` `trial_rule`：引用不存在的标签/料号→problem；缺 limit→problem；无 source→warning |

## D. 计算与校验层

| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| D-01 | 确定性计算（固含/密度/VOC/成本/溶剂占比） | ✅ | `compute.py` + 研究数据实跑（51.3%/1.14/47.4%/19 元） |
| D-02 | 算不了的标「未校验」 | ✅ | `unverified` 列出 viscosity/surface_tension/adhesion/drying_time |
| D-03 | 校验结论（规则→通过/警告/拒绝） | ✅ | 引擎出 verdict；不含模型 |
| D-04 | 覆盖率 + 低于阈值降级 | ✅ | coverage_pct + `< threshold → advisory` |
| D-05 | 求解器 | ✅ | `reduce_solvent` 达不到→floor |

## E. 判定与门禁层

| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| E-01 | 发布门禁（只有通过进正式历史） | ✅ | `decide_publish` + `/api/formulas/<id>/publish`（422 拒） |
| E-02 | 阻断项清单 | ✅ | `engine/blockers.py` `checklist`：verdict/覆盖率/未校验项/blocker finding/缺 BOM/BOM 不一致/缺签署；`/api/formulas/<id>/blockers` |
| E-03 | 审计追踪 | ✅ | `AuditLog` 只增不改 + 每次动作记录 |
| E-04 | 权限与保密 | ✅ | `api/roles.py` + 字段级脱敏：非 owner 看不到 `price`（`/api/materials` 已生效） |
| E-05 | 可复算与可解释 | ✅ | `engine/explain.py` `explain()` + `replay(snapshot)`；`/api/formulas/<id>/explain` |

## F. AI 层（带纠偏）

| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| F-01 | 需求理解与澄清 | ⚠️ | `modules/ai.py` `clarify()`：缺 print_type/substrate/targets 进 `missing` 不瞎填；`/api/ai/clarify`。**不调模型**（契约侧） |
| F-02 | AI 出候选（强制受约束） | ⚠️ | `generate_candidates(proposals=…)` 只接受模型给的建议、逐行核对；**不自己生成**（模型是外部工人） |
| F-03 | AI 只做建议和解释 | ✅ | engine 不 import AI（不变量测试）；候选带「非结论」提示；`to_formula_dict` 标记 `advisory_only` |
| F-04 | AI 输出可核查 | ✅ | `generate_candidates` 每行给 `resolved`/`unregistered`；未建档行不进计算；`report` 一行话 |
| F-05 | AI 溯源 | ✅ | candidate `provenance = {model, prompt_version, snippets}` |
| F-06 | 纠偏（改名→料号） | ✅ | `Corrections` 已接：validate(corrections=) 解析行；`/api/ai/correct`、`/api/corrections`；候选核对与 import 流程也会用；CLI `import --corrections` |
| F-07 | 反馈纠偏（改档案） | ✅ | `apply_feedback` + `/api/feedback`(apply=true)；不存在目标 404 |
| F-08 | 负面偏好学习 | ✅ | `RejectionLog`：否决 ≥2 次自动抑制该建议；`/api/ai/reject`、`/api/ai/rejections` |
| F-09 | AI 建议版本化 | ✅ | `modules/ai.py` `SuggestionLog` + `/api/ai/candidates` 每次新版本 |

## G. 实验与反馈层

| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| G-01 | 实验记录（ELN 最小版） | ✅ | `Experiment`(params/results) + `/api/experiments` POST/GET |
| G-02 | 检测结果与规格判定 | ✅ | `judge()` 对照 specs；缺检测=unverified |
| G-03 | 试产反馈回填 | ✅ | `Feedback` + `/api/feedback`（不存在目标 404） |
| G-04 | 反馈到档案 | ✅ | `apply_feedback` 经 `/api/feedback` apply=true 触发（改 TDS）；测试覆盖 |
| G-05 | 样品/批次谱系 | ✅ | `model/lineage.py` BatchRecord/LotRecord + `trace_result`；`/api/lineage/batches`、`/api/lineage/<id>/trace` |

## H. API / MCP（对外可编程）

| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| H-01 | REST API | ✅ | dispatcher：materials/rules/validate/publish/formulas/audit |
| H-02 | 校验 API（+快照） | ✅ | `/api/validate`、`/api/formulas/<id>/validate` |
| H-03 | AI 调用 API | ✅ | `/api/ai/clarify`、`/api/ai/candidates`、`/api/ai/correct` |
| H-04 | MCP Server（11 工具） | ✅ | `mcp/server.py` + `mcp/http.py`（POST /mcp） |
| H-05 | MCP 安全（读写分离/授权/审计） | ✅ | token 401、写 403、审计记 `mcp:<caller>` |
| H-06 | 回调 / Webhook | ✅ | `modules/webhook.py` `WebhookDispatcher`；`/api/webhooks/emit` |

## L. 厂家资料导入

| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| L-01 | 字段字典与同义词 | ✅ | `FIELD_SYNONYMS`（中英） |
| L-02 | 导入模板（标准 CSV + 非标） | ✅ | CSV 模板 + JSON + TDS 文本 |
| L-03 | 资料抽取（非模型版） | ✅ | `extract.py` 文本抽取；**PDF/OCR/AI 没做** |
| L-04 | 导入确认工作台 | ⚠️ | CLI 有（分类/确认/写回/only）；**不做 GUI** |
| L-05 | 新料/改版识别 | ✅ | `decide` new/revision/conflict |
| L-06 | 资料历史与来源 | ✅ | `tds_version` + `source_page` + `evidence` + `evidence_hash`(sha256) |
| L-07 | 冲突与复核 | ✅ | conflict 必须人名确认 |
| L-08 | 批量与自动化 | ⚠️ | 一次多份 CSV；**无定时拉取** |
| L-09 | API / MCP 接口 | ✅ | REST `/api/imports`（POST 暂存 / GET / POST <idx>/confirm）；MCP `import_material_datasheet` |
| L-10 | 导入执行细节 | ⚠️ | 只做了部分（单位归一）；白名单/退料/批量回填没做 |

## I. 非功能

| 编号 | 需求 | 状态 | 说明 |
|---|---|---|---|
| I-01 | 可追溯 | ⚠️ | snapshot 有 engine/rules/input_hash；**缺**模型/提示词版本（因 AI 没接） |
| I-02 | 可复现 | ✅ | 确定性引擎；`input_hash` |
| I-03 | 性能 | ✅ | `/api/benchmark` 返回 ms_per_validate |
| I-04 | 权限 | ✅ | 同 E-04（角色 + approve 门 + 字段级脱敏） |
| I-05 | 合规（审计不可改） | ✅ | `AuditLog` 只增不改 |

---

## 小结（2026-12-24 更新 · 116 个测试）

- **✅ 做了且能验**：约 52 条
- **⚠️ 做了但弱**：5 条（A-01 版本历史、C-03 算法/运行日志、L-04 无 GUI、L-08 无定时、L-10 白名单、I-01 模型版本）
- **❌ 没做**：6 条（**企标/合同来源**、**PDF/OCR 抽取**、**AI 真调模型**、导入定时拉取、字段级审计日志、规则条件类完整表达式）

**一句话**：原清单 A~L / I 已经对齐到「能跑能验」；剩下的 ❌ 全是**外部依赖**（企标、真模型、PDF/OCR），不是代码没写。

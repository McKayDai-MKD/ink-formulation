# ADR-002：导入不直连档案（暂存 → 人工确认 → 入档）

- 日期：2026-12-24
- 状态：生效
- 影响面：`model/importing.py`、`modules/import_flow.py`、`api/dispatcher.py` 的 `/api/imports*`

## 背景

厂家发来的 TDS 格式五花八门；抽取（人工或 AI）都可能读错一行。
如果导入直接写进料号档案，一次误读就会污染所有引用它的配方。

## 决定

**任何导入先进「待确认区」（`state.imports`），必须由具名的人确认才写入料号档案。**
导入流程固定四段：抽取（`extract`）→ 判定（`decide`：new / revision / conflict）→
暂存 → 确认（`confirm(who=...)`，必须有人名，记 `confirmed_by`）。

## 后果

- 好处：误读不会直接进档案；每个字段带 `audited_by / audited_at`；
  冲突（与现有值不同）必须显式确认，不会静默覆盖。
- 代价 / 约束：多一步人工。L-10 的「白名单免复核」是唯一的例外——且**只免 new/revision，conflict 仍要人**。
- 怎么验证：`test_imports_rest_stage_then_confirm_with_name`；`test_whitelisted_supplier_new_is_marked_but_conflict_is_not`。

## 备选方案

- 导入直接写档案、事后可回滚 —— 否决：回滚前已被配方引用。
- 只信 AI 抽取、不设暂存 —— 否决：见 ADR-001。

# ADR-008：字段级保密——price 剥离、其余标 hidden；cost 同 price

- 日期：2026-12-28
- 状态：生效
- 影响面：`api/roles.py`、`api/dispatcher.py` 的 `_mat_json` 与 `/api/validate`

## 背景

E-04 原来只做了一件事：非 owner 角色看不到 `price`，直接删掉。
但「删掉」和「没有这个字段」在 JSON 里长得一样，消费方分不清；
而且只有 price 一个字段被保护，其它（密度、来源页…）对谁都能看。

## 决定

**按角色给一张可见字段表（`FIELD_POLICY`）**：
`viewer` = solids；`submitter` = solids+voc；`reviewer` = 再加 density/viscosity/source_page；`owner` = 全部。
- **`price` 保持旧契约：对非 owner 直接剥离**（不下发），不让消费方知道它存在；
- 其它越权字段标 `{"hidden": true, "role": ...}`（存在但不可见）；
- `/api/validate` 的计算属性沿用同一思路（`PROPERTY_POLICY`）：**`cost_per_kg` 归 owner**，角色不同看到的属性不同；
- `GET /api/roles/policy` 暴露这张表。

## 后果

- 好处：一次说清每个角色能看到什么；页面/接口能区分「没权限」和「没数据」。
- 代价 / 约束：策略是**静态表**，不是可配置的 ACL；策略变更要改代码。
- 怎么验证：`tests/test_field_policy.py`（viewer/submitter/reviewer 可见集、price 剥离、
  hidden 标记、validate 属性脱敏、policy 接口）。

## 备选方案

- 全字段 hidden 标记（包括 price） —— 否决：会改掉既有契约，且暴露字段存在。
- 字段级权限存数据库、后台可配 —— 推迟：现在只有 4 个固定角色，静态表足够。

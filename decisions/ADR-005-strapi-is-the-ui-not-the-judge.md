# ADR-005：Strapi 是界面与入口，判定权留在 inkform

- 日期：2026-12-27
- 状态：生效
- 影响面：`cms/`、`src/inkform/api/http.py`、`src/inkform/api/dispatcher.py`

## 背景

管理端要有一个「能点按钮、能填表、能看结果」的界面。Strapi 5 自带后台与内容模型，
适合做录入与展示；但它不是判定引擎，也没有规则计算。

## 决定

**Strapi 只做「管理界面 + 转发」**：运营台页、配方编辑页的动作、导入确认工作台都在 Strapi 里；
所有判定（validate / publish / 阻断项）一律 POST 给 inkform 的 `/api/validate`、`/api/formulas/<id>/publish`，
Strapi 把回答原样返回。Strapi 自己**不下结论**。

## 后果

- 好处：判定只有一处实现；换界面（Strapi / 别的）不影响判定；Strapi 挂了，内核照样能跑 CLI / MCP。
- 代价 / 约束：两套数据（Strapi 的 MySQL 内容 + inkform 的 store.json），用 `formula_id` 回写对号；
  回写走 content API PUT（admin JWT 对 content API 无效，所以给 public 角色开了 formula/material 的写权限）。
- 怎么验证：`cms/src/api/inkform/controllers/inkform.ts` 的转发逻辑；
  实测 `/api/inkform/validate` → 200 pass / reject，`/api/inkform/publish` → 200 或 422。

## 备选方案

- 把判定写进 Strapi 的自定义 service —— 否决：两处判定会漂移，且脱离 CLI/MCP。
- 不要 Strapi、只留 CLI —— 否决：配方工程师要能点界面。

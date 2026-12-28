# ADR-006：`/api/inkform/*` 自建管理后台会话校验（`auth:false` 的由来）

- 日期：2026-12-27
- 状态：生效
- 影响面：`cms/src/api/inkform/routes/inkform.ts`、`cms/src/api/inkform/controllers/inkform.ts`

## 背景

给 Strapi 加的自定义路由如果**不写 `type`**，Strapi 的 users-permissions 策略匹配不到，
会在进控制器之前直接 401「Missing or invalid credentials」。
反过来，如果直接 `auth:false` 又不自己校验，一个匿名请求就能触发校验/发布。

## 决定

**路由 `auth:false`，鉴权在控制器里自己做**：读 `Authorization: Bearer <jwt>`，
把它发回 `/admin/users/me` 问一句——200 才算管理后台会话，否则 401。
`who` 由服务端按会话身份写（`admin:<email>`），页面不能伪造。

## 后果

- 好处：能进到控制器；匿名触发不了发布门禁；能拿到操作人审计。
- 代价 / 约束：每个请求多一次本地 HTTP 往返；**必须 `Connection: close`**——
  自己起的服务走 undici keep-alive 会把上一个请求的 ctx 串过来（踩过）。
  不能用 `ctx.unauthorized`（它的 401 会被用户权限中间件改写成「Missing or invalid credentials」），
  要 `ctx.status = 401; ctx.body = ...` 自己写。
- 怎么验证：无 token → 401；带 admin 会话 → 200；`Temp/ink-verify-*.py` 的验收脚本。

## 备选方案

- 给 public 角色开权限、靠 `type: content-api` —— 否决：匿名可调。
- 用 Strapi 的 admin 路由前缀 —— 否决：Strapi 5 的 admin API 不支持自定义路由挂在 /admin 下。

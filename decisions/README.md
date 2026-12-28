# 决策记录（ADR）

> 这份目录记「**为什么这样定**」，不记「现在做到哪」（那看 `docs/STATUS.md`）。
> 契约（`src/inkform/model` 的 schema）或关键机制变更时，**先写一条 ADR**。
>
> 模板见 [ADR-000-template.md](ADR-000-template.md)。编号连续，不复用。

| 编号 | 决策 | 状态 |
|---|---|---|
| [ADR-001](ADR-001-engine-is-the-judge.md) | 判定只来自规则与计算，AI 只提建议 | 生效 |
| [ADR-002](ADR-002-import-never-writes-catalogue.md) | 导入不直连档案：暂存 → 人工确认 → 入档 | 生效 |
| [ADR-003](ADR-003-d-x-g-profiles.md) | D×G 二维分档，模块按档位装配 | 生效 |
| [ADR-004](ADR-004-file-backed-state.md) | 持久化用单文件快照 + 内容寻址原件归档（不用数据库） | 生效 |
| [ADR-005](ADR-005-strapi-is-the-ui-not-the-judge.md) | Strapi 是界面与入口，判定权留在 inkform | 生效 |
| [ADR-006](ADR-006-http-auth-admin-session.md) | `/api/inkform/*` 自建管理后台会话校验（`auth:false` 的由来） | 生效 |
| [ADR-007](ADR-007-evidence-archive-content-addressed.md) | 原件留档：sha256 内容寻址 + 篡改可验 | 生效 |
| [ADR-008](ADR-008-role-field-policy.md) | 字段级保密：price 剥离、其余 hidden 标记；cost 同 price | 生效 |

**怎么改一条既有决策**：不要原地改内容——新建一条（如 ADR-009）写「取代 ADR-002」，并在旧条目状态栏写「被 ADR-009 取代」。

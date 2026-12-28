# ADR-004：持久化用单文件快照 + 内容寻址原件归档（不用数据库）

- 日期：2026-12-28
- 状态：生效
- 影响面：`api/persist.py`、`api/http.py`、`api/dispatcher.py` 的 State 字段、`modules/evidence.py`

## 背景

配方库、审计、导入暂存、料号档案原本都在内存里——容器一重启就全没了。
上数据库是最直觉的答案，但当时要解决的是「**重启不丢 + 可审计**」，
不是「高并发 + 多租户 + 在线迁移」。

## 决定

**一个 JSON 快照文件（`store.json`）+ 一个内容寻址目录（`data/evidence/`）**，零依赖、零服务：
- `serve --store data/store.json`：启动读回，每次 POST 成功写一次（临时文件 + fsync + 改名）。
- 快照里：formulas（含 versions / history / signatures）、audit、imports、materials、whitelist、runs。
- 原件：`modules/evidence.py`，按 sha256 存 `<sha256>.<ext>`，可查 `tampered`。
- 写失败直接 500，不吞（审计线索丢了必须响）。

## 后果

- 好处：不需要额外组件；快照可直接 diff / grep / 备份；`--store` 可换指向任意路径。
- 代价 / 约束：单写者语义（写入是整文件原子替换，不是增量）；快照随数据变大；
  **只覆盖 inkform 自己的状态**——Strapi 的 MySQL 是另一边，两边靠 `formula_id` 对号。
- 怎么验证：`tests/test_persist.py`（往返、原子写、写失败要抛、旧快照兼容）、
  `tests/test_evidence.py`；实测重启后 `F-xxxx` 与导入新料仍在。

## 备选方案

- 直接上 PostgreSQL/SQLite —— 推迟：先证明「不丢」这件事，数据量上来（或要多写者）再换。
- 只存内存 + 靠 Strapi 当唯一真相 —— 否决：判定与审计是内核产生的，不属于 Strapi。

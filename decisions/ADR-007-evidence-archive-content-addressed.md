# ADR-007：原件留档用 sha256 内容寻址 + 篡改可验

- 日期：2026-12-28
- 状态：生效
- 影响面：`modules/evidence.py`、`api/dispatcher.py` 的 `/api/imports` 与 `/api/evidence/<sha>`、`modules/import_flow.py`

## 背景

L-06 要求「资料历史能追溯到原件」。在此之前，档案里只留了原件的**文件名**和 sha256，
字节本身在抽取之后就没了——「这个数值出自哪份 TDS」只能答一半。

## 决定

**原件按 sha256 存成 `<dir>/<sha256>.<ext>`（内容寻址），附一份 `index.json`**：
- 同内容只存一份（去重）；写入即算哈希，读取时**重算**并与文件名比对，不符标 `tampered`；
- `GET /api/evidence/<sha256>` 查「在不在、有没有被改」；
- 两条导入路径都归档：REST `evidence_path` 与 `import-dir --evidence-dir`（含 poller）。

## 后果

- 好处：数值可反查到原始文件；文件被改过会被发现；不依赖文件系统 mtime。
- 代价 / 约束：归档目录会持续增长（目前没有清理策略）；文件是原样副本，涉及商业机密时要注意权限。
- 怎么验证：`tests/test_evidence.py`（put/get、去重、篡改、空内容拒绝、目录批量归档）。

## 备选方案

- 只存文件名 + 哈希 —— 否决：字节没了，「原件」不存在。
- 原文存数据库 BLOB —— 否决：数据库更重，且与 ADR-004 的零依赖方向相反。

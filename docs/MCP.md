# MCP / REST 调用（MCP.md）

> 对应需求清单 H 段（H-01~H-06）。**任何程序（含 LLM 客户端）调用校验，都走同一套规则、留同一种证据。**
> 最后更新：2026-12-24。

---

## 它是什么

- **REST 调度器**（`api/dispatcher.py`）：materials / rules / validate / publish / audit 的 JSON 接口
- **MCP 层**（`mcp/server.py`）：11 个工具，**读写分离**；写工具要授权；**每次调用进审计**
- **MCP over HTTP**（`mcp/http.py`）：把上面那层挂成一个真端点 `POST /mcp`

三者共用同一个 `State`（材料目录 + 规则集 + 审计日志）。

---

## 两个入口（先看这里，别调错端口）

| 入口 | 起法 | 地址 | 用途 |
|---|---|---|---|
| **REST** | `serve --port 8800` | `http://127.0.0.1:8800/api/*` | 人工/管理台/脚本，配方 CRUD、校验、门禁、审计、AI 澄清与候选、生成级反馈 |
| **MCP** | `mcp-serve --port 8799` | `http://127.0.0.1:8799/mcp` | 给 LLM 客户端挂工具（11 个），读写分离，默认只读 |

**两者是两个进程，端口不同**：REST 上没有 `/mcp`，MCP 上也没有 `/api/*`——别在 8800 上找 `/mcp`。
要接 LLM 客户端 → 起 `mcp-serve`；要建配方/看门禁/审计 → 起 `serve`。

---

## 起服务

```bash
# 起一个 MCP HTTP 端点，服务研究数据当目录
python -m inkform.cli mcp-serve --port 8799 \
  --research data/materials-researched.json

# 要允许写工具（默认关）——显式加 --allow-write
python -m inkform.cli mcp-serve --port 8799 --allow-write

# 要鉴权——配一个 token（不带 X-MCP-Token 就 401）
python -m inkform.cli mcp-serve --port 8799 --token s3cret
```

端点：`http://127.0.0.1:8799/mcp`，**POST JSON**。

---

## 协议（JSON over POST /mcp）

```jsonc
// 1) 初始化
{"method": "initialize"}
// → {"protocolVersion": "...", "serverInfo": {"name": "inkform-mcp", "version": "0.1.0"}, "capabilities": {"tools": {}}}

// 2) 列工具
{"method": "tools/list"}
// → {"tools": [{"name": "list_materials", "description": "..."}, ...]}

// 3) 调工具
{"method": "tools/call", "name": "validate_formula",
 "arguments": {"formula": {...}}, "caller": "claude"}
// → {"result": [200, {...verdict, coverage_pct, unverified, findings, snapshot...}]}
```

- **`caller`**（可选）会记进审计：`mcp:<caller>`——能回答「这是 AI 调的，还是人调的」。
- 工具返回沿用 `[状态码, 结果]`：`200` 成功；`403` 写工具未授权；`404` 工具不存在。

---

## 11 个工具

| 工具 | 读/写 | 干什么 |
|---|---|---|
| `list_materials` | 读 | 目录列表 |
| `get_material` | 读 | 单个料 + TDS |
| `search_rules` | 读 | 规则库 |
| `list_recipes` | 读 | （暂无）配方历史 |
| `get_audit_trail` | 读 | 审计事件 |
| `validate_formula` | 读 | **跑确定性判定** |
| `generate_candidates` | 写 | AI 候选（*AI 永不写判定*） |
| `create_experiment` | 写 | 记一条实验 |
| `record_test_result` | 写 | 记一个检测结果 |
| `submit_feedback` | 写 | 试产反馈 → 档案 |
| `import_material_datasheet` | 写 | 暂存一份资料（**不直接写目录**） |

**读开放，写要 `--allow-write`**；写工具就算有 token 没授权也是 403。

---

## 用 curl 试一下

```bash
# 列工具
curl -s -X POST http://127.0.0.1:8799/mcp -H 'Content-Type: application/json' \
  -d '{"method":"tools/list"}' | python -m json.tool

# 列材料
curl -s -X POST http://127.0.0.1:8799/mcp -H 'Content-Type: application/json' \
  -d '{"method":"tools/call","name":"list_materials","arguments":{}}' | python -m json.tool

# 跑一次校验
curl -s -X POST http://127.0.0.1:8799/mcp -H 'Content-Type: application/json' \
  -d '{"method":"tools/call","name":"validate_formula","arguments":{"formula":{"solutions":[{"title":"s","lines":[{"material_code":"ACR60-BAC","parts":50},{"material_code":"BAC","parts":50}]}]}}}' | python -m json.tool
```

---

## REST 调度器（在代码里直接调）

```python
from inkform.api.dispatcher import State, dispatch

st = State(materials=[...])
code, out = dispatch(st, "POST", "/api/validate", {
    "formula": {"solutions": [{"title": "s", "lines": [{"material_code": "M1", "parts": 100}]}]},
    "maturity": "D1",
})
code, out = dispatch(st, "POST", "/api/publish", {"verdict": "advisory"})   # -> 422 被拒
```


### 带门禁的配方路由（真流程）

| 路由 | 做什么 |
|---|---|
| `POST /api/formulas` | 建一条配方 → **当场算出 verdict**（不信 body 里带的结论）→ 进 `validating` |
| `GET /api/formulas` | 列表（id / name / state / verdict） |
| `GET /api/formulas/<id>` | 详情（含 validation / versions） |
| `POST /api/formulas/<id>/validate` | 复核（可带 `maturity` 等参数），版本 +1 |
| `POST /api/formulas/<id>/publish` | **门禁**：verdict=pass 才 → `published`；advisory/warn/reject → **422 带 reason**，状态停在 `reviewing` |

- 状态机是 `draft → designing → validating → reviewing → published → frozen → retired`；
  create 时直接 `validating`，publish 前会在 `reviewing` 等。
- 只有 `published` 的配方算「正式历史」（`state.formulas.published()`）。
- 每条动作都进审计（`formula.create` / `formula.validate` / `formula.publish` / `formula.publish-refused`）。

端点：`GET /api/materials`、`GET /api/materials/<code>`、`GET /api/rules`、`GET /api/ruleset/version`、
`GET /api/audit`、`POST /api/validate`、`POST /api/publish`、`POST /api/rules`、`POST /api/materials`。

---

## 安全与边界

- **token 可选**：配了 token 就必须带 `X-MCP-Token`（或 `?token=`），否则 401；
- **写要授权**：`--allow-write` 不开，写工具一律 403；
- **每次调用进审计**（读也记），谁调的、调的什么；
- **AI 永远不会拿到判定权**：`validate_formula` 走的是规则+计算，不是模型；`generate_candidates` 只出提交物。
- **这个 HTTP 入口不是完整 MCP 规范的逐位实现**（没有 stdio、没有 SSE）。方法名保持 `initialize / tools/list / tools/call`，
  方便一个 stdio→http 桥接层转发。真接 Claude Desktop 等客户端时，需要一个 bridge 或把这层包成 MCP SDK 的 server。

---

## 测试守着这些

```bash
python -m pytest tests/test_mcp_http.py tests/test_p1_more.py -q
```
- initialize / tools/list / tools/call
- token 401、写工具 403
- **真 socket** 往返（起服务 → POST → 拿结果）
- 审计里能看出 `mcp:<caller>`

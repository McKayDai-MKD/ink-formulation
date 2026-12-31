# InkFormulation（ink-formulation）

官网 **https://inkformulation.dev** · [状态](https://inkformulation.dev/docs/) · [架构](https://inkformulation.dev/architecture/) · [安装](https://inkformulation.dev/install/)

> **现在是什么状态、下一步做什么** → [docs/STATUS.md](docs/STATUS.md)
> **分档与模块（D×G）** → [docs/MODULES.md](docs/MODULES.md)
> **路线图与逐模块诚实标注** → [docs/ROADMAP.md](docs/ROADMAP.md)
> **决策记录（为什么这样定）** → [decisions/README.md](decisions/README.md)
> **架构（四层五铁律）** → [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
> **架构细图（每层完成项/缺失项）** → [docs/ARCHITECTURE-DETAIL.md](docs/ARCHITECTURE-DETAIL.md)
> **做不到什么** → [docs/LIMITS.md](docs/LIMITS.md)
> **什么叫「做完了」** → [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md)
> **厂家资料导入** → [docs/IMPORT.md](docs/IMPORT.md)
> **MCP / REST 调用** → [docs/MCP.md](docs/MCP.md)
> **从 D0 走到 D1** → [docs/guides/from-d0-to-d1.md](docs/guides/from-d0-to-d1.md)

**这个项目不是 AI 产品，是配方系统的地基。** AI 只提建议，判定来自规则和计算。

一个油墨配方系统该有的四件东西：**料号档案**（原料从哪来、数据从哪来）、**配方对象**（组成 + 工艺 + 版本）、**规则与计算**（判定只能来自这里）、**实验反馈**（越用越准）。模型只是其中一层——它提议，软件核对，人拍板。**关掉 AI，判决照样能跑。**

现在这个仓库是这四件东西的**骨架**：材料库（Strapi）、一句话需求 → 两套配方的草稿流程（Dify 工作流，AI 层）、一个把配方数字算出来的计算服务（`calc-service`）、以及把它们连起来的插件。**它不是成品，也不该被当成 AI 驱动的系统来读**——AI 那一层是可拔掉的；真正要长起来的是另外三件。

**2026-12 起，另起了核心包 `src/inkform`（250 个测试）**：料号档案 / 配方 / 规则六类 / 确定性计算 / 门禁 / 状态机 / 审计 / 导入确认 / 原件留档 / REST（55+ 路由）/ MCP（11 工具）/ D×G 分档 / D0 水印；AI 层已实测接 DeepSeek（`deepseek-chat`，`INKFORM_LLM_ENDPOINT` 可配）。旧的 `calc-service` / `cms` / `dify` 保留为「现状」，核心包稳了再决定收编或退役。

This is a skeleton, not a product. No real formula ever went through it, and the
materials in it are invented.

```
calc-service/   calculation engine + HTTP API       Python, 16 tests
cms/            Strapi 5: catalogue, rule library, run logs   + seed/ example data
dify/           the workflow (22 nodes) + its tool plugin
infra/          docker compose for the CMS side
```

## How it fits together

```mermaid
flowchart LR
    U["User: one line of<br/>requirements"] --> W["Dify workflow<br/>dify/ink-formula-workflow.yml"]
    S[("Strapi<br/>cms/")]
    LLM["Hosted LLM<br/>7 calls per run"]
    W -->|"4 HTTP GETs"| S
    W --> LLM
    LLM -->|"technical spec,<br/>two drafted formulas"| W
    W -->|"3 tool calls"| P["Dify plugin<br/>dify/plugin"]
    P -->|"run logs"| S
    W --> O["Output: the two formulas,<br/>as written by the model"]
    K["calc-service<br/>/calc-formula"]
    P -->|"invoke-calc"| K
```

Each run of the workflow:

1. reads substrates, print types, materials and tags from Strapi;
2. asks a model to write the target technical spec from the requirement;
3. asks the model to draft two formulas — one free to go beyond the catalogue, one
   mainly from it;
4. asks the model to format them as JSON;
5. saves the prompts, the answers and the JSON to Strapi.

Steps 2 to 4 are model output. The only deterministic component is `calc-service`,
which computes solids, density, VOC and cost from parts by weight and says whether the
result passes a limit. The workflow calls it through the plugin's `invoke-calc` tool
between the formatting step and the save step. **What the model wrote is a
submission, not a verdict — the verdict comes from the calculator and the rules.**

## The pieces

### `calc-service` — the calculation core

Parts by weight in; solids, density, VOC and cost out; constraint checks; and a
solver that reports the VOC floor a resin cannot cross instead of inventing a
dilution that does not work.

```bash
cd calc-service && pip install -r requirements.txt && python -m pytest -q   # 16 tests
python app.py        # http://localhost:5000
```

Detail and a worked example: [calc-service/README.md](calc-service/README.md).

### `cms` — Strapi 5

Ten content types: six for the catalogue (materials, chemical categories, material
types, tags, substrates, print types), one for the rule library (`property-rule`,
with six kinds of tag-based rule), three for run logs. The schemas are in the
repository; the records are not, so `cms/seed/` provides a fictional example
catalogue and a script that loads it.

```bash
cd cms && npm install && npm install better-sqlite3 && cp .env.example .env
npm run develop      # http://localhost:1337/admin
python seed/seed.py --base-url http://localhost:1337 --token <api-token>
```

Detail: [cms/README.md](cms/README.md).

### `dify` — the workflow and the plugin

The workflow needs Dify 1.21.0 and a DeepSeek API key; its seven LLM nodes call
`deepseek-v4-flash` through the official `langgenius/deepseek` plugin (thinking
mode off — see `dify/README.md`). The plugin has four tools: three save results to
Strapi, one checks a formula with the calculator (and the workflow calls it
between the formatting step and the save step).

```bash
cd dify/plugin && python -m pytest -q tests          # 25 tests
dify plugin package . -o ink-formulation-system.difypkg
```

Import steps and a node-by-node explanation: [dify/README.md](dify/README.md).

### `infra` — compose for the CMS side

nginx + Strapi + MySQL + Redis + the calculator. Dify is not included; it has its own
compose file upstream. Detail: [infra/README.md](infra/README.md).

## What is wired, and what is not

| Piece | State |
|---|---|
| 核心包 `src/inkform` | **250 tests 全绿**；REST 55+ 路由、MCP 11 工具、门禁/状态机/审计/导入/持久化 |
| 规则库（企标 / 合同） | **已可录**：`POST /api/rules/import`，无 source 整批拒；没有来源的规则不投票 |
| 真实模型 | **已接 DeepSeek**（`inkform modules/llm.py`，`INKFORM_LLM_ENDPOINT` 可配）；只提建议，不判对错 |
| AI 契约层 | 澄清 / 候选核对 / 纠偏 / 拒否抑制 / 版本化 |
| 旧件 `calc-service` / `cms` / `dify` | 保留为「现状」；核心包稳了再决定收编或退役 |
| Workflow → Strapi reads and writes | wired; needs `STRAPI_TOKEN` set after import |
| Plugin save tools | wired; fail loudly when Strapi rejects a write |
| Plugin `invoke-calc` → calculator | wired into the workflow; verdict advisory, not a gate |
| Run logs | written by the three save tools; nothing reads them |

## What is not in the repository

- **No fine-tuned model.** The workflow calls a hosted model through its provider.
  The three run-log collections record every call — prompt in, answer out — which is
  the shape of a fine-tuning dataset, but no trained weights are part of this.
- **No optimisation.** Nothing searches for a formula that meets a set of targets;
  the model proposes, the calculator checks.
- **No real materials.** Every material, range and rule in `cms/seed/` and
  `calc-service/data/` is invented.

## Why four parts instead of one monolith

The split is about who edits what:

| Component | Who changes it | How often |
|---|---|---|
| `cms` | the formulator | whenever a material is added |
| `dify` | whoever owns the prompts | while tuning |
| `calc-service` | a developer | when a regulation changes |
| `infra` | whoever runs the box | rarely |

A single service would push all four into one deploy, and the formulator would be
waiting on a developer to add a resin.

## Provenance

`calc-service` was written for this publication; the original calculation service
was a stub that returned `"OK"`. `cms/`, `dify/` and `infra/` come from the original
project, with internal hostnames and credentials removed and the read and write
tools repaired.

MIT.

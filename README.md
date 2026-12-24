# ink-formulation

> **现在是什么状态、下一步做什么** → [docs/STATUS.md](docs/STATUS.md)
> **分档与模块（D×G）** → [docs/MODULES.md](docs/MODULES.md)
> **路线图与逐模块诚实标注** → [docs/ROADMAP.md](docs/ROADMAP.md)

An ink formulation assistant that was built end to end but never put into service:
a raw-material catalogue in Strapi, a Dify workflow that drafts two formulas from a
one-line requirement, a calculation service that checks a formula's numbers, and a
Dify plugin that connects them.

It is published as a reference for how the pieces of a domain-specific AI tool fit
together, not as a product. No real formula ever went through it, and the materials in
it are invented.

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
    P -.->|"invoke-calc<br/>not wired into the workflow yet"| K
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
result passes a limit. The plugin's `invoke-calc` tool can send a drafted formula
there and return the verdict — but the shipped workflow does not call it. Adding the
node takes a minute; [dify/README.md](dify/README.md) shows which one.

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
| Workflow → Strapi reads and writes | wired; needs `STRAPI_TOKEN` set after import |
| Plugin save tools | wired; fail loudly when Strapi rejects a write |
| Plugin `invoke-calc` → calculator | works and tested, but no node in the workflow calls it |
| Rule library (`property-rule`) | schema and two example rule sets; nothing reads it |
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

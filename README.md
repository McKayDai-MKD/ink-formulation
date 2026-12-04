# ink-formulation

A complete (if unused) ink formulation system: a raw-material catalogue, a calculation engine,
an AI workflow that drafts formulas, and a plugin that moves data between them.

Four parts, one repository, because they only make sense together:

```
calc-service/   calculation engine + HTTP API     — Python, 15 tests
cms/            Strapi 5: catalogue, formulas, print types, substrates
dify/           the formula-generation workflow + its Strapi plugin
infra/          docker compose for the CMS stack
```

## How it fits together

```mermaid
flowchart LR
    U["Formulator"] -->|"1. pick substrate, print type,<br/>colour target, constraints"| D["Dify workflow<br/>ink-formula-workflow.yml"]
    D -->|"2. read catalogue"| P["Dify plugin<br/>ink-formulation-system"]
    P -->|"GET /api/materials<br/>/substrates /print-types"| C["Strapi<br/>raw-material catalogue"]
    C --> P --> D
    D -->|"3. draft formula"| U
    U -->|"4. check it"| K["calc-service<br/>/calc-formula"]
    K -->|"solids · density · VOC · cost<br/>blockers and warnings"| U
    U -->|"5. save"| C
```

Step 4 is the part worth arguing about. The workflow can draft anything; the calculator is the
only component that can say *this won't pass* — and it's deterministic, so the same formula
always gets the same verdict.

## The pieces

### `calc-service` — the calculation core

Parts-by-weight in; solids, density, VOC and cost out; constraint checks; and a solvent-reduction
solver that reports the floor it cannot cross instead of inventing a dilution that doesn't work.

```bash
cd calc-service && pip install -r requirements.txt && python app.py
cd calc-service && python -m pytest -q     # 15 tests
```

Full detail in [calc-service/README.md](calc-service/README.md).

### `cms` — Strapi 5

Holds the raw-material catalogue (`materials`), substrates, print types, tags and the formula
records. The Dify plugin reads from these collections, so **the material list is data, not code** —
a formulator adds a resin in the admin panel and the workflow sees it on the next run.

```bash
cd cms && cp .env.example .env        # fill in the five secrets
npm install && npm run develop        # http://localhost:1337/admin
```

### `dify` — workflow + plugin

`ink-formula-workflow.yml` is a Dify workflow (1,566 lines) that takes a substrate, print type
and colour target, pulls the eligible materials from Strapi, and drafts a formula with reasoning.

`plugin/` is the Dify tool plugin it calls: four read tools over the Strapi catalogue, two write
tools for saving the result. Build it with `dify plugin package ./plugin`.

Import the workflow in Dify → Studio → Import DSL. It references `http://host.docker.internal:1337`
for the CMS — change that to wherever your Strapi actually listens.

### `infra` — compose for the CMS stack

nginx + Strapi + MySQL + Redis. Dify is **not** included: it has its own compose file upstream
and bundling it would mean maintaining a fork of it. See [infra/README.md](infra/README.md).

## Why four parts instead of one monolith

The split isn't architectural purity, it's about who edits what:

| Component | Who changes it | How often |
|---|---|---|
| `cms` | formulator | daily — new materials, new substrates |
| `dify` | whoever owns the prompt | weekly while tuning |
| `calc-service` | developer | when the regulations change |
| `infra` | whoever runs the box | rarely |

A single service would push all four into one deploy, and the formulator would be waiting on a
developer to add a resin.

## Status

**Never put into service.** The system was built to prove the shape: the catalogue, the workflow,
the plugin and the compose file all work in isolation, but no real formulation ever went through
the whole loop. No client data is included — the catalogue in `cms` and the ten materials in
`calc-service/data/` are examples.

That's also why it's published: as a reference for how the pieces of a domain-specific AI tool
fit together, not as a product.

MIT.

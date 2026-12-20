# cms — Strapi 5

The content layer: the raw-material catalogue, the rule library and the run logs,
all in one Strapi 5 instance (`@strapi/strapi` 5.14). The Dify workflow reads the
catalogue over the Content API; the plugin's three save tools write the run logs back.

The schemas are code (`src/api/`, `src/components/`), so a fresh instance has the
right content types the first time it starts. What it does not have is records: the
database starts empty. `seed/` fixes that with a fictional example catalogue.

## Content types

Ten content types in three groups (names as shown in the admin panel):

| Group | Collection (`api::…`) | Holds |
|---|---|---|
| Catalogue | `material` (核心-材料库) | a raw material: type, chemical category, tags, conductivity flag, and min/max ranges for viscosity, conductivity, density, molecular weight, surface tension and solids |
| Catalogue | `material-chemical-category` | what a material is chemically — aromatic, ester, acrylate, … |
| Catalogue | `material-type-tag` | the coarse class: solvent, resin, pigment, additive |
| Catalogue | `tag` | the vocabulary the workflow uses to filter and describe materials |
| Catalogue | `substrate` | what gets printed on — PET, paper, foil |
| Catalogue | `print-type` | the process — flexo, gravure, screen, inkjet |
| Rule library | `property-rule` (核心规则表) | one rule set per print type + substrate: required viscosity / conductivity / density ranges, molecular-weight and VOC ceilings, and six kinds of tag-based rule |
| Run logs | `llm-requirement-analysis` (需求解析) | the requirement-analysis call: system prompt, user prompt, raw answer, requirement |
| Run logs | `llm-formula-generation` (配方生成) | the formula-generation call, same four fields |
| Run logs | `formula-history` (配方历史表) | the structured result: substrate, print type, the solutions with their lines, the raw answer, room for production feedback |

All ten have Draft & Publish enabled, and the write tools create **drafts**. A record
only becomes "published" when someone presses Publish in the admin panel.

### The rule library

`property-rule` is the most interesting schema in the repository and the one nothing
reads yet. Each rule set carries:

| Field | Kind of rule |
|---|---|
| `Viscosity_Requirement`, `Conductivity_Requirement`, `DensityRequirement` | min/max ranges the finished ink must fall in |
| `UpperLimitOfMolecularWeight`, `VOCLimit` | ceilings |
| `QuantityRules` | a tagged material may be limited by `count` or by `usage` |
| `MutualExclusionRules` | tags that must not appear together (conductive + insulating) |
| `DependencyRules` | one tag requires another (`水性` requires `消泡`) |
| `ConditionalRules` | required and banned tags |
| `CompatibilityRules` | a minimum, maximum or exact ratio between two tagged groups, in `wt%` or `vol%` |
| `DefaultRule` | how to treat untagged materials: `allow` or `restrict`, up to `max_untagged_ratio` |

The workflow reads substrates, print types, materials and tags. **It does not read
`property-rule`**, and no code in this repository evaluates these rules — the LLM is
asked to design within them only through what reaches its prompt. The schema and
two example rule sets are here as the starting point for a deterministic checker.

## Run it

```bash
npm install
npm install better-sqlite3      # local runs default to SQLite; the driver is not a dependency
cp .env.example .env            # replace the five placeholder secrets
npm run develop                 # http://localhost:1337/admin
```

Generate each secret with `openssl rand -base64 32`. For a database other than
SQLite set `DATABASE_CLIENT`, `DATABASE_HOST`, `DATABASE_PORT`, `DATABASE_NAME`,
`DATABASE_USERNAME` and `DATABASE_PASSWORD`; `config/database.ts` lists every
variable it reads.

`../infra/docker-compose.yaml` runs the same code in a container with MySQL.

## First run: one command

On the Docker host, after `docker compose up -d --build` has finished and
`http://<host>:1337/_health` answers `204`:

```bash
bash cms/bootstrap.sh
```

That creates the first administrator, mints an API token with the permissions listed
below, loads the example catalogue and prints how many records each collection holds.
The token is written to `cms/.api-token`. Set `ADMIN_PASSWORD` to choose the
administrator password; a random one is generated when you leave it unset.

It is safe to run again: the administrator is reused, the token is replaced and
records that already exist are skipped. On a machine without `curl`, `openssl` or
`python3`, do the three steps by hand instead (next two sections).

Verified on 2026-12-18 against Strapi 5.14 in Docker: administrator, token, 56
records, and every count read back through the Content API.

## Create an API token by hand

Settings → API Tokens → Create new API token.

| Who uses it | Permissions needed |
|---|---|
| the workflow's four read nodes and the plugin's three save tools | find on `substrate`, `print-type`, `material`, `tag`; create on `llm-requirement-analysis`, `llm-formula-generation`, `formula-history` |
| the seed script below | find + create on the seven catalogue and rule collections |

Paste the token as the workflow environment variable `STRAPI_TOKEN` and as the
plugin credential `strapi_token`.

The token also needs the custom action `api::formula-history.formula-history.full`
if you read a formula with its nested lines (see "Reading a formula with its lines").

## Reading a formula with its lines

`Formula_Solutions` is a repeatable component whose `lines` is another repeatable
component. Strapi 5 only populates **one level** by default: `?populate=*` returns
the solutions with their `Title` but the `lines` array comes back empty, even though
the rows are in the database.

`GET /api/formula-histories/:documentId/full` populates both levels in one call:

```bash
curl -H "Authorization: Bearer <api-token>" \
  http://localhost:1337/api/formula-histories/<documentId>/full
```

It is implemented in `src/api/formula-history/controllers/formula-history.ts`
(`full` action) and exposed by `routes/01-custom-formula-history.ts`. The API
token needs the permission `api::formula-history.formula-history.full`;
`bootstrap.sh` grants it.

## Load the example catalogue by hand

The database is empty on a fresh install, and the workflow can only draft formulas
from what it finds there. `seed/` holds a small fictional catalogue — 12 materials,
6 substrates, 5 print types, 17 tags, 10 chemical categories, 4 material types and
2 rule sets — shaped exactly like the schemas.

```bash
python seed/seed.py --dry-run                  # check the data against the schemas, writes nothing
python seed/seed.py --base-url http://localhost:1337 --token <api-token>
```

Running it twice is safe: entries that already exist are skipped. The values are
illustrative, not measured — replace them with your own materials before using any
output. Eleven of the twelve materials share their names with the catalogue in
`../calc-service/data/materials.json`, which is what lets the calculator check a
formula drafted from this catalogue.

```bash
python -m pytest -q seed/tests       # seed script, against an in-memory stand-in for Strapi
```

## Known gaps

- The materials extraction prompt in the workflow asks for a `supply.supply_name`
  field (supplier). The `material` schema has no supplier field; the prompt treats
  it as optional.
- Material properties are ranges (min/max), while `calc-service` works with single
  values per material. The two catalogues are kept in step by hand.

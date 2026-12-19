# dify — the workflow and its plugin

`ink-formula-workflow.yml` is a Dify workflow (DSL version 0.3.0) that turns one
sentence of requirements into two drafted ink formulas and saves every step to
Strapi. `plugin/` is the tool plugin it calls.

## What the workflow does

Twenty-three nodes; the titles are in Chinese because it was written in Chinese.

| Step | Nodes | What happens |
|---|---|---|
| Input | `开始` | one required text field, `UserRequirement`, up to 256 characters |
| Read the catalogue | four HTTP GET nodes | `substrates`, `print-types`, `materials?populate=*`, `tags` from Strapi |
| Normalise | `抽取JSON基材类型`, `抽取JSON印刷类型`, `抽取JSON标签`, `抽取JSON材料库` | LLM nodes turn each JSON answer into plain lists: one name per line, and a tab-separated table of materials |
| Understand the need | `需求分析` | an LLM writes the target technical spec (substrate, print process, key properties, constraints), preferring the catalogue's standard names |
| Draft | `配方生成` | an LLM drafts **two** formulas: one free to go beyond the catalogue, one mainly from it, each with wt% ratios and process parameters |
| Format | `格式化文本结果为JSON格式` | an LLM turns the prose into JSON: `Substrate`, `PrintType`, `Formula_Solutions[].lines[]` |
| Check | `用计算器校验配方` | the plugin's `invoke-calc` tool sends each solution to `calc-service`: solids, density, VOC, cost, per-solution verdict |
| Save | three tool nodes | requirement analysis, raw formula answer and structured formula go to Strapi |
| Output | `结束`, `显示需求对应的技术指标` | the raw answer, the technical spec and the calculator result (`calc_result`) |

Between the LLM steps, five `切分…Thinking` code nodes strip the `<think>…</think>`
block a reasoning model may emit. If there is no such block they pass the text
through unchanged.

The calculator node was added on 2026-12-19: the two drafting steps are LLM calls
and nothing else measures them, so `calc_result` in the run output now carries the
deterministic verdict for each solution (and the share of the formula the
calculator could actually check).

## What it needs before import

1. **Dify 1.21.0** — the version this workflow was last imported and run on
   (2026-12-19). The DSL is 0.3.0 and Dify imports it, upgrading it to its own 0.7.0.
2. **The DeepSeek plugin** from the Dify marketplace (`langgenius/deepseek`) and a
   DeepSeek API key on the provider's credentials. All seven LLM nodes use
   `deepseek-v4-flash` through it, with `thinking: false` — the model's thinking
   mode is on by default, and with it on the formatting node sometimes answered
   with an empty shell (`{"Substrate":"","Formula_Solutions":[]}`); switching it
   off fixed that. If you run another model, change `name` / `provider` on all
   seven model blocks.
3. **The tool plugin from `plugin/`**, built and installed — see `plugin/README.md`.
   The workflow file pins the plugin by its build checksum; if Dify reports the
   dependency as unresolved after you installed the local package, open the plugin's
   page in Dify, copy its identifier, and replace `plugin_unique_identifier` under
   `dependencies:` with it (it has been updated to the 0.1.0 build here).
4. **Strapi with the example catalogue** loaded, and an API token — see `../cms/README.md`.
5. **A Strapi URL reachable from the Dify container.** The file says
   `http://host.docker.internal:1337`; replace all four occurrences if yours differs.
   On Linux Docker `host.docker.internal` is not resolved by default: give the
   `api`, `worker` and `ssrf_proxy` services `extra_hosts: ["host.docker.internal:host-gateway"]`,
   and add the host's IP to `SSRF_PROXY_ALLOW_PRIVATE_IPS` — otherwise the four HTTP
   nodes are blocked by Dify's SSRF protection (see "Running Dify 1.21.0" below).
6. **A token in the `STRAPI_TOKEN` environment variable.** The workflow declares it
   empty; paste your API token into it after import (Workflow → Environment
   Variables). The four HTTP nodes send it as `Authorization: Bearer {{#env.STRAPI_TOKEN#}}`.
   Do not type the token into the nodes themselves: the DSL is exported as-is.

Then: Dify → Studio → Import DSL → select `ink-formula-workflow.yml`.

## Running Dify 1.21.0 next to the Strapi stack

The `docker/` folder of Dify 1.21.0 is the deployment. On a host where port 80 is
already taken, set these in its `.env` before `docker compose up -d`:

```bash
EXPOSE_NGINX_PORT=3000          # 80 is used by something else
VECTOR_STORE=qdrant             # weaviate's image is pulled from a registry that may be unreachable
COMPOSE_PROFILES=qdrant,postgresql,collaboration
DIFY_AGENT_LOCAL_SANDBOX_AUTH_TOKEN=<openssl rand -hex 32>
FORCE_VERIFYING_SIGNATURE=false # unsigned local plugin packages
```

`docker compose up -d` then brings up 15 services (14 long-running, one one-shot
`init_permissions` that exits 0). First start takes about a minute; the API answers
`/console/api/setup` once it is ready.

First-run setup can be done from the CLI instead of the browser:

```bash
# create the administrator (POST /console/api/setup)
curl -s -X POST http://localhost:3000/console/api/setup -H 'Content-Type: application/json' \
  -d '{"email":"admin@ink.local","name":"Ink Admin","password":"<password>","language":"zh-Hans"}'

# log in -> cookie + csrf_token. Password is base64-encoded, not plain text.
PW=$(printf '%s' '<password>' | base64 -w0)
curl -s -c /tmp/d.cookie -X POST http://localhost:3000/console/api/login \
  -H 'Content-Type: application/json' -d "{\"email\":\"admin@ink.local\",\"password\":\"$PW\"}"

# install a local plugin package: upload -> identifier -> install
curl -s -b /tmp/d.cookie -H "X-CSRF-Token: $(awk '$6=="csrf_token"{print $7}' /tmp/d.cookie)" \
  -X POST http://localhost:3000/console/api/workspaces/current/plugin/upload/pkg \
  -F pkg=@ink-formulation-system.difypkg
# -> {"unique_identifier": "mckaydai-mkd/ink-formulation-system:0.1.0@...", ...}
curl -s -b /tmp/d.cookie -H "X-CSRF-Token: ..." -X POST \
  http://localhost:3000/console/api/workspaces/current/plugin/install/pkg \
  -H 'Content-Type: application/json' \
  -d '{"plugin_unique_identifiers":["<unique_identifier above>"]}'

# import the workflow
curl -s -b /tmp/d.cookie -H "X-CSRF-Token: ..." -X POST http://localhost:3000/console/api/apps/imports \
  -H 'Content-Type: application/json' \
  -d "$(python3 -c 'import json;print(json.dumps({"mode":"yaml-content","yaml_content":open("ink-formula-workflow.yml",encoding="utf-8").read()}))')"
```

Every console write needs both the session cookie and the `X-CSRF-Token` header
(taken from the login's `csrf_token` cookie); without it the API answers
`401 CSRF token is missing or invalid`.

### Reaching Strapi on the host from inside the Dify containers

The four HTTP nodes call `http://host.docker.internal:1337`. On Linux that name is
not resolved by default, and Dify's SSRF proxy refuses private destinations. Both
must be fixed or every HTTP node fails with `503`:

1. add `extra_hosts: ["host.docker.internal:host-gateway"]` to the `api`, `worker`
   and `ssrf_proxy` services in `docker-compose.yaml`;
2. put the host's IP (and the docker gateway, which is what `host.docker.internal`
   resolves to) in `SSRF_PROXY_ALLOW_PRIVATE_IPS`, e.g.
   `SSRF_PROXY_ALLOW_PRIVATE_IPS=192.168.0.50,172.17.0.0/16`;
3. `docker compose up -d` to recreate those containers.

Without step 2 the error is explicit:
`Access to 'http://host.docker.internal:1337/api/substrates' was blocked by SSRF protection`.

## Add the calculator check

The node is already in the file: `用计算器校验配方` sits between
`切分格式化文本结果为Thinking` and `保存配方详细信息到数据库`
(`FormulaData` = `{{#切分格式化文本结果为Thinking.result#}}`), and the `结束` node
outputs its result as `calc_result`. Its output lists, per solution, the calculated
properties, the verdict, and any material the calculator does not know.

The matching only works for materials that are in `../calc-service/data/materials.json`.
The prompt lets the model use materials from the Strapi catalogue, so load the
catalogue from `../cms/seed` and add your real materials to both places — the CMS
for the model to choose from, the calculator for the arithmetic. In a live run the
calculator reported e.g. `coverage_pct: 46.0` when half the formula was material
names it did not know.

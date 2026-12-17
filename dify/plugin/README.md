# ink-formulation-system — Dify plugin

Four tools: three write the workflow's intermediate and final results into Strapi, one
sends the drafted formula to `calc-service` for checking.

| Tool | Writes to | Parameters |
|---|---|
| `save-llm-requirement-analysis` | `llm-requirement-analyses` | `SystemPrompts`, `UserPrompts`, `llmResponseText`, `Requirement` |
| `save-llm-formula-generation` | `llm-formula-generations` | same four |
| `save-llm-formula-result` | `formula-histories` | `FormulaData` (the JSON from the formatting step), `LLMOutput` (raw answer), `Requirement` |
| `invoke-calc` | reads `calc-service` | `FormulaData` — the same JSON |

`invoke-calc` is the bridge to the calculator. For every solution in `FormulaData` it
matches each line against the calculator's catalogue (by code, English name or Chinese
name), sends the matched lines to `POST /calc-formula`, and returns the properties,
the verdict and the findings — plus the lines it could not match and the share of the
formula (in %) that was actually checked. A solution with no matching line is
reported as `skipped`, not as a pass.

The workflow in `../ink-formula-workflow.yml` uses the three save tools and does **not**
call `invoke-calc` yet; `../README.md` shows the node to add.

## Credentials

Set once when the plugin is installed (Dify → Plugins → the plugin's three-dot menu →
Authorize):

| Credential | Value |
|---|---|
| `strapi_url` | e.g. `http://host.docker.internal:1337` |
| `strapi_token` | an API token with find access to `substrate` and create access to the three log collections |
| `calc_service_url` | e.g. `http://host.docker.internal:5020` |

The credentials are checked when saved: Strapi must answer `GET /api/substrates` and
calc-service `GET /health`, or the form explains which one failed.

A rejected write now raises an error naming the collection and the HTTP status.
Earlier the tools printed Strapi's error answer and still reported `success`.

## Build and install

```bash
pip install -r requirements.txt
dify plugin package . -o ink-formulation-system.difypkg
```

Upload the `.difypkg` in Dify → Plugins → Install from local package, then enter the
credentials above. Install the plugin **before** importing the workflow: the DSL
declares a dependency on `mckay/ink-formulation-system`.

## Tests

```bash
python -m pytest -q tests
```

Fourteen tests. They need `requests` and, for the last one, `flask` — that test starts
the real `calc-service` from `../../calc-service` and checks a formula against it.

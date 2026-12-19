# ink-formulation-system — Dify plugin

Four tools: three write the workflow's intermediate and final results into Strapi, one
sends the drafted formula to `calc-service` for checking.

| Tool | Writes to | Parameters |
|---|---|---|
| `save-llm-requirement-analysis` | `llm-requirement-analyses` | `SystemPrompts`, `UserPrompts`, `llmResponseText`, `Requirement` |
| `save-llm-formula-generation` | `llm-formula-generations` | same four |
| `save-llm-formula-result` | `formula-histories` | `FormulaData` (the JSON from the formatting step), `LLMOutput` (raw answer), `Requirement` |
| `invoke-calc` | reads `calc-service` | `FormulaData` — the same JSON |

`invoke-calc` is the bridge to the calculator. For every solution in `FormulaData` it
matches each line against the calculator's catalogue (by code, English name or Chinese
name, plus a small alias table for names a model writes differently — `水` for
`去离子水`, `钛白粉` for `金红石型钛白粉`), sends the matched lines to
`POST /calc-formula`, and returns the properties, the verdict and the findings — plus
the lines it could not match and the share of the formula (in %) that was actually
checked. A solution with no matching line is reported as `skipped`, not as a pass.

`Weight` may be a JSON number (`30`, `30.0`) or text (`"30"`, `"30%"`); the workflow's
last LLM node emits a number. An earlier version accepted only the `%` form, which
made every line unmatched and the check silently saw nothing.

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

`dify` is the Dify Plugin CLI (a single binary, releases page of
`langgenius/dify-plugin-daemon`, e.g. `dify-plugin-linux-amd64`). The package also
excludes `tests/` — it is not needed at runtime.

Upload the `.difypkg` in Dify → Plugins → Install from local package, then enter the
credentials above. Install the plugin **before** importing the workflow: the DSL
declares a dependency on the plugin.

The plugin's `author` must be a **lowercase** GitHub handle (`mckaydai-mkd`), the same
in `manifest.yaml`, `provider/*.yaml` and every `tools/*.yaml`. A mixed-case author
(`McKayDai-MKD`) makes the plugin daemon reject the upload with
`plugin_unique_identifier is not valid` — the check is on the identifier string, so
the error looks like a parsing failure of the package rather than an author problem.

### Self-hosted Dify

Two settings matter on a self-hosted instance (checked against Dify 1.21.0):

- **`FORCE_VERIFYING_SIGNATURE=false`** in `docker/.env` (then recreate `plugin_daemon`).
  With the default `true` the daemon only accepts signed packages from the
  marketplace; an unsigned local `.difypkg` is refused.
- The **plugin daemon must reach PyPI** the first time the plugin starts: it builds a
  Python environment for it (`pip install dify_plugin>=0.11.0`). On a host that cannot
  reach PyPI, point it at a mirror (`PIP_MIRROR_URL`).

## Tests

```bash
python -m pytest -q tests
```

25 tests. They need `requests` and, for the last one, `flask` — that test starts
the real `calc-service` from `../../calc-service` and checks a formula against it.

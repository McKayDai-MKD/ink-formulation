# ink-formulation-system — Dify plugin

Tool plugin that connects a Dify workflow to the Strapi catalogue. Six tools:

| Tool | Direction | What it does |
|---|---|---|
| `lookup-materials` | read | eligible raw materials, filtered by category/tag |
| `lookup-substrates` | read | available substrates and their constraints |
| `lookup-print-types` | read | process types and solvent tolerance |
| `lookup-tags` | read | the tag vocabulary used for filtering |
| `save-formula` | write | stores a drafted formula with its target properties |
| `save-formula-log` | write | records the run: inputs, reasoning, output |

Authentication: every tool takes `strapi_url` and `strapi_token` at call time. Configure them as
workflow environment variables — never in the YAML you commit.

```bash
pip install -r requirements.txt
dify plugin package ./ -o ink-formulation-system.difypkg
```

Then upload the `.difypkg` in Dify → Plugins → Install from local package.

## Known gap

The tools assume the field names used by the original Strapi instance (`materials`, `substrates`,
`printTypes`, `tags`). If your content model differs, adjust the payloads — they're 40–80 lines
each and contain no clever logic.

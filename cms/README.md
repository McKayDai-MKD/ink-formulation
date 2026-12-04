# cms — Strapi 5

The content layer for the formulation system. Four collections matter:

| Collection | Holds |
|---|---|
| `materials` | raw materials: name, category, solids, density, price, supplier, regulatory flags |
| `substrates` | what gets printed on — film, paper, board |
| `print-types` | process constraints: flexo, gravure, screen, their solvent tolerance |
| `tags` | free-form labels used by the workflow to filter candidates |
| `formulas` | the saved output: lines, target properties, revision history |

The Dify plugin reads these over the content API, which is why the catalogue is here rather than
in the calculator: a formulator adds a resin in the admin panel and the next workflow run already
knows about it, with no deploy.

## Run it

```bash
cp .env.example .env
# fill in APP_KEYS, API_TOKEN_SALT, ADMIN_JWT_SECRET, TRANSFER_TOKEN_SALT, JWT_SECRET
# each one: openssl rand -base64 32

npm install
npm run develop      # http://localhost:1337/admin
```

First run creates an admin account. Then create a **read-only API token** under
Settings → API Tokens — that's the `strapi_token` the Dify plugin needs.

## Schema

`src/api/` isn't in this repository: the collections were created through the admin panel on the
original instance and the schema files were never committed. Recreate them with the fields listed
above, or point an existing Strapi at the Dify plugin and adjust the field names in
`../dify/plugin/tools/*.py` — they're plain `requests` calls.

This is the main reason the repository is a reference rather than a runnable product.

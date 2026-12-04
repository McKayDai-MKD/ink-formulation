# infra — reference deployment

`docker compose up` brings up four containers: nginx in front, the calculator, Strapi, and
MySQL + Redis behind it.

**This is a reference, not a product.** It was scaffolded to prove the shape of the system and
never went into service. Nothing here is hardened: no backups, no log rotation, no TLS
termination, default ports. Read it as "here's how the pieces fit", not "deploy this".

## Before you start

```bash
cp .env.example .env
# then fill in every value it asks for — the compose file refuses to start without them
```

Strapi needs `APP_KEYS`, `API_TOKEN_SALT`, `ADMIN_JWT_SECRET`, `TRANSFER_TOKEN_SALT` and
`JWT_SECRET`. Generate each one with:

```bash
openssl rand -base64 32
```

`STRAPI_TOKEN` is the calculator's credential for reading the CMS — create it in
Strapi → Settings → API Tokens.

## Layout

| Service | Port | Purpose |
|---|---|---|
| `nginx` | 890 | reverse proxy, routes `/api` to the calculator and everything else to Strapi |
| `calc_service` | 5020 → 5000 | the formulation calculator |
| `headless_cms` | 1337 | Strapi 4 admin and content API |
| `mysql` | 3306 | Strapi's database |
| `redis` | 6379 | Strapi's cache |

Both application images are built from the sibling directories, not pulled — edit the source
and `docker compose up --build`.

## Where's Dify?

Not here, on purpose. Dify ships its own compose file and updates it often; vendoring a copy
would mean tracking their changes forever. Run it separately (upstream: `docker/docker-compose.yaml`
in the Dify repository) and point the workflow at this stack's Strapi.

The compose file in this directory brings up the **CMS side only**: nginx, Strapi, MySQL, Redis,
and the calculator.

If you run both on one host, give Dify its own network and let the workflow reach Strapi at
`http://host.docker.internal:1337` — or the container name, if they share a network.

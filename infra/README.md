# infra — reference deployment

`docker compose up --build` starts five containers: nginx in front, Strapi, its
MySQL and Redis, and the calculator.

**This is a reference, not a product.** It was scaffolded to show how the pieces fit.
Nothing here is hardened: no backups, no log rotation, no TLS, a MySQL root password
you choose yourself. Read it as "here is how the pieces fit", not "deploy this".

## Before you start

```bash
cp .env.example .env
# fill in every value — compose refuses to start without them
```

Strapi needs `APP_KEYS`, `API_TOKEN_SALT`, `ADMIN_JWT_SECRET`, `TRANSFER_TOKEN_SALT`
and `JWT_SECRET`. Generate each with:

```bash
openssl rand -base64 32
```

`MYSQL_ROOT_PASSWORD` is the MySQL root password; Strapi uses the same account.

## Layout

| Service | Port on the host | Purpose |
|---|---|---|
| `nginx` | 890 | `/` goes to Strapi (admin panel and `/api`), `/calc/` to the calculator — `/calc/health` reaches `/health` |
| `calc_service` | 5020 → 5000 | the formulation calculator; the plugin's `calc_service_url` points here |
| `headless_cms` | 1337 | Strapi 5; the workflow reads `http://host.docker.internal:1337` |
| `mysql` | 3308 → 3306 | Strapi's database, named `strapi` |
| `redis` | — | Strapi's cache |

All images are built from the sibling directories, not pulled. MySQL data is kept in
`./mysql_data`.

## After it is up

Wait for `http://localhost:1337/_health` to answer `204` (about 20 seconds on a
fresh database), then run:

```bash
bash ../cms/bootstrap.sh
```

This creates the first administrator, an API token and the example catalogue in one
go, and prints how many records each collection holds. The token lands in
`../cms/.api-token`.

Then point the plugin at `http://host.docker.internal:1337` and
`http://host.docker.internal:5020`, using that token as `strapi_token`.

To do the same by hand: open `http://localhost:1337/admin`, create the administrator,
create an API token (Strapi → Settings → API Tokens) with the permissions listed in
`../cms/README.md`, and run `python ../cms/seed/seed.py --base-url http://localhost:1337 --token <api-token>`.

This compose file was brought up on 2026-12-18 (Docker 29, Compose 2.40) and all
five services answered: Strapi `/_health` 204, the calculator `/health` 200, nginx
`/admin` 200 and `/calc/health` 200.

## Where's Dify?

Not here, on purpose. Dify ships its own compose file and updates it often; keeping a
copy would mean tracking their changes forever. Run it separately (upstream:
`docker/docker-compose.yaml` in the Dify repository) and let its workflow reach this
stack at `http://host.docker.internal:1337`.

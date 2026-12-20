#!/bin/bash
# First-run bootstrap for the ink-formulation stack, so nobody has to click through
# the admin panel to get a working instance:
#
#   1. create the first Strapi administrator (or log in if one exists)
#   2. mint a custom API token with the permissions the seed script and the plugin need
#   3. load the example catalogue
#   4. print how many records each collection holds, read back through the Content API
#
# Run it on the Docker host, right after `docker compose up -d --build`:
#
#   bash bootstrap.sh                          # generates a random admin password
#   ADMIN_PASSWORD='...' bash bootstrap.sh     # choose your own
#
# The API token is written to .api-token next to this script (mode 600).
# Safe to run again: the admin is reused, the token is replaced, seeded rows are skipped.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
B="${STRAPI_URL:-http://127.0.0.1:1337}"
ADMIN_EMAIL="${ADMIN_EMAIL:-admin@ink.local}"
ADMIN_PASSWORD="${ADMIN_PASSWORD:-$(openssl rand -base64 18 | tr -d '/+=')}"
J='Content-Type: application/json'
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# 1) administrator: register on a fresh instance, otherwise log in
code=$(curl -s -o "$TMP/auth.json" -w '%{http_code}' -X POST "$B/admin/register-admin" -H "$J" \
  -d "{\"firstname\":\"Ink\",\"lastname\":\"Admin\",\"email\":\"$ADMIN_EMAIL\",\"password\":\"$ADMIN_PASSWORD\"}")
if [ "$code" = "200" ]; then
  echo "administrator created: $ADMIN_EMAIL"
else
  code=$(curl -s -o "$TMP/auth.json" -w '%{http_code}' -X POST "$B/admin/login" -H "$J" \
    -d "{\"email\":\"$ADMIN_EMAIL\",\"password\":\"$ADMIN_PASSWORD\"}")
  [ "$code" = "200" ] || { echo "could not register or log in (HTTP $code): $(cat "$TMP/auth.json")" >&2; exit 1; }
  echo "logged in as $ADMIN_EMAIL"
fi
TOK=$(python3 -c "import json;print(json.load(open('$TMP/auth.json'))['data']['token'])")

# 2) custom API token. Strapi 5 names a permission api::<uid>.<uid>.<verb>.
#    A token name must be unique, so replace the one an earlier run left behind.
LIST="$B/admin/api-tokens?name=ink-bootstrap&pageSize=1"
for id in $(curl -s -H "Authorization: Bearer $TOK" "$LIST" | python3 -c "
import json, sys
for token in json.load(sys.stdin)['data']:
    if token['name'] == 'ink-bootstrap':
        print(token['id'])
"); do
  curl -s -o /dev/null -X DELETE "$B/admin/api-tokens/$id" -H "Authorization: Bearer $TOK"
done
P=$(python3 - "$ADMIN_EMAIL" <<'PY'
import json, sys
uids = ['material-chemical-category', 'material-type-tag', 'print-type', 'substrate', 'tag', 'material',
        'property-rule', 'formula-history', 'llm-formula-generation', 'llm-requirement-analysis']
perms = [f"api::{u}.{u}.{v}" for u in uids for v in ('create', 'find', 'findOne', 'update')]
# custom action: GET /api/formula-histories/:documentId/full returns the nested lines
perms.append("api::formula-history.formula-history.full")
print(json.dumps({"name": "ink-bootstrap", "type": "custom", "lifespan": None,
                  "description": "created by bootstrap.sh", "permissions": perms}))
PY
)
code=$(curl -s -o "$TMP/token.json" -w '%{http_code}' -X POST "$B/admin/api-tokens" \
  -H "Authorization: Bearer $TOK" -H "$J" -d "$P")
[ "$code" = "201" ] || { echo "could not create the API token (HTTP $code): $(cat "$TMP/token.json")" >&2; exit 1; }
ATOK=$(python3 -c "import json;print(json.load(open('$TMP/token.json'))['data']['accessKey'])")
( umask 077; printf '%s' "$ATOK" > "$HERE/.api-token" )
echo "API token written to $HERE/.api-token"

# 3) example catalogue
python3 "$HERE/seed/seed.py" --base-url "$B" --token "$ATOK"

# 4) what the Content API now returns. Drafts are not published, so these numbers
#    count the published records only.
python3 - "$B" "$ATOK" <<'PY'
import json, sys, urllib.parse, urllib.request
base, token = sys.argv[1], sys.argv[2]
print("\npublished records per collection:")
for name in ('materials', 'substrates', 'print-types', 'tags', 'property-rules',
             'material-chemical-categories', 'material-type-tags'):
    query = urllib.parse.urlencode({'pagination[pageSize]': 1, 'pagination[withCount]': 'true'})
    request = urllib.request.Request(f"{base}/api/{name}?{query}", headers={'Authorization': f'Bearer {token}'})
    total = json.load(urllib.request.urlopen(request))['meta']['pagination']['total']
    print(f"  {name:28s} {total}")
PY

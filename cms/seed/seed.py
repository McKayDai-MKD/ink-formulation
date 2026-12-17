#!/usr/bin/env python3
"""Load the example catalogue into a running Strapi. Standard library only.

    python seed.py --base-url http://localhost:1337 --token <api-token>
    python seed.py --base-url http://localhost:1337 --token <api-token> --dry-run

`--dry-run` validates the data files against the content-type schemas and writes
nothing (no token needed).

Why a script and not a bootstrap hook: the content types are already in this
repository (src/api/), but records live in the database, and most people want the
example data only once, on a fresh instance, and only when they ask for it.

Data files in ./data are listed in dependency order. A value written as
{"@tag": "快干"} is a reference: it is replaced with the documentId of the `tag`
entry whose unique field equals "快干". That entry must be created earlier in the
same run (or already exist). Running the script twice is safe: an entry whose
unique field already exists is skipped.

Before running: the API token needs find + create permission on the collections
below (Strapi → Settings → API Tokens). Entries are created as drafts.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"
API_DIR = HERE.parent / "src" / "api"
COMPONENT_DIR = HERE.parent / "src" / "components"

# singular collection name -> field that makes an entry unique
COLLECTIONS = [
    ("material-chemical-category", "chemical_core"),
    ("material-type-tag", "material_type"),
    ("print-type", "print_type"),
    ("substrate", "substrate"),
    ("tag", "Tag"),
    ("material", "name"),
    ("property-rule", "RuleID"),
]

REF_PREFIX = "@"


class SeedError(RuntimeError):
    pass


def schema(singular: str) -> dict:
    path = API_DIR / singular / "content-types" / singular / "schema.json"
    if not path.exists():
        raise SeedError(f"no schema at {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def component_schema(spec: dict) -> dict:
    """Attributes of a component field's schema (e.g. `rule.quantity-rule`)."""
    group, name = spec["component"].split(".")
    path = COMPONENT_DIR / group / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8"))["attributes"]


def relation_target(attributes: dict, field: str) -> str | None:
    """`api::tag.tag` -> `tag` for relation fields, else None."""
    spec = attributes.get(field) or {}
    if spec.get("type") != "relation":
        return None
    return spec["target"].split("::")[-1].split(".")[0]


def resolve(value, attributes: dict, field: str, created: dict, where: str):
    """Replace {"@collection": key} references with documentIds created earlier."""
    if isinstance(value, dict):
        if len(value) == 1 and next(iter(value)).startswith(REF_PREFIX):
            reference = next(iter(value))[len(REF_PREFIX):]
            target = relation_target(attributes, field)
            if target != reference:
                raise SeedError(f"{where}: field {field!r} points at {target!r}, reference says {reference!r}")
            key = value[REF_PREFIX + reference]
            if key not in created.get(reference, {}):
                raise SeedError(f"{where}: no {reference} entry {key!r} exists before {where} uses it")
            return created[reference][key]
        def child(key: str) -> dict:
            spec = attributes.get(key) or {}
            return component_schema(spec) if spec.get("type") == "component" else attributes

        return {k: resolve(v, child(k), k, created, where) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve(v, attributes, field, created, where) for v in value]
    return value


def check_keys(row: dict, attributes: dict, where: str) -> None:
    for key in row:
        if key not in attributes:
            raise SeedError(f"{where}: no field {key!r} in the schema")
    for key, spec in attributes.items():
        if spec.get("required") and key not in row:
            raise SeedError(f"{where}: required field {key!r} is missing")


def validate(singular: str, row: dict, created: dict) -> dict:
    """Check one record against its content-type schema and return the resolved payload."""
    attributes = schema(singular)["attributes"]
    label = next((row[k] for k in ("name", "RuleID", "Tag", "substrate", "print_type", "material_type", "chemical_core") if isinstance(row.get(k), str)), "?")
    where = f"{singular} {label!r}"
    check_keys(row, attributes, where)
    payload = resolve(row, attributes, "", created, where)
    for key, spec in attributes.items():
        if spec.get("type") == "component" and key in payload:
            sub = component_schema(spec)
            rows = payload[key] if spec.get("repeatable") else [payload[key]]
            for item in rows:
                check_keys(item, sub, f"{where} → {key}")
    return payload


def request(method: str, url: str, token: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        url, data=data, method=method, headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        hint = " — the API token needs find and create permission on this collection" if exc.code == 403 else ""
        raise SeedError(f"Strapi answered HTTP {exc.code} for {method} {url}: {detail}{hint}") from exc
    except urllib.error.URLError as exc:
        raise SeedError(f"cannot reach Strapi at {url}: {exc.reason}") from exc


def plural(singular: str) -> str:
    return schema(singular)["info"]["pluralName"]


def existing(base: str, token: str, singular: str, unique: str) -> dict:
    """unique-field value -> documentId, for entries already in Strapi."""
    url = f"{base}/api/{plural(singular)}?fields[0]={unique}&limit=100"
    return {row[unique]: row["documentId"] for row in request("GET", url, token).get("data", [])}


def seed(base: str, token: str, dry_run: bool = False) -> list[dict]:
    base = base.rstrip("/")
    created: dict[str, dict[str, str]] = {}
    summary = []
    for singular, unique in COLLECTIONS:
        rows = json.loads((DATA_DIR / f"{singular}.json").read_text(encoding="utf-8"))
        known = {} if dry_run else existing(base, token, singular, unique)
        created.setdefault(singular, {}).update(known)
        made = skipped = 0
        for row in rows:
            payload = validate(singular, row, created)
            if row[unique] in created[singular]:
                skipped += 1
                continue
            if dry_run:
                document_id = "dry-run"
            else:
                result = request("POST", f"{base}/api/{plural(singular)}", token, {"data": payload})
                document_id = result.get("data", {}).get("documentId")
                if not document_id:
                    raise SeedError(f"Strapi created {singular} {row[unique]!r} but returned no documentId: {result}")
            created[singular][row[unique]] = document_id
            made += 1
        summary.append({"collection": singular, "created": made, "skipped": skipped})
    return summary


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Load the example catalogue into Strapi.")
    parser.add_argument("--base-url", default=os.environ.get("STRAPI_URL", "http://localhost:1337"), help="Strapi root URL (default: http://localhost:1337)")
    parser.add_argument("--token", default=os.environ.get("STRAPI_TOKEN", ""), help="API token with create permission")
    parser.add_argument("--dry-run", action="store_true", help="validate the data against the schemas, write nothing")
    args = parser.parse_args(argv)
    if not args.token and not args.dry_run:
        parser.error("--token is required (or set STRAPI_TOKEN); --dry-run needs no token")
    try:
        summary = seed(args.base_url, args.token, args.dry_run)
    except SeedError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for item in summary:
        print(f"{item['collection']:28} created {item['created']:>3}   skipped {item['skipped']:>3}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

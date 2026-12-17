"""The seed against an in-memory stand-in for Strapi.

The stand-in enforces what the real one would reject: unknown fields, missing required
fields and references to entries that do not exist. What it cannot check is Strapi's
own handling of relation payloads — run the script once against a live instance after
changing anything in data/.
"""

import http.server
import json
import sys
import threading
from pathlib import Path

import pytest

SEED = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SEED))

import seed  # noqa: E402


class FakeStrapi:
    """Minimal Content API: POST /api/{plural}, GET /api/{plural}?fields[0]=unique."""

    def __init__(self, status_for=None):
        self.store = {}
        self.posts = []
        self.status_for = status_for or {}
        handler = self._handler()
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def _handler(self):
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def _reply(self, status, payload):
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(payload).encode())

            def do_GET(self):
                path, _, query = self.path.partition("?")
                plural = path.removeprefix("/api/")
                for singular, unique in seed.COLLECTIONS:
                    if seed.plural(singular) == plural:
                        rows = outer.store.get(singular, {})
                        self._reply(200, {"data": [{"documentId": doc, unique: key} for key, doc in rows.items()]})
                        return
                self._reply(404, {"error": "not found"})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                plural = self.path.removeprefix("/api/")
                if plural in outer.status_for:
                    self._reply(outer.status_for[plural], {"error": {"message": "Forbidden"}})
                    return
                for singular, unique in seed.COLLECTIONS:
                    if seed.plural(singular) != plural:
                        continue
                    data = body["data"]
                    attributes = seed.schema(singular)["attributes"]
                    unknown = set(data) - set(attributes)
                    if unknown:
                        self._reply(400, {"error": {"message": f"unknown fields {sorted(unknown)}"}})
                        return
                    outer.posts.append((singular, data))
                    document_id = f"{singular}-{len(outer.store.get(singular, {})) + 1}"
                    outer.store.setdefault(singular, {})[data[unique]] = document_id
                    self._reply(200, {"data": {"documentId": document_id}})
                    return
                self._reply(404, {"error": "not found"})

            def log_message(self, *args):
                pass

        return Handler

    def close(self):
        self.server.shutdown()


@pytest.fixture
def strapi():
    fake = FakeStrapi()
    yield fake
    fake.close()


def test_dry_run_validates_every_file_without_network():
    summary = seed.seed("http://localhost:1337", "", dry_run=True)
    counts = {item["collection"]: item["created"] for item in summary}
    assert counts["material"] == 12 and counts["tag"] == 17 and counts["property-rule"] == 2


def test_first_run_creates_everything_once(strapi):
    summary = seed.seed(strapi.url, "token")
    assert sum(item["created"] for item in summary) == 56
    assert all(item["skipped"] == 0 for item in summary)


def test_second_run_creates_nothing(strapi):
    seed.seed(strapi.url, "token")
    strapi.posts.clear()
    summary = seed.seed(strapi.url, "token")
    assert all(item["created"] == 0 for item in summary)
    assert strapi.posts == []


def test_relations_are_sent_as_document_ids(strapi):
    seed.seed(strapi.url, "token")
    carbon = next(data for singular, data in strapi.posts if singular == "material" and data["name"] == "炭黑")
    assert carbon["material_type"] == "material-type-tag-3"  # 颜料, the third material type
    assert carbon["tags"] == ["tag-12", "tag-13"]  # 导电, 高着色力
    rule = next(data for singular, data in strapi.posts if singular == "property-rule")
    assert rule["PrintType"] == "print-type-2" and rule["SubstrateType"] == "substrate-1"
    assert rule["QuantityRules"][0]["target_tag"] == "tag-1"  # 快干
    assert rule["DefaultRule"]["untagged_handling"] == "restrict"


def test_unknown_field_is_rejected_before_any_request():
    row = {"chemical_title": "x", "chemical_core": "x", "bogus": 1}
    with pytest.raises(seed.SeedError, match="no field 'bogus'"):
        seed.validate("material-chemical-category", row, {})


def test_missing_required_field_is_rejected():
    with pytest.raises(seed.SeedError, match="required field 'is_conductive'"):
        seed.validate("material", {"name": "x"}, {})


def test_reference_to_a_missing_entry_is_rejected():
    row = json.loads((seed.DATA_DIR / "material.json").read_text(encoding="utf-8"))[0]
    row["material_type"] = {"@material-type-tag": "does not exist"}
    with pytest.raises(seed.SeedError, match="no material-type-tag entry 'does not exist'"):
        seed.validate("material", row, {"tag": {"快干": "tag-1"}})


def test_reference_to_the_wrong_collection_is_rejected():
    row = json.loads((seed.DATA_DIR / "material.json").read_text(encoding="utf-8"))[0]
    row["material_type"] = {"@tag": "快干"}  # material_type is not a relation to tags
    with pytest.raises(seed.SeedError, match=r"points at 'material-type-tag', reference says 'tag'"):
        seed.validate("material", row, {"tag": {"快干": "tag-1"}})


def test_forbidden_write_names_the_collection(strapi):
    strapi.status_for[seed.plural("material")] = 403
    with pytest.raises(seed.SeedError, match="HTTP 403.*permission"):
        seed.seed(strapi.url, "token")


def test_unreachable_host_is_reported():
    with pytest.raises(seed.SeedError, match="cannot reach Strapi"):
        seed.seed("http://127.0.0.1:9", "token")

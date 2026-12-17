import pytest

from tools.strapi_client import post_entry


def test_post_entry_wraps_data_and_sends_bearer(stub):
    base, live = stub
    live.routes = {("POST", "/api/llm-requirement-analyses"): (200, {"data": {"documentId": "abc123"}})}
    entry = post_entry(base + "/", " tok ", "/api/llm-requirement-analyses", {"Requirement": "PET"})
    assert entry == {"documentId": "abc123"}
    method, path, body = live.calls[0]
    assert (method, path) == ("POST", "/api/llm-requirement-analyses")
    assert body == {"data": {"Requirement": "PET"}}


def test_post_entry_raises_on_rejection(stub):
    base, live = stub
    live.routes = {("POST", "/api/formula-histories"): (403, {"error": {"message": "Forbidden"}})}
    with pytest.raises(RuntimeError, match="HTTP 403"):
        post_entry(base, "tok", "/api/formula-histories", {"Formula_ID": "x"})


def test_post_entry_requires_url_and_token():
    with pytest.raises(ValueError):
        post_entry("", "tok", "/api/tags", {})
    with pytest.raises(ValueError):
        post_entry("http://x", "  ", "/api/tags", {})

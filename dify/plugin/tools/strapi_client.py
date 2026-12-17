"""One POST to the Strapi Content API, with the HTTP status checked.

Every write tool in this plugin goes through here. Strapi answers 403 when the API
token lacks permission for a collection and 400 when a required field is missing; the
earlier tools printed that body and still reported success.
"""

from __future__ import annotations

from typing import Any

import requests


def post_entry(
    strapi_url: str,
    token: str,
    path: str,
    data: dict[str, Any],
    timeout: float = 30.0,
) -> dict:
    """POST `{"data": ...}` to `<strapi_url><path>` and return the created entry."""
    base = strapi_url.strip().rstrip("/")
    if not base or not token.strip():
        raise ValueError("strapi_url and strapi_token must both be configured")
    response = requests.post(
        base + path,
        json={"data": data},
        headers={"Authorization": f"Bearer {token.strip()}"},
        timeout=timeout,
    )
    if response.status_code >= 400:
        raise RuntimeError(
            f"Strapi rejected the write to {path}: HTTP {response.status_code} {response.text[:300]}"
        )
    try:
        return response.json().get("data", {})
    except ValueError as exc:
        raise RuntimeError(f"Strapi returned a non-JSON answer for {path}") from exc

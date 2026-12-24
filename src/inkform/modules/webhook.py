"""Event callbacks / webhooks (H-06).

After an audit event (publish / refusal / feedback), a subscriber gets a JSON
POST with the event. The transport is injectable so tests never touch the
network; `http_post` is the real one (stdlib only).
"""

from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass, field


@dataclass
class Event:
    event: str            # formula.published | formula.refused | feedback.added
    payload: dict = field(default_factory=dict)


class WebhookDispatcher:
    def __init__(self, urls: list[str] | None = None, transport=None) -> None:
        self.urls = list(urls or [])
        self.transport = transport or self._http_post
        self.sent: list[tuple[str, Event]] = []

    def emit(self, event: str, payload: dict) -> list[bool]:
        ev = Event(event, payload)
        out = []
        for url in self.urls:
            try:
                ok = self.transport(url, {"event": event, **payload})
            except Exception:
                ok = False
            self.sent.append((url, ev))
            out.append(bool(ok))
        return out

    @staticmethod
    def _http_post(url: str, payload: dict) -> bool:
        req = urllib.request.Request(
            url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=10) as r:
            return 200 <= r.status < 300

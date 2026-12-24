"""Load a factory-datasheet JSON into ImportProposal list (for staging).

No AI in here: this is the "extractor produced these fields" contract. An
extraction service (AI layer, separate) is expected to produce the same shape.
"""

from __future__ import annotations

import json
from pathlib import Path

from inkform.model.importing import ImportProposal


def load_material_imports(path: str | Path) -> list[ImportProposal]:
    """Read a JSON of datasheets: [{"name":..., "fields":{...}, ...}, ...]."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = raw.get("datasheets", [])
    return [
        ImportProposal(
            name=str(d.get("name", "")),
            fields={k: float(v) for k, v in (d.get("fields") or {}).items()},
            supplier=str(d.get("supplier", "")),
            source_doc=str(d.get("source_doc", "")),
            source_page=str(d.get("source_page", "")),
            confidence=dict(d.get("confidence") or {}),
        )
        for d in raw
        if d.get("name")
    ]


def load_fixture(path: str | Path) -> dict:
    """Read a validate fixture (materials + formula + rules)."""
    return json.loads(Path(path).read_text(encoding="utf-8"))

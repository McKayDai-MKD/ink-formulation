"""Load factory datasheets: JSON (the extractor's output contract) or CSV (a
standard template), plus a helper to turn a loaded datasheet into a proposal.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from inkform.model.importing import ImportProposal

_FIELDS = ("solids", "density", "voc", "price")


def load_material_imports(path: str | Path) -> list[ImportProposal]:
    """Read a JSON of datasheets: [{"name":..., "fields":{...}, ...}, ...]."""
    p = Path(path)
    if p.suffix.lower() == ".csv":
        return _load_csv(p)
    raw = json.loads(p.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = raw.get("datasheets", [])
    return [
        ImportProposal(
            name=str(d.get("name", "")),
            code=str(d.get("code", "") or ""),
            fields={k: float(v) for k, v in (d.get("fields") or {}).items()},
            supplier=str(d.get("supplier", "")),
            source_doc=str(d.get("source_doc", "")),
            source_page=str(d.get("source_page", "")),
            confidence=dict(d.get("confidence") or {}),
        )
        for d in raw
        if d.get("name")
    ]


def _load_csv(p: Path) -> list[ImportProposal]:
    """Standard template: name,supplier,solids,density,voc,price,source_doc,source_page"""
    out: list[ImportProposal] = []
    with p.open("r", encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            name = (row.get("name") or "").strip()
            if not name:
                continue
            fields = {}
            for k in _FIELDS:
                v = (row.get(k) or "").strip()
                if v != "":
                    try:
                        fields[k] = float(v)
                    except ValueError:
                        pass
            out.append(ImportProposal(
                name=name,
                code=(row.get("code") or "").strip(),
                fields=fields,
                supplier=(row.get("supplier") or "").strip(),
                source_doc=(row.get("source_doc") or "").strip(),
                source_page=(row.get("source_page") or "").strip(),
            ))
    return out


def load_fixture(path: str | Path) -> dict:
    """Read a validate fixture (materials + formula + rules)."""
    return json.loads(Path(path).read_text(encoding="utf-8"))

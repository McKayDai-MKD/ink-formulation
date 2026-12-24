"""Material (料号) — ARCHITECTURE.md §4.

A material is the only thing a formula line may reference. No free-text names.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Name normalisation
# ---------------------------------------------------------------------------

# Full-width brackets / punctuation come from suppliers; ASCII spellings come
# from LLMs. They name the same material. Fold one to the other so that
# "热塑性丙烯酸树脂（60%二甲苯溶液）" and "热塑性丙烯酸树脂(60% 二甲苯溶液)"
# compare equal.
_SPACE_RE = re.compile(r"\s+", re.UNICODE)
_BRACKETS = str.maketrans({"（": "(", "）": ")", "【": "[", "】": "]", "［": "[", "］": "]"})
_DASH = str.maketrans({"–": "-", "—": "-", "－": "-"})


def normalize_name(text: str) -> str:
    """Fold a material name to a comparison key.

    - NFKC (full-width -> half-width, compat forms)
    - brackets and dashes to ASCII
    - drop every whitespace character
    - lower-case (ASCII)
    """
    s = unicodedata.normalize("NFKC", str(text or ""))
    s = s.translate(_BRACKETS).translate(_DASH)
    s = _SPACE_RE.sub("", s)
    return s.lower()


# ---------------------------------------------------------------------------
# Material
# ---------------------------------------------------------------------------

STATUS_ACTIVE = "active"
STATUS_RETIRED = "retired"
STATUS_REPLACED = "replaced"


@dataclass(frozen=True)
class TdsValue:
    value: float | None = None
    unit: str = ""
    source_page: str = ""
    audited_by: str = ""      # A-02: who entered it
    audited_at: str = ""      # A-02: when


@dataclass
class Material:
    code: str                       # unique code, e.g. ACR60
    name: str                       # catalogue spelling
    supplier: str = ""
    category: str = ""
    tags: list[str] = field(default_factory=list)
    aliases: list[str] = field(default_factory=list)
    tds: dict[str, TdsValue] = field(default_factory=dict)
    tds_version: str = ""
    tds_doc: str = ""
    evidence: str = ""              # A-02/L-06: the original datasheet kept with the material
    evidence_hash: str = ""         # A-02/L-06: sha256 of that file
    history: list = field(default_factory=list)   # A-01: [{field, from, to, by, at}]
    status: str = STATUS_ACTIVE
    replaced_by: str = ""

    def __post_init__(self) -> None:
        if not self.code or not self.name:
            raise ValueError("material needs code and name")

    def keys(self) -> set[str]:
        """All comparison keys this material answers to."""
        out = {normalize_name(self.code), normalize_name(self.name)}
        out.update(normalize_name(a) for a in self.aliases)
        return {k for k in out if k}

    def matches(self, name: str) -> bool:
        return normalize_name(name) in self.keys()

    @property
    def is_active(self) -> bool:
        return self.status == STATUS_ACTIVE


def build_index(materials: list[Material]) -> dict[str, Material]:
    """name-key -> Material. Raises on a key bound to two different codes."""
    index: dict[str, Material] = {}
    for m in materials:
        for k in m.keys():
            existing = index.get(k)
            if existing is not None and existing.code != m.code:
                raise ValueError(
                    f"ambiguous material key {k!r}: {existing.code} vs {m.code}"
                )
            index[k] = m
    return index


def resolve(name: str, index: dict[str, Material]) -> Material | None:
    """Resolve a free-text material name to a known material (or None)."""
    return index.get(normalize_name(name))

"""Controlled vocabularies (A-05): substrates, print types, tags, stages.

Everything that rules and formulas refer to by name ("凹印油墨", "吸收性",
"树脂") must live in one editable dictionary, so a typo cannot silently
become a new category.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from inkform.model.material import normalize_name


@dataclass
class Dictionary:
    name: str
    entries: list[str] = field(default_factory=list)
    aliases: dict[str, str] = field(default_factory=dict)

    def has(self, value: str) -> bool:
        k = normalize_name(value)
        if not k:
            return False
        if any(normalize_name(e) == k for e in self.entries):
            return True
        return any(normalize_name(a) == k for a in self.aliases)

    def canonical(self, value: str) -> str:
        """Return the dictionary spelling, or '' when unknown."""
        k = normalize_name(value)
        for e in self.entries:
            if normalize_name(e) == k:
                return e
        for a, canon in self.aliases.items():
            if normalize_name(a) == k:
                return canon
        return ""

    def add(self, entry: str, aliases: list[str] | None = None) -> None:
        if not self.has(entry):
            self.entries.append(entry)
        for a in aliases or []:
            self.aliases[a] = entry


def default_dictionaries() -> dict[str, Dictionary]:
    """The starter dictionaries (editable; see profiles)."""
    return {
        "substrates": Dictionary("substrates", ["吸收性", "非吸收性"],
                                 {"纸张": "吸收性", "塑料": "非吸收性", "薄膜": "非吸收性"}),
        "print_types": Dictionary("print_types",
                                  ["凹印油墨", "柔印油墨", "网印油墨", "喷墨", "胶印油墨",
                                   "UV油墨", "雕刻凹印"],
                                  {"凹版": "凹印油墨", "柔版": "柔印油墨", "丝印": "网印油墨"}),
        "tags": Dictionary("tags", ["树脂", "颜料", "溶剂", "助剂", "固化剂", "水", "填料"]),
        "stages": Dictionary("stages", ["预混", "分散", "研磨", "调漆", "过滤"]),
    }

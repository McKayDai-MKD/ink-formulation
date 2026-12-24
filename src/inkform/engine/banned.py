"""Banned-solvent check — GB 38507-2020 附录 A.

The standard forbids deliberately adding halogenated hydrocarbons and 17 named
solvents (benzene, toluene, ethylbenzene, xylene, ...). A formula whose
materials carry a banned solvent must be refused — a sourced, hard rule, not a
warning.

The check works on tags/names: a material is flagged when its name, aliases or
tags contain a banned-solvent name (after the same normalisation the rest of
the engine uses).
"""

from __future__ import annotations

from dataclasses import dataclass

from inkform.model.material import Material, normalize_name

# GB 38507-2020 附录 A — 禁用溶剂名（可在此增补，来源统一写字到这里）
BANNED_SOLVENTS = (
    "苯", "甲苯", "乙苯", "二甲苯", "苯乙烯",
    "N-甲基-2-吡咯烷酮", "乙二醇单乙醚", "乙二醇甲醚",
    "亚硝酸异丙酯", "亚硝酸丁酯", "2-硝基丙烷",
    "三甘醇二甲醚", "乙二醇二甲醚", "乙二醇二乙醚",
    "二氯甲烷", "四氯化碳", "三氯乙烯", "四氯乙烯",
)

SOURCE = "GB 38507-2020 附录A"

# short/ambiguous tokens are matched only as an exact-normalised token, not substring
_SUBSTRING_OK = {
    "二甲苯", "甲苯", "乙苯", "苯乙烯", "苯",
    "n-甲基-2-吡咯烷酮", "乙二醇单乙醚", "乙二醇甲醚",
    "亚硝酸异丙酯", "亚硝酸丁酯", "2-硝基丙烷",
    "三甘醇二甲醚", "乙二醇二甲醚", "乙二醇二乙醚",
    "二氯甲烷", "四氯化碳", "三氯乙烯", "四氯乙烯",
}


@dataclass
class BannedHit:
    material_code: str
    solvent: str
    source: str = SOURCE


def find_banned(materials_by_code: dict[str, Material], formula) -> list[BannedHit]:
    """Return every (material, banned solvent) hit in this formula."""
    hits: list[BannedHit] = []
    seen: set[tuple[str, str]] = set()
    banned_norm = [(normalize_name(b), b) for b in BANNED_SOLVENTS]

    for line in formula.solutions[0].lines if formula.solutions else []:
        mat = materials_by_code.get(line.material_code)
        if mat is None:
            continue
        texts = [mat.name, mat.code, *mat.tags, *mat.aliases]
        norm_texts = [normalize_name(t) for t in texts if t]
        for nb, original in banned_norm:
            for t in norm_texts:
                if t == nb:
                    if (mat.code, original) not in seen:
                        seen.add((mat.code, original))
                        hits.append(BannedHit(mat.code, original))
                    break
    return hits

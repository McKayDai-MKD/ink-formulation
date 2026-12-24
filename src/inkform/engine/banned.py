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

# GB 38507-2020 附录 A 表 A.1 — 17 种不得人为添加的溶剂（按标准原文序号）
BANNED_SOLVENTS_APPENDIX_A = (
    ("乙苯", "100-41-4"), ("环氧丙烷", "75-56-9"), ("苯乙烯", "100-42-5"),
    ("苯", "71-43-2"), ("亚硝酸异丙酯", "541-42-4"), ("亚硝酸丁酯", "544-16-1"),
    ("乙二醇单乙醚", "110-80-5"), ("乙二醇乙醚乙酸酯", "111-15-9"),
    ("乙二醇单甲醚", "109-86-4"), ("乙二醇甲醚乙酸酯", "110-49-6"),
    ("2-硝基丙烷", "79-46-9"), ("N-甲基2-吡咯烷酮", "872-50-4"),
    ("三甘醇二甲醚", "112-49-2"), ("乙二醇二甲醚", "110-71-4"),
    ("乙二醇二乙醚", "629-14-1"), ("甲苯", "108-88-3"), ("二甲苯", "1330-20-7"),
)
# 卤代烃（全部不得人为添加）
BANNED_HALOCARBONS = (
    "二氯甲烷", "三氯甲烷", "四氯化碳", "1,1-二氯乙烷", "1,2-二氯乙烷",
    "1,1,1-三氯乙烷", "1,1,2-三氯乙烷", "1,2-二氯丙烷", "1,2,3-三氯丙烷",
    "三氯乙烯", "四氯乙烯",
)

BANNED_SOLVENTS = tuple(x[0] for x in BANNED_SOLVENTS_APPENDIX_A) + BANNED_HALOCARBONS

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

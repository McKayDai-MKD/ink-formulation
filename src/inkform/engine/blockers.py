"""Blocking-item checklist before publish (E-02 / D×G)."""

from __future__ import annotations

from dataclasses import dataclass, field

from inkform.model.rule import ValidationResult


@dataclass
class BlockingItem:
    code: str
    message: str
    fix: str = ""


def checklist(
    verdict: str,
    validation: ValidationResult | None,
    *,
    coverage_threshold: float = 60.0,
    has_bom: bool = True,
    bom_diff: list[str] | None = None,
    signatures: list[str] | None = None,
    require_signature: bool = False,
) -> list[BlockingItem]:
    """What still blocks a publish, with one line per item."""
    out: list[BlockingItem] = []

    if verdict == "advisory":
        out.append(BlockingItem("verdict_advisory",
                                "advisory: 数据不可信（D0 或覆盖率不足），不能发布",
                                "把 maturity 提到 D1 并确认料号"))
    elif verdict == "warn":
        out.append(BlockingItem("verdict_warn", "warn: 需要人工审批", "走 review 审批"))
    elif verdict == "reject":
        out.append(BlockingItem("verdict_reject", "reject: 被规则阻断", "修配方/改规则"))

    if validation is not None:
        if validation.coverage_pct < coverage_threshold:
            out.append(BlockingItem(
                "coverage_low",
                f"覆盖率 {validation.coverage_pct}% < {coverage_threshold}%",
                "补齐缺失料号或提高覆盖率",
            ))
        if validation.unverified:
            out.append(BlockingItem(
                "unverified",
                f"{len(validation.unverified)} 项未校验（算不了或没数据）",
                "补实测数据或接受人工复核",
            ))
        for f in validation.findings:
            if f.severity == "blocker":
                out.append(BlockingItem(f"finding:{f.rule_id}", f.message, "按规则修改配方"))

    if not has_bom:
        out.append(BlockingItem("bom_missing", "没有 BOM", "生成/同步 BOM"))
    for d in bom_diff or []:
        out.append(BlockingItem("bom_mismatch", d, "同步 BOM"))

    if require_signature and not signatures:
        out.append(BlockingItem("signature_missing", "缺签署人", "补签名"))
    return out

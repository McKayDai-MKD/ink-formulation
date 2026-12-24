"""Experiment record (ELN minimal, G-01) + spec verdict (G-02)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TestResult:
    metric: str          # "viscosity", "adhesion", ...
    value: float
    unit: str = ""


@dataclass
class Experiment:
    id: str
    formula_version: str = ""
    params: dict = field(default_factory=dict)      # process params: speed/time/temp
    results: list[TestResult] = field(default_factory=list)
    by: str = ""

    def add(self, metric: str, value: float, unit: str = "") -> None:
        self.results.append(TestResult(metric, value, unit))


def judge(results: list[TestResult], specs: list[dict]) -> list[dict]:
    """Compare test results against specs (C-01).

    Each spec: {"metric","min","max","unit"}. A result without a matching spec
    is 'unverified' — not passed.
    """
    out: list[dict] = []
    by_metric = {r.metric: r for r in results}
    for s in specs:
        r = by_metric.get(s["metric"])
        if r is None:
            out.append({"metric": s["metric"], "status": "unverified",
                        "reason": "no measured result"})
            continue
        lo, hi = s.get("min"), s.get("max")
        ok = (lo is None or r.value >= lo) and (hi is None or r.value <= hi)
        out.append({"metric": s["metric"], "status": "pass" if ok else "fail",
                    "value": r.value, "min": lo, "max": hi})
    return out

"""Sample / batch lineage (G-05): experiment -> batch -> material lot -> result.

Minimal two-level chain (the requirement says the minimal version is
experiment <-> formula version; a batch can hang under that).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class LotRecord:
    lot: str                    # supplier batch / lot id
    material_code: str
    supplier: str = ""


@dataclass
class BatchRecord:
    batch: str
    experiment_id: str
    formula_version: str = ""
    lots: list[LotRecord] = field(default_factory=list)
    results: list[dict] = field(default_factory=list)   # [{"metric","value","unit"}]


@dataclass
class Lineage:
    batches: dict[str, BatchRecord] = field(default_factory=dict)

    def add_batch(self, batch: BatchRecord) -> None:
        self.batches[batch.batch] = batch

    def trace_result(self, batch_id: str, metric: str) -> dict | None:
        """From one result, walk back to formula version and material lots."""
        b = self.batches.get(batch_id)
        if b is None:
            return None
        res = next((r for r in b.results if r.get("metric") == metric), None)
        if res is None:
            return None
        return {"batch": b.batch, "experiment": b.experiment_id,
                "formula_version": b.formula_version,
                "lots": [l.__dict__ for l in b.lots], "result": res}

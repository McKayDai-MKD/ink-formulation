"""Extract a factory datasheet into an ImportProposal — no model required.

A TDS is a PDF or a web page with a few tables. Before an LLM can be trusted
to read it, the *shape* has to be defined: which fields exist, which spellings
they come in, how numbers are normalised. This module is that shape.

It is deliberately model-free: it reads a cleaned text (or key-value lines) and
pulls out name / supplier / solids / density / VOC / price, each with a
source line. An LLM (or an OCR step) can produce the same shape and go through
the same staging flow; the point is the contract, not the extractor.

What it does NOT do: it never writes the catalogue. Its output is an
ImportProposal which then goes through `decide` -> `confirm(who=...)`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from inkform.model.importing import ImportProposal

# ---------------------------------------------------------------------------
# field synonyms (Chinese TDS spellings, plus English)
# ---------------------------------------------------------------------------
FIELD_SYNONYMS = {
    "solids": ("固含", "固体份", "固体含量", "不挥发物", "不挥发份", "NVM", "solids"),
    "density": ("密度", "比重", "specific gravity", "density"),
    "voc": ("VOC", "VOCs", "挥发性有机", "挥发份含量", "voc content"),
    "price": ("价格", "单价", "报价", "price"),
}
# unit patterns
_UNIT_PCT = ("%", "wt%", "质量%")
_UNIT_G_L = ("g/l", "g/L", "g·l-1")
_UNIT_G_CM3 = ("g/cm3", "g/cc", "g/cm³")


@dataclass
class ExtractedField:
    value: float
    raw: str            # the source text this came from
    unit: str = ""


@dataclass
class Extraction:
    name: str = ""
    supplier: str = ""
    fields: dict = field(default_factory=dict)     # k -> ExtractedField
    warnings: list = field(default_factory=list)

    def to_proposal(self, *, source_doc: str = "", source_page: str = "",
                    evidence: str = "", evidence_hash: str = "") -> ImportProposal:
        return ImportProposal(
            name=self.name,
            fields={k: v.value for k, v in self.fields.items()},
            supplier=self.supplier,
            source_doc=source_doc,
            source_page=source_page,
            evidence=evidence,
            evidence_hash=evidence_hash,
        )


def _number(text: str) -> float | None:
    m = re.search(r"[-+]?\d+(?:[.,]\d+)?", text or "")
    if not m:
        return None
    return float(m.group(0).replace(",", "."))


def extract_fields(text: str) -> Extraction:
    """Pull name / supplier / numeric fields out of a datasheet text.

    Accepts lines like `固含：60%` or `密度 1.02 g/cm3` or a table row.
    Numbers are normalised: a percentage stays a 0..1 fraction (60% -> 0.60),
    so it matches the catalogue's `solids` convention.
    """
    ex = Extraction()
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]

    for line in lines:
        low = line.lower()
        # name / supplier, if declared
        if not ex.name and (low.startswith("名称") or low.startswith("产品名称") or low.startswith("name")):
            ex.name = re.split(r"[:：]", line, maxsplit=1)[-1].strip()
        if not ex.supplier and (low.startswith("供应商") or low.startswith("厂家") or low.startswith("supplier")):
            ex.supplier = re.split(r"[:：]", line, maxsplit=1)[-1].strip()

        # a numeric field: find the synonym first, then the number after it
        for key, synonyms in FIELD_SYNONYMS.items():
            if key in ex.fields:
                continue
            for syn in synonyms:
                pos = low.find(syn.lower())
                if pos < 0:
                    continue
                rest = line[pos + len(syn):]
                n = _number(rest)
                if n is None:
                    continue
                unit = ""
                rl = rest.lower()
                if any(u in rl for u in _UNIT_G_L):
                    unit = "g/L"
                elif any(u in rl for u in _UNIT_G_CM3):
                    unit = "g/cm3"
                elif "%" in rest or any(u in rl for u in _UNIT_PCT):
                    unit = "%"

                # normalise: percent -> 0..1 fraction (solids density voc price all
                # use the catalogue's units; price is 元/kg)
                val = n
                if unit == "%" or (key in ("solids", "voc") and n > 1 and unit == ""):
                    # a bare "VOC 40" / "固含 60" means percent; 密度/价格 stay as-is
                    val = round(n / 100.0, 4)
                ex.fields[key] = ExtractedField(value=val, raw=line, unit=unit or ("%" if key == "solids" else ""))
                break

    for k in ("solids", "density", "voc", "price"):
        if k not in ex.fields:
            ex.warnings.append(f"field not found: {k}")
    return ex


def extract_file(path: str) -> Extraction:
    """Read a .txt/.md datasheet and extract. (A PDF/OCR step is out of scope here.)"""
    from pathlib import Path

    return extract_fields(Path(path).read_text(encoding="utf-8", errors="replace"))


# ---------------------------------------------------------------------------
# OCR entry point (L-03: whatever an OCR step returns, normalise it here)
# ---------------------------------------------------------------------------


def extract_ocr(text: str) -> Extraction:
    """Take whatever text an OCR/PDF step produced and extract fields.

    This is the seam: an OCR worker (PDF -> text) or an LLM is an *external*
    component; when one exists it feeds its text here and everything after
    (staging -> confirm -> catalogue) is unchanged. Until then `extract_ocr`
    only accepts text that is already readable — the caller is responsible
    for having OCR'd the PDF.
    """
    return extract_fields(text)


def ocr_available() -> bool:
    """Whether an OCR backend is configured (env `INKFORM_OCR_ENDPOINT`).

    No endpoint -> False: callers must not pretend they can read a scanned PDF.
    """
    import os

    return bool((os.environ.get("INKFORM_OCR_ENDPOINT") or "").strip())


def extract_with_ocr(path: str) -> Extraction:
    """Extract a datasheet; if OCR is configured, use it for non-text files."""
    import os
    from pathlib import Path

    p = Path(path)
    if p.suffix.lower() in (".txt", ".md", ".csv"):
        return extract_file(path)
    if not ocr_available():
        raise RuntimeError(
            "no OCR backend: set INKFORM_OCR_ENDPOINT, or feed extract_ocr() the text yourself"
        )
    endpoint = os.environ["INKFORM_OCR_ENDPOINT"]
    # a real OCR call would post the file; here we keep the contract explicit
    raise NotImplementedError(
        f"OCR endpoint configured ({endpoint}) but wiring it is a deploy step; "
        "call extract_ocr(text) with the OCR output"
    )


def ocr_pdf_bytes(data: bytes, *, filename: str = "datasheet.pdf") -> str:
    """Best-effort text from PDF bytes using nothing but the stdlib.

    A scanned PDF has no text layer -> returns "" (and says so via the caller).
    A text PDF exposes its strings in `(...)` operators; we pull the readable
    runs out. That is enough for "厂家发的 PDF 不用手抄" for text PDFs, and it
    never pretends to OCR a scan.
    """
    if not data:
        return ""
    if b"%PDF" not in data[:1024]:
        return ""
    out: list[str] = []
    # text strings in PDF content streams: (...) Tj / [...] TJ
    for m in re.finditer(rb"\((?:\\.|[^\\()])*\)", data):
        raw = m.group(0)[1:-1]
        s = raw.replace(rb"\(", b"(").replace(rb"\)", b")").replace(rb"\\", b"\\")
        try:
            out.append(s.decode("utf-8", "ignore"))
        except Exception:
            pass
    text = "\n".join(x for x in out if x.strip())
    return text if len(text.strip()) > 20 else ""


def extract_pdf_text(path: str) -> Extraction:
    """Read a text-layer PDF and extract; raises if it has no text layer."""
    from pathlib import Path

    raw = Path(path).read_bytes()
    text = ocr_pdf_bytes(raw, filename=Path(path).name)
    if not text:
        raise RuntimeError(
            "PDF has no text layer (probably a scan): set INKFORM_OCR_ENDPOINT or "
            "call extract_ocr(ocr_text) with the OCR output"
        )
    return extract_fields(text)


def extract_any(path: str) -> Extraction:
    """Dispatch by suffix: .txt/.md -> text, .pdf -> text-layer (no OCR)."""
    from pathlib import Path

    p = Path(path)
    if p.suffix.lower() == ".pdf":
        return extract_pdf_text(path)
    return extract_file(path)

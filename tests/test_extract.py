"""Text datasheet extraction -> ImportProposal (no model, no PDF/OCR)."""

from pathlib import Path

from inkform.modules.extract import extract_fields, extract_file

ROOT = Path(__file__).resolve().parent.parent
TXT = ROOT / "fixtures" / "imports" / "tds-sample.txt"


def test_extract_from_txt_fixture():
    ex = extract_file(str(TXT))
    assert ex.name.startswith("热塑性丙烯酸树脂")
    assert ex.supplier == "某树脂厂"
    vals = {k: v.value for k, v in ex.fields.items()}
    assert vals["solids"] == 0.60
    assert vals["density"] == 1.02
    assert vals["voc"] == 0.40
    assert vals["price"] == 25.0
    assert ex.warnings == []


def test_bare_numbers_normalise_by_field():
    ex = extract_fields("名称：树脂A\n固含 60\n密度 1.02\nVOC 40\n价格 25")
    v = {k: x.value for k, x in ex.fields.items()}
    assert v["solids"] == 0.6 and v["voc"] == 0.4      # bare percent -> fraction
    assert v["density"] == 1.02 and v["price"] == 25.0  # not a percent


def test_missing_fields_are_warned_not_invented():
    ex = extract_fields("名称：X\n不挥发份 45 wt%")
    assert ex.name == "X"
    assert ex.fields["solids"].value == 0.45
    assert "density" in " ".join(ex.warnings)
    assert "voc" in " ".join(ex.warnings)


def test_proposal_shape_matches_import_contract():
    ex = extract_fields("名称：树脂A\n固含 60%\n密度 1.02\nVOC 40%\n价格 25")
    p = ex.to_proposal(source_doc="TDS-1.pdf", source_page="p2")
    assert p.name == "树脂A"
    assert p.source_doc == "TDS-1.pdf" and p.source_page == "p2"
    assert set(p.fields) == {"solids", "density", "voc", "price"}

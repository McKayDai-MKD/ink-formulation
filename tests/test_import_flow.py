"""Import flow: CSV template loads, staging classifies, a human confirm writes."""

from pathlib import Path

from inkform.model.importing import confirm, decide
from inkform.model.material import Material, TdsValue
from inkform.modules import load_material_imports
from inkform.modules.import_flow import confirm_decision, stage_all

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "fixtures" / "imports" / "datasheets.csv"


def test_csv_template_loads_into_proposals():
    ds = load_material_imports(CSV)
    assert len(ds) == 2
    assert ds[0].fields["solids"] == 0.60
    assert ds[0].source_doc == "CSV-TDS-2026.pdf"


def test_staging_classifies_new_and_conflict():
    cat = [Material(code="M1", name="水性丙烯酸乳液（固含 45%）", tds={"solids": TdsValue(0.45)})]
    report = stage_all(load_material_imports(CSV), cat)
    assert len(report.by_decision("new")) == 1          # the 60% butyl-acetate resin is new
    assert len(report.by_decision("conflict")) == 0     # same values -> revision/no change


def test_conflict_is_flagged_and_only_a_named_human_writes():
    cat = [Material(code="M1", name="水性丙烯酸乳液（固含 45%）", tds={"solids": TdsValue(0.45)})]
    ds = load_material_imports(CSV)
    st = decide(ds[1], cat)          # same name, same solids -> revision (no change)
    assert st.decision == "revision"

    # a conflicting proposal needs a confirm with a name
    st2 = decide(type(ds[1])(name="水性丙烯酸乳液（固含 45%）", fields={"solids": 0.50}), cat)
    assert st2.decision == "conflict"
    try:
        confirm(st2, who="", catalog=cat)
        raise AssertionError("should have refused")
    except ValueError:
        pass

    report = stage_all(load_material_imports(CSV), cat)
    out = confirm_decision(report, "new", who="alice", catalogue=cat)
    assert out and out[0].code == "ACR60BAC"       # the factory's own code from the template


def test_cli_import_confirm_creates_catalogue_then_marks_revision(tmp_path):
    import json
    import subprocess
    import sys

    cat = tmp_path / "cat.json"
    root = ROOT
    p = subprocess.run(
        [sys.executable, "-m", "inkform.cli", "import", str(CSV),
         "--catalogue", str(cat), "--confirm", "alice"],
        capture_output=True, text=True, cwd=str(root),
        env={**__import__("os").environ, "PYTHONPATH": str(root / "src")},
    )
    assert p.returncode == 0, p.stderr
    out = json.loads(p.stdout)
    assert out["count"] == 2 and len(out["confirmed"]) == 2
    assert cat.exists()
    saved = json.loads(cat.read_text(encoding="utf-8"))
    assert len(saved["materials"]) == 2

    # a second import of the same datasheets is a revision, not new
    p2 = subprocess.run(
        [sys.executable, "-m", "inkform.cli", "import", str(CSV), "--catalogue", str(cat)],
        capture_output=True, text=True, cwd=str(root),
        env={**__import__("os").environ, "PYTHONPATH": str(root / "src")},
    )
    assert p2.returncode == 0, p2.stderr
    out2 = json.loads(p2.stdout)
    assert all(s["decision"] == "revision" for s in out2["staged"])

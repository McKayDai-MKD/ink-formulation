"""Persistence (step 5): the store survives a restart; a failed save is loud."""

from inkform.api import persist
from inkform.api.dispatcher import State
from inkform.api.formulas import create_formula, publish_formula
from inkform.model.material import Material, TdsValue as Tds


def _state():
    return State(
        materials=[Material(code="M1", name="M1",
                            tds={"solids": Tds(1.0), "voc": Tds(0.5)})],
        maturity="D1",
    )


def _body():
    return {"formula": {"name": "persist-me", "solutions": [{"title": "s", "lines": [
        {"material_code": "M1", "parts": 100}]}]}}


def test_save_then_load_roundtrip_keeps_records_versions_and_audit(tmp_path):
    st = _state()
    rec = create_formula(st, st.formulas, _body(), who="alice")
    code, pub = publish_formula(st, st.formulas, rec.id, who="alice")
    assert code == 200 and pub["state"] == "published"
    before = [(r.id, r.state, r.verdict, len(r.versions), list(r.signatures))
              for r in st.formulas.list()]
    audit_before = [(e.action, e.who) for e in st.audit.events()]

    path = tmp_path / "store.json"
    info = persist.save(st, path)
    assert info["formulas"] == 1 and info["audit"] == len(audit_before)

    st2 = _state()
    n = persist.load(st2, path)
    assert n == 1
    after = [(r.id, r.state, r.verdict, len(r.versions), list(r.signatures))
             for r in st2.formulas.list()]
    assert after == before
    assert [(e.action, e.who) for e in st2.audit.events()] == audit_before


def test_history_survives_so_version_diff_still_works(tmp_path):
    from inkform.api.formulas import compare_versions

    st = _state()
    rec = create_formula(st, st.formulas, _body(), who="alice")
    # second version with a different line
    st.formulas.records[rec.id].history.append(
        (2, {"formula": {"name": "v2", "solutions": [{"title": "s", "lines": [
            {"material_code": "M1", "parts": 60}, {"material_code": "M2", "parts": 40}]}]}}, "warn"))
    st.formulas.records[rec.id].versions.append({"n": 2, "verdict": "warn"})

    path = tmp_path / "store.json"
    persist.save(st, path)
    st2 = _state()
    persist.load(st2, path)
    code, diff = compare_versions(st2.formulas, rec.id)
    assert code == 200 and diff["diff"], diff
    changed = {d["code"]: d["change"] for d in diff["diff"]}
    assert changed.get("M1") == "changed" and changed.get("M2") == "added"


def test_seq_does_not_reuse_ids_after_restore(tmp_path):
    st = _state()
    a = create_formula(st, st.formulas, _body(), who="alice")
    b = create_formula(st, st.formulas, _body(), who="alice")
    path = tmp_path / "store.json"
    persist.save(st, path)

    st2 = _state()
    persist.load(st2, path)
    c = create_formula(st2, st2.formulas, _body(), who="bob")
    assert c.id not in (a.id, b.id)


def test_missing_file_is_a_fresh_start(tmp_path):
    st = _state()
    assert persist.load(st, tmp_path / "nope.json") == 0
    assert st.formulas.list() == []


def test_save_is_atomic_no_tmp_left_behind(tmp_path):
    st = _state()
    create_formula(st, st.formulas, _body(), who="alice")
    path = tmp_path / "store.json"
    persist.save(st, path)
    assert path.exists() and not (tmp_path / "store.json.tmp").exists()
    # and the file is valid JSON
    import json
    json.loads(path.read_text(encoding="utf-8"))


def test_failed_write_raises_not_swallowed(tmp_path):
    st = _state()
    create_formula(st, st.formulas, _body(), who="alice")
    bad = tmp_path / "no-such-dir" / "store.json"
    bad.parent.mkdir(parents=True)
    # make the target a directory so the rename fails
    bad.mkdir()
    try:
        persist.save(st, bad)
    except (IsADirectoryError, OSError):
        pass
    else:
        raise AssertionError("a failed save must raise, not be swallowed")


def test_imports_staging_survives_restart(tmp_path):
    from inkform.model.importing import ImportProposal, decide

    st = _state()
    st.imports = []
    prop = ImportProposal(name="新料X", code="NX", fields={"solids": 0.4})
    s = decide(prop, st.materials)
    st.imports.append({"proposal": prop, "decision": s.decision, "reason": s.reason, "confirmed_by": ""})
    path = tmp_path / "store.json"
    persist.save(st, path)

    st2 = _state()
    n = persist.load(st2, path)
    assert n == 0  # no formulas, but imports restored
    rows = getattr(st2, "imports", None) or []
    assert len(rows) == 1 and rows[0]["proposal"].name == "新料X"
    assert rows[0]["proposal"].fields == {"solids": 0.4}


def test_materials_survive_restart_with_imported_ones(tmp_path):
    """A confirmed import must not vanish when the kernel restarts."""
    from inkform.model.material import Material, TdsValue as Tds
    from inkform.model.importing import ImportProposal, decide, confirm

    st = _state()
    # a new material imported + confirmed into the live catalogue
    prop = ImportProposal(name="新料Y", code="NY", fields={"solids": 0.55})
    s = decide(prop, st.materials)
    mat = confirm(s, who="admin:admin@ink.local", catalog=st.materials)
    assert mat.code == "NY" and len(st.materials) == 2
    assert mat.tds["solids"].value == 0.55 and mat.tds["solids"].audited_by == "admin:admin@ink.local"

    path = tmp_path / "store.json"
    persist.save(st, path)

    # start "fresh" from the file-loaded catalogue (1 material), then load
    st2 = _state()
    assert len(st2.materials) == 1
    persist.load(st2, path)
    codes = {m.code for m in st2.materials}
    assert "NY" in codes and "M1" in codes
    ny = next(m for m in st2.materials if m.code == "NY")
    assert ny.tds["solids"].value == 0.55
    assert ny.tds["solids"].audited_by == "admin:admin@ink.local"


def test_old_snapshot_without_materials_leaves_the_file_loaded_ones(tmp_path):
    """Snapshots written before materials existed must not wipe the catalogue."""
    import json
    path = tmp_path / "old.json"
    path.write_text(json.dumps({"seq": 0, "formulas": [], "audit": []}), encoding="utf-8")
    st = _state()
    persist.load(st, path)
    assert len(st.materials) == 1 and st.materials[0].code == "M1"

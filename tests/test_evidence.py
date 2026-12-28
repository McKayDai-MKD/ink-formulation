"""L-06: original datasheets are archived (content-addressed) and verifiable."""

import hashlib

import pytest

from inkform.modules.evidence import EvidenceArchive, evidence_hash, sha256_bytes


def test_put_then_get_returns_original_and_hash(tmp_path):
    arch = EvidenceArchive(tmp_path / "ev")
    data = b"TDS solids 45% VOC 30%"
    digest = hashlib.sha256(data).hexdigest()
    info = arch.put(data, file_name="acme-tds.pdf")
    assert info["sha256"] == digest and info["size"] == len(data)
    got = arch.get(digest)
    assert got and got["file_name"] == "acme-tds.pdf" and got["tampered"] is False
    # bytes are really on disk under the hash
    from pathlib import Path
    assert Path(got["path"]).read_bytes() == data


def test_same_bytes_dedupe(tmp_path):
    arch = EvidenceArchive(tmp_path / "ev")
    a = arch.put(b"same bytes", file_name="a.txt")
    b = arch.put(b"same bytes", file_name="b.txt")
    assert a["sha256"] == b["sha256"]
    assert arch.size() == 1


def test_missing_is_none_not_error(tmp_path):
    arch = EvidenceArchive(tmp_path / "nothing")
    assert arch.get("0" * 64) is None
    assert arch.size() == 0


def test_tampered_original_is_reported(tmp_path):
    arch = EvidenceArchive(tmp_path / "ev")
    info = arch.put(b"original", file_name="x.txt")
    from pathlib import Path
    Path(info["path"]).write_bytes(b"changed")
    got = arch.get(info["sha256"])
    assert got and got["tampered"] is True


def test_empty_content_is_refused(tmp_path):
    arch = EvidenceArchive(tmp_path / "ev")
    with pytest.raises(ValueError):
        arch.put(b"")


def test_import_with_evidence_path_archives_it(tmp_path):
    from inkform.api.dispatcher import State, dispatch

    arch_dir = tmp_path / "ev"
    st = State(evidence_dir=str(arch_dir))
    src = tmp_path / "acme.txt"
    src.write_text("固含 45%\nVOC 30%", encoding="utf-8")
    code, out = dispatch(st, "POST", "/api/imports", {"datasheet": {
        "name": "新料E", "code": "NE", "fields": {"solids": 0.45},
        "evidence_path": str(src),
    }})
    assert code == 200 and out["staged"] is True
    digest = evidence_hash(src)
    # archived + retrievable through the API
    code, info = dispatch(st, "GET", f"/api/evidence/{digest}")
    assert code == 200 and info["tampered"] is False and info["file_name"] == "acme.txt"
    # unknown hash -> 404 (原件未留档), not a crash
    code, miss = dispatch(st, "GET", "/api/evidence/" + "f" * 64)
    assert code == 404


def test_import_directory_archives_every_source_file(tmp_path):
    """L-06: a folder batch also keeps its originals (txt + csv)."""
    from inkform.modules.evidence import EvidenceArchive
    from inkform.modules.import_flow import import_directory

    src = tmp_path / "datasheets"
    src.mkdir()
    (src / "a.txt").write_text("产品名称：树脂A\n固含：60%\nVOC：40%\n密度：1.02\n", encoding="utf-8")
    (src / "b.csv").write_text(
        "code,name,supplier,solids,density,voc,price,source_doc,source_page\n"
        "B1,树脂B,厂,0.5,1.1,0.5,20,x.pdf,p1\n", encoding="utf-8")
    ev = tmp_path / "ev"
    out = import_directory(str(src), evidence_dir=str(ev))
    assert len(out["staged"]) == 2
    arch = EvidenceArchive(ev)
    assert arch.size() == 2  # both source files archived, content-addressed
    for name in ("a.txt", "b.csv"):
        data = (src / name).read_bytes()
        got = arch.get(sha256_bytes(data))
        assert got is not None and got["tampered"] is False and got["file_name"] == name

"""L-06 原件留档：imported datasheets keep their ORIGINAL file, not just its name.

Before this module, `ImportProposal.evidence` was only the file *name* and
`evidence_hash` its sha256 — the bytes were gone after extraction. "数值从哪来"
could not be answered from the archive alone.

This module adds one tiny archive:

    <archive_dir>/<sha256>.<ext>     the original bytes (content addressed)
    <archive_dir>/index.json         {sha256: {file_name, size, ext, at}}

Rules
  * content-addressed: same bytes -> same file (dedupe, tamper-evident)
  * hash is computed on write, and verified on lookup — a changed file is
    reported, never silently trusted
  * a missing archive is not a crash: `get()` says "原件未留档"
  * stdlib only, no database (the archive is a directory)
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class EvidenceArchive:
    """A directory of original datasheets keyed by sha256."""

    def __init__(self, directory: str | Path) -> None:
        self.dir = Path(directory)

    # -- paths -------------------------------------------------------------
    def _path(self, digest: str, ext: str = ".bin") -> Path:
        return self.dir / f"{digest}{ext}"

    def _index_path(self) -> Path:
        return self.dir / "index.json"

    def _read_index(self) -> dict:
        p = self._index_path()
        if not p.exists():
            return {}
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 - a damaged index must not hide files
            return {}

    def _write_index(self, idx: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self._index_path().with_suffix(".json.tmp")
        tmp.write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self._index_path())

    # -- write -------------------------------------------------------------
    def put(self, data: bytes, *, file_name: str = "", ext: str | None = None) -> dict:
        """Store original bytes; returns {sha256, path, file_name, size}."""
        if not data:
            raise ValueError("evidence archive refuses empty content")
        digest = sha256_bytes(data)
        if ext is None:
            ext = Path(file_name).suffix.lower() if file_name else ".bin"
        if not ext:
            ext = ".bin"
        self.dir.mkdir(parents=True, exist_ok=True)
        dst = self._path(digest, ext)
        if not dst.exists():
            tmp = dst.with_suffix(dst.suffix + ".tmp")
            with open(tmp, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, dst)
        idx = self._read_index()
        if digest not in idx:
            idx[digest] = {"file_name": file_name or dst.name, "size": len(data),
                           "ext": ext, "at": _now()}
            self._write_index(idx)
        return {"sha256": digest, "path": str(dst), "file_name": idx[digest]["file_name"],
                "size": len(data)}

    def put_file(self, file_path: str | Path) -> dict:
        p = Path(file_path)
        return self.put(p.read_bytes(), file_name=p.name)

    # -- read --------------------------------------------------------------
    def get(self, digest: str) -> dict | None:
        """Look a document up by sha256. None = not archived.

        The hash is re-computed: a file whose bytes no longer match its name
        is reported as `tampered` — callers must not treat it as evidence.
        """
        idx = self._read_index()
        meta = idx.get(digest)
        if meta is None:
            # index may be missing; scan for the file by name
            for cand in self.dir.glob(f"{digest}.*") if self.dir.exists() else []:
                meta = {"file_name": cand.name, "size": cand.stat().st_size,
                        "ext": cand.suffix, "at": ""}
                break
        if meta is None:
            return None
        candidates = list(self.dir.glob(f"{digest}.*")) if self.dir.exists() else []
        candidates = [c for c in candidates if c.suffix != ".tmp"]
        if not candidates:
            return None
        path = candidates[0]
        actual = sha256_bytes(path.read_bytes())
        return {**meta, "sha256": digest, "path": str(path),
                "tampered": actual != digest}

    def size(self) -> int:
        if not self.dir.exists():
            return 0
        return sum(1 for p in self.dir.iterdir()
                   if p.is_file() and p.name != "index.json" and not p.name.endswith(".tmp"))


def evidence_hash(path: str | Path) -> str:
    """SHA-256 of a file (helper for callers that only need the hash)."""
    return sha256_bytes(Path(path).read_bytes())

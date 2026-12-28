"""L-08 定时拉取: watch a folder of datasheets and run import_directory on a timer.

A folder is the simplest possible "supplier data source" (a shared drive /
a sync client / an export job writes it). The poller records what it has
already seen (by content sha256, not by mtime) so a new or changed file is
staged exactly once, and an unchanged file is never re-imported.

    python -m inkform.modules.poller --dir /data/incoming --evidence-dir data/evidence

Thread-safe by construction: `scan()` is a pure function over the state dict
(seen hashes), and the HTTP layer / CLI drives it from one thread.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def scan(directory: str | Path, seen: dict | None = None, *, max_files: int = 200) -> dict:
    """Look at a directory; return the files not yet seen (new/modified).

    `seen` maps sha256 -> True for files already imported. mtime is only a
    cheap pre-check; the sha256 is what decides (a file rewritten with the
    same bytes is NOT a change).
    """
    d = Path(directory)
    seen = seen or {}
    if not d.is_dir():
        return {"error": f"not a directory: {directory}", "new": [], "seen": 0}
    new: list[Path] = []
    skipped = 0
    for p in sorted(d.iterdir()):
        if p.is_dir() or p.name.startswith("."):
            continue
        if p.suffix.lower() not in (".txt", ".md", ".csv", ".json", ".pdf"):
            continue
        try:
            digest = _sha(p)
        except OSError:
            continue
        if digest in seen:
            skipped += 1
            continue
        new.append(p)
        if len(new) >= max_files:
            break
    return {"new": new, "skipped": skipped, "total": len(new) + skipped}


def stage_file(path: Path, state) -> dict:
    """Import one file into the LIVE state (same path as POST /api/imports).

    `import_directory()` walks a folder and returns a report — it does NOT
    touch the HTTP state's staging list. The poller must write into the same
    `state.imports` the admin UI reads, so it does what the dispatcher does:
    extract -> ImportProposal -> decide -> state.imports.append + evidence.
    """
    from inkform.modules.evidence import EvidenceArchive, sha256_bytes
    from inkform.modules.extract import extract_any, extract_pdf_text
    from inkform.modules.import_loader import load_material_imports
    from inkform.model.importing import decide, whitelist

    out = {"staged": [], "errors": []}
    if not hasattr(state, "imports") or state.imports is None:
        state.imports = []
    raw = path.read_bytes()
    digest = sha256_bytes(raw)
    if getattr(state, "evidence_dir", ""):
        try:
            EvidenceArchive(state.evidence_dir).put(raw, file_name=path.name)
        except Exception as e:  # noqa: BLE001 - archive must not block staging
            out["errors"].append(f"{path.name}: evidence {type(e).__name__}: {e}")
    try:
        if path.suffix.lower() in (".txt", ".md", ".pdf"):
            ex = extract_any(str(path))
            proposals = [ex.to_proposal(source_doc=path.name, evidence=path.name,
                                        evidence_hash=digest)]
        else:
            proposals = load_material_imports(str(path))
            for pr in proposals:
                pr.source_doc = pr.source_doc or path.name
                pr.evidence = pr.evidence or path.name
                pr.evidence_hash = pr.evidence_hash or digest
    except Exception as e:  # noqa: BLE001 - a bad file must not kill the poll cycle
        out["errors"].append(f"{path.name}: {type(e).__name__}: {e}")
        return out
    for prop in proposals:
        st = decide(prop, state.materials)
        whitelist(getattr(state, "whitelist", None) or [], [st])
        state.imports.append({"proposal": prop, "decision": st.decision,
                              "reason": st.reason, "confirmed_by": "",
                              "whitelisted": st.status == "whitelisted"})
        out["staged"].append({"name": prop.name, "decision": st.decision})
    return out


def run_once(directory: str | Path, seen: dict | None, *, who: str = "",
             catalogue_path: str = "", evidence_dir: str = "",
             mutate: bool = False, state=None) -> dict:
    """One poll cycle: import_directory() the unseen files, then mark them seen.

    `mutate=True` updates the caller's `seen` dict in place (the Poller loop
    relies on this); the default copies it and returns a fresh map.
    """
    from inkform.modules.import_flow import import_directory

    if not mutate:
        seen = dict(seen or {})
    elif seen is None:
        seen = {}
    sc = scan(directory, seen)
    if "error" in sc:
        return {"error": sc["error"], "imported": 0, "seen": len(seen)}
    new = sc["new"]
    if not new:
        return {"imported": 0, "seen": len(seen), "files": []}
    staged: list = []
    errors: list = []
    for p in new:
        if state is not None:
            out = stage_file(p, state)
            staged.extend(out.get("staged", []))
            errors.extend(out.get("errors", []))
        else:
            # fallback (no live state): old directory-style report only
            from inkform.modules.import_flow import import_directory
            import tempfile
            with tempfile.TemporaryDirectory(prefix="ink-poll-") as tmp:
                for q in new:
                    try:
                        os.link(q, Path(tmp) / q.name)
                    except OSError:
                        Path(tmp, q.name).write_bytes(q.read_bytes())
                r = import_directory(tmp, who=who, catalogue_path=catalogue_path,
                                     evidence_dir=evidence_dir)
            staged.extend(r.get("staged", []))
    for p in new:
        seen[_sha(p)] = True
    return {"imported": len(new), "seen": len(seen),
            "files": [p.name for p in new], "staged": staged, "errors": errors}


def load_seen(path: str | Path) -> dict:
    p = Path(path)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def save_seen(path: str | Path, seen: dict) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(seen, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


# ---------------------------------------------------------------------------
# The timer itself. No external scheduler: one daemon thread per inbox.
# ---------------------------------------------------------------------------

class Poller:
    """Runs `run_once` every `interval` seconds on a background thread.

    The seen-hash map is persisted next to the inbox (or a given state file),
    so a restart does not re-import everything.
    """

    def __init__(self, inbox: str | Path, *, interval: float = 60.0,
                 state_file: str | Path | None = None, who: str = "",
                 catalogue_path: str = "", evidence_dir: str = "",
                 state=None) -> None:
        self.inbox = Path(inbox)
        self.interval = float(interval)
        self.state_file = Path(state_file) if state_file else self.inbox / ".inkform-seen.json"
        self.who = who
        self.catalogue_path = catalogue_path
        self.evidence_dir = evidence_dir
        self.state = state          # the LIVE dispatcher State (staging goes here)
        self.seen: dict = load_seen(self.state_file)
        self.cycles = 0
        self.last: dict | None = None
        self._stop = None
        self._thread = None

    def once(self) -> dict:
        out = run_once(self.inbox, self.seen, who=self.who,
                       catalogue_path=self.catalogue_path, evidence_dir=self.evidence_dir,
                       mutate=True, state=self.state)
        self.cycles += 1
        self.last = out
        save_seen(self.state_file, self.seen)
        return out

    def start(self) -> "Poller":
        import threading

        self._stop = threading.Event()
        # once() mutates self.seen, so run_once must get the same dict
        def loop():
            print(f"[poller] thread started: inbox={self.inbox} interval={self.interval}", flush=True)
            while not self._stop.is_set():
                try:
                    out = run_once(self.inbox, self.seen, who=self.who,
                                   catalogue_path=self.catalogue_path,
                                   evidence_dir=self.evidence_dir, mutate=True,
                                   state=self.state)
                    self.cycles += 1
                    self.last = out
                    save_seen(self.state_file, self.seen)
                    if out.get("imported"):
                        print(f"[poller] imported {out['imported']}: {out.get('files')}", flush=True)
                except Exception as e:  # noqa: BLE001 - a poll failure must not kill the loop
                    self.last = {"error": f"{type(e).__name__}: {e}"}
                    print(f"[poller] cycle error: {type(e).__name__}: {e}", flush=True)
                self._stop.wait(self.interval)

        self._thread = threading.Thread(target=loop, daemon=True, name="inkform-poller")
        self._thread.start()
        return self

    def stop(self) -> None:
        if self._stop is not None:
            self._stop.set()

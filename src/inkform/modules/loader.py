"""Module loader: read a profile yaml/json and assemble what is enabled (MODULES.md §6).

The profile decides:
  * D (data maturity) -> whether verdicts are watermarked (D0 -> advisory)
  * G (governance)    -> whether a pass can be published (G1+)
  * modules           -> which optional modules are loaded
"""

from __future__ import annotations

import json
from pathlib import Path

from inkform.profiles.profile import Profile


def load_profile(path: str | Path) -> Profile:
    """Load a profile from a .json (or a minimal .yaml, 'key: value' lines)."""
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    if p.suffix.lower() == ".json":
        raw = json.loads(text)
    else:
        raw = _mini_yaml(text)
    return Profile.from_dict(raw)


def _mini_yaml(text: str) -> dict:
    """A very small yaml reader: top-level scalars + a modules: block of booleans."""
    out: dict = {}
    modules: dict = {}
    in_modules = False
    for line in text.splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        if not line.startswith(" "):
            key, _, val = line.partition(":")
            key, val = key.strip(), val.strip().strip('"').strip("'")
            if key == "modules":
                in_modules = True
                continue
            in_modules = False
            out[key] = val
        elif in_modules:
            k, _, v = line.strip().partition(":")
            modules[k.strip()] = v.strip().lower() in ("true", "yes", "1")
    if modules:
        out["modules"] = modules
    return out


def apply_profile(profile: Profile, state) -> str:
    """Set the state's maturity from the profile. Returns a one-line summary."""
    state.maturity = profile.data_maturity
    return f"{profile.data_maturity}/{profile.governance}"

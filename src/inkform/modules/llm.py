"""LLM adapter — the external-worker seam (F-01..F-09), zero dependencies.

This module never *decides* anything. It turns a requirement or a set of
materials into a prompt, posts it to an OpenAI-compatible endpoint (optional),
and parses the reply back into the shapes the contract layer expects
(`modules/ai.py`). Everything the model says is re-checked by `generate_candidates`.

Configured by env:

    INKFORM_LLM_ENDPOINT   e.g. https://api.deepseek.com/v1/chat/completions
    INKFORM_LLM_KEY        bearer token
    INKFORM_LLM_MODEL      default "deepseek-chat"

No endpoint -> `available()` is False and callers fall back to the contract
side (proposals supplied by a human / test) — nothing breaks.
"""

from __future__ import annotations

import json
import os


def available() -> bool:
    return bool((os.environ.get("INKFORM_LLM_ENDPOINT") or "").strip())


def config() -> dict:
    return {
        "endpoint": os.environ.get("INKFORM_LLM_ENDPOINT", ""),
        "key": os.environ.get("INKFORM_LLM_KEY", ""),
        "model": os.environ.get("INKFORM_LLM_MODEL", "deepseek-chat"),
    }


def build_candidates_prompt(requirement: dict, materials: list) -> str:
    """A prompt that asks for the contract shape and nothing else."""
    names = ", ".join(f"{m.code}={m.name}" for m in materials[:80])
    return (
        "You are proposing ink formula candidates. Answer ONLY with JSON:"
        "\n"
        '{"candidates":[{"title":"...","lines":[{"name":"<one of the catalogue names>","parts":<number>}],'
        '"rationale":"..."}]}\n'
        "Never invent a material name. Use only the catalogue below.\n"
        f"Requirement: {json.dumps(requirement, ensure_ascii=False)}\n"
        f"Catalogue: {names}"
    )


def parse_candidates(text: str) -> list[dict]:
    """Extract the candidates list from a model reply (tolerant of fences)."""
    s = (text or "").strip()
    if s.startswith("```"):
        s = s.strip("`")
        if s.startswith("json"):
            s = s[4:]
    try:
        data = json.loads(s)
    except Exception:
        i, j = s.find("{"), s.rfind("}")
        if i < 0 or j < 0:
            return []
        try:
            data = json.loads(s[i:j + 1])
        except Exception:
            return []
    return list(data.get("candidates") or [])


def chat(messages: list[dict], *, timeout: int = 60) -> str:
    """POST a chat completion; raises RuntimeError when not configured."""
    if not available():
        raise RuntimeError("INKFORM_LLM_ENDPOINT is not set — no model is wired in")
    import urllib.request

    cfg = config()
    body = json.dumps({"model": cfg["model"], "messages": messages}).encode("utf-8")
    req = urllib.request.Request(
        cfg["endpoint"], data=body, method="POST",
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {cfg['key']}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


def generate_proposals(requirement: dict, materials: list) -> list[dict]:
    """Ask the model for candidates; returns raw dicts (to be checked)."""
    text = chat([{"role": "user", "content": build_candidates_prompt(requirement, materials)}])
    return parse_candidates(text)

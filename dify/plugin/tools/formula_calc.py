"""Turn the workflow's formula JSON into calc-service requests.

No Dify imports here, so everything in this module is testable with plain pytest
(see ../tests/test_formula_calc.py).

The workflow hands over a document shaped like this (see the last LLM node in
ink-formula-workflow.yml):

    {
      "Substrate": "PET",
      "PrintType": "gravure",
      "Formula_Solutions": [
        {"Title": "option A", "lines": [
            {"Material_Name": "xylene-30%", "Weight": "30%"},
            ...
        ]}
      ]
    }

calc-service only knows materials by the `code` in its own catalogue, so each line is
resolved by code first, then by English name, then by Chinese name. Lines that cannot
be resolved are reported instead of silently dropped: a verdict computed from half a
formula would read as a pass.
"""

from __future__ import annotations

import json
import re
from typing import Any

import requests

PERCENT_SUFFIX = re.compile(r"^(.*?)[\s\-—–]*(\d+(?:\.\d+)?)\s*%\s*$")


def extract_json(text: Any) -> dict:
    """Accept the JSON as-is or pull the outermost object out of a Markdown answer."""
    if isinstance(text, dict):
        return text
    if text is None or not str(text).strip():
        raise ValueError("FormulaData is empty")
    raw = str(text).strip()
    try:
        value = json.loads(raw)
    except ValueError:
        start, end = raw.find("{"), raw.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("FormulaData contains no JSON object") from None
        value = json.loads(raw[start : end + 1])
    if not isinstance(value, dict):
        raise ValueError("FormulaData must be a JSON object")
    return value


def _percent(value: Any) -> float | None:
    """`"30%"` / `"30"` / `30` -> 30.0; anything else -> None.

    A plain number is the usual case: `Weight` in the workflow answer is JSON, not text.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    match = PERCENT_SUFFIX.match(text)
    if match:
        return float(match.group(2))
    try:
        return float(text)
    except ValueError:
        return None


def _split_material(raw: Any) -> tuple[str, float | None]:
    """`"xylene-30%"` -> ("xylene", 30.0); `"xylene"` -> ("xylene", None)."""
    text = str(raw or "").strip()
    match = PERCENT_SUFFIX.match(text)
    if match:
        return match.group(1).strip(" -—–"), float(match.group(2))
    return text, None


def parse_formula_data(formula_data: Any) -> list[dict]:
    """Return `[{"title": str, "lines": [{"material": str, "percent": float | None}]}]`.

    Both key spellings are accepted: the one in the prompt (`Formula_Solutions`,
    `Title`, `lines`, `Material_Name`, `Weight`) and the plainer one a model may
    fall back to (`solutions`, `name`, `materials`, `material`, `percentage`).
    """
    data = extract_json(formula_data)
    solutions = data.get("Formula_Solutions") or data.get("solutions") or []
    if not isinstance(solutions, list):
        raise ValueError("Formula_Solutions must be an array")

    parsed = []
    for index, solution in enumerate(solutions):
        if not isinstance(solution, dict):
            continue
        raw_lines = solution.get("lines") or solution.get("materials") or []
        lines = []
        for line in raw_lines if isinstance(raw_lines, list) else []:
            if not isinstance(line, dict):
                continue
            raw_material = line.get("Material_Name") or line.get("material")
            material, percent = _split_material(raw_material)
            explicit = line.get("Weight") if line.get("Weight") is not None else line.get("percentage")
            if explicit is not None:
                percent = _percent(explicit)
            if material:
                lines.append({"material": material, "percent": percent})
        parsed.append(
            {
                "title": str(solution.get("Title") or solution.get("name") or f"solution {index + 1}"),
                "lines": lines,
            }
        )
    return parsed


# Names a model writes that are not the catalogue's own spelling. Without these the
# line is silently left out of the check and the coverage drops.
ALIASES = {
    "水": "WATER",
    "自来水": "WATER",
    "纯水": "WATER",
    "去离子水": "WATER",
    "钛白": "TIO2",
    "钛白粉": "TIO2",
    "炭黑": "CAB",
    "碳黑": "CAB",
    "二甲苯": "XYL",
    "醋酸丁酯": "BAC",
    "丙二醇甲醚": "PM",
}


def _lookup(catalogue: list[dict]) -> dict[str, str]:
    lookup = {}
    for material in catalogue:
        for key in ("code", "name", "name_zh"):
            value = material.get(key)
            if value:
                lookup.setdefault(str(value).strip().casefold(), material["code"])
    for alias, code in ALIASES.items():
        lookup.setdefault(alias.casefold(), code)
    return lookup


def build_requests(parsed: list[dict], catalogue: list[dict]) -> list[dict]:
    """Match every line against the calculator catalogue.

    Returns one entry per solution: `body` is what goes to `POST /calc-formula`
    (or `None` when nothing matched), `unmatched` lists what was left out with its
    percentage, so the share of the formula that was actually checked can be computed.
    """
    lookup = _lookup(catalogue)
    built = []
    for solution in parsed:
        lines, unmatched = [], []
        for line in solution["lines"]:
            code = lookup.get(line["material"].casefold())
            if code is None or line["percent"] is None:
                unmatched.append(line)
            else:
                lines.append({"code": code, "parts": line["percent"]})
        built.append(
            {
                "title": solution["title"],
                "body": {"name": solution["title"], "lines": lines} if lines else None,
                "unmatched": unmatched,
                "line_count": len(solution["lines"]),
            }
        )
    return built


def _coverage_pct(request: dict) -> float | None:
    """Share of the formula's weight (in %) that the calculator could actually see."""
    checked = sum(line["parts"] for line in request["body"]["lines"])
    known_rest = sum(line["percent"] or 0 for line in request["unmatched"])
    total = checked + known_rest
    return round(checked / total * 100, 1) if total else None


def _service_error(response: requests.Response) -> str:
    try:
        return str(response.json().get("message") or response.text[:300])
    except ValueError:
        return response.text[:300]


def check_formulas(
    formula_data: Any,
    calc_service_url: str,
    catalogue: list[dict] | None = None,
    timeout: float = 30.0,
) -> dict:
    """Send every solution to calc-service and collect the verdicts.

    One solution failing does not stop the others; the failure is reported in that
    solution's entry. Only a transport error (the calculator unreachable) raises.
    """
    base = calc_service_url.strip().rstrip("/")
    if not base:
        raise ValueError("calc_service_url is empty")
    if catalogue is None:
        response = requests.get(f"{base}/materials", timeout=timeout)
        response.raise_for_status()
        catalogue = response.json()

    results, unmatched_all = [], []
    for request in build_requests(parse_formula_data(formula_data), catalogue):
        result = {
            "title": request["title"],
            "line_count": request["line_count"],
            "unmatched": [line["material"] for line in request["unmatched"]],
        }
        if request["body"] is None:
            result.update(status="skipped", reason="no line matched the calculator catalogue")
        else:
            response = requests.post(f"{base}/calc-formula", json=request["body"], timeout=timeout)
            if response.status_code >= 400:
                result.update(status="error", error=_service_error(response))
            else:
                body = response.json()
                result.update(
                    status="ok",
                    checked_lines=len(request["body"]["lines"]),
                    coverage_pct=_coverage_pct(request),
                    properties=body.get("properties"),
                    verdict=body.get("verdict"),
                    findings=body.get("findings"),
                )
        unmatched_all.extend(line["material"] for line in request["unmatched"])
        results.append(result)
    return {
        "calc_service": base,
        "solutions": results,
        "unmatched": sorted(set(unmatched_all)),
    }

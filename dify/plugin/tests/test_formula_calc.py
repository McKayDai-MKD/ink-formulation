import sys
from pathlib import Path

import pytest

from tools.formula_calc import _percent, build_requests, check_formulas, parse_formula_data

CATALOGUE = [
    {"code": "XYL", "name": "Xylene", "name_zh": "二甲苯"},
    {"code": "ACR50", "name": "Thermoplastic acrylic resin, 50% in xylene", "name_zh": "热塑性丙烯酸树脂（50% 二甲苯溶液）"},
]

# The shape the last LLM node is asked to produce.
FORMULA = {
    "Substrate": "PET",
    "PrintType": "gravure",
    "Formula_Solutions": [
        {
            "Title": "option A",
            "lines": [
                {"Material_Name": "Xylene-30%", "Weight": "30%"},
                {"Material_Name": "二甲苯-20%", "Weight": "20%"},
                {"Material_Name": "mystery resin-50%", "Weight": "50%"},
            ],
        },
        {"Title": "option B", "lines": [{"Material_Name": "something else-100%", "Weight": "100%"}]},
    ],
}


def test_parse_prompt_format():
    parsed = parse_formula_data(FORMULA)
    assert [s["title"] for s in parsed] == ["option A", "option B"]
    assert parsed[0]["lines"][0] == {"material": "Xylene", "percent": 30.0}


def test_parse_fallback_keys_and_markdown_fence():
    text = '```json\n{"solutions": [{"name": "A", "materials": [{"material": "XYL", "percentage": "100%"}]}]}\n```'
    parsed = parse_formula_data(text)
    assert parsed == [{"title": "A", "lines": [{"material": "XYL", "percent": 100.0}]}]


@pytest.mark.parametrize("bad", ["", "not json at all", "[1, 2]"])
def test_parse_rejects_non_objects(bad):
    with pytest.raises(ValueError):
        parse_formula_data(bad)


def test_build_requests_matches_by_code_name_and_chinese_name():
    built = build_requests(parse_formula_data(FORMULA), CATALOGUE)
    assert built[0]["body"]["lines"] == [{"code": "XYL", "parts": 30.0}, {"code": "XYL", "parts": 20.0}]
    assert [line["material"] for line in built[0]["unmatched"]] == ["mystery resin"]
    assert built[1]["body"] is None


def test_check_formulas_reports_verdicts_and_unmatched_lines(stub):
    base, live = stub
    live.routes = {
        ("GET", "/materials"): (200, CATALOGUE),
        ("POST", "/calc-formula"): (200, {"properties": {"voc_g_per_l": 707.9}, "verdict": "VOC 708 g/L exceeds the limit of 420 g/L", "findings": []}),
    }
    result = check_formulas(FORMULA, base + "/")
    first, second = result["solutions"]
    assert first["status"] == "ok" and first["verdict"].startswith("VOC")
    assert first["checked_lines"] == 2 and first["unmatched"] == ["mystery resin"]
    # 50 parts out of a 100-part formula were checked
    assert first["coverage_pct"] == 50.0
    assert second["status"] == "skipped"
    assert result["unmatched"] == ["mystery resin", "something else"]
    assert [c[1] for c in live.calls] == ["/materials", "/calc-formula"]


def test_check_formulas_reports_a_rejected_formula_without_stopping(stub):
    base, live = stub
    live.routes = {
        ("GET", "/materials"): (200, CATALOGUE),
        ("POST", "/calc-formula"): (422, {"message": "unknown material code: 'XYL'"}),
    }
    result = check_formulas(FORMULA, base)
    assert result["solutions"][0]["status"] == "error"
    assert "unknown material code" in result["solutions"][0]["error"]
    assert len(result["solutions"]) == 2


def test_check_formulas_passes_the_workflows_percentage_as_parts(stub):
    base, live = stub
    live.routes = {
        ("GET", "/materials"): (200, CATALOGUE),
        ("POST", "/calc-formula"): (200, {"properties": {}, "verdict": "", "findings": []}),
    }
    check_formulas(FORMULA, base)
    sent = [c for c in live.calls if c[1] == "/calc-formula"][0][2]
    assert sent == {"name": "option A", "lines": [{"code": "XYL", "parts": 30.0}, {"code": "XYL", "parts": 20.0}]}


def test_check_formulas_needs_a_url():
    with pytest.raises(ValueError):
        check_formulas(FORMULA, "  ")


@pytest.mark.parametrize("value", [30, 30.0, "30", "30.0", "30%"])
def test_weight_as_a_number_is_not_dropped(value):
    """`Weight` is JSON in the workflow answer. A bare number used to parse as None,
    which left every line unmatched and the check silently saw nothing."""
    assert _percent(value) == 30.0


@pytest.mark.parametrize("value", [True, None, "", "abc", "1,5"])
def test_weight_rejects_what_is_not_a_number(value):
    assert _percent(value) is None


def test_common_aliases_match_the_catalogue():
    """A model writes "水"; the catalogue says "去离子水". The line must still be checked."""
    catalogue = [{"code": "WATER", "name": "Deionised water", "name_zh": "去离子水"}]
    (request,) = build_requests([{"title": "t", "lines": [{"material": "水", "percent": 40}]}], catalogue)
    assert request["body"]["lines"] == [{"code": "WATER", "parts": 40}]
    assert request["unmatched"] == []


def test_against_the_real_calc_service():
    """End to end against calc-service itself; skipped when its directory is not next to this repo."""
    calc = Path(__file__).resolve().parents[3] / "calc-service"
    if not (calc / "app.py").exists():
        pytest.skip("calc-service not available")
    sys.path.insert(0, str(calc))
    import threading

    from werkzeug.serving import make_server

    import app as calc_app

    server = make_server("127.0.0.1", 0, calc_app.app)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        result = check_formulas(
            {
                "Formula_Solutions": [
                    {
                        "Title": "clear acrylic",
                        "lines": [
                            {"Material_Name": "热塑性丙烯酸树脂（50% 二甲苯溶液）-50%", "Weight": "50%"},
                            {"Material_Name": "Xylene-50%", "Weight": "50%"},
                        ],
                    }
                ]
            },
            f"http://127.0.0.1:{server.server_port}",
        )
    finally:
        server.shutdown()
    solution = result["solutions"][0]
    assert solution["status"] == "ok" and solution["coverage_pct"] == 100.0
    assert solution["properties"]["voc_g_per_l"] == pytest.approx(707.9, abs=0.2)
    assert "exceeds" in solution["verdict"]

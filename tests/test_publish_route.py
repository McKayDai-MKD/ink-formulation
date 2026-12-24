"""CMS publish gate (contract): the TS route mirrors decide_publish.

The Strapi controller cannot run in unit tests here; this test pins the
contract that the route must satisfy, so a regression in the TS is caught by
the same reasons the engine uses.
"""

import re
from pathlib import Path

CTRL = (
    Path(__file__).resolve().parent.parent
    / "cms" / "src" / "api" / "formula-history" / "controllers" / "formula-history.ts"
)


def _src() -> str:
    return CTRL.read_text(encoding="utf-8")


def test_publish_only_for_pass():
    s = _src()
    assert "async publish(" in s
    assert "verdict !== 'pass'" in s
    assert "422" in s                    # refused, not a silent success
    assert "State: 'published'" in s     # the state it moves to


def test_refusals_carry_reasons_for_all_three_non_pass_verdicts():
    s = _src()
    for key in ("advisory", "warn", "reject"):
        assert key in s, key
    # each one has a distinct reason string
    assert "not trustworthy enough" in s
    assert "human approval" in s
    assert "blocked by a rule" in s


def test_route_is_registered():
    r = (
        Path(__file__).resolve().parent.parent
        / "cms" / "src" / "api" / "formula-history" / "routes" / "01-custom-formula-history.ts"
    ).read_text(encoding="utf-8")
    assert "/formula-histories/:documentId/publish" in r
    assert "formula-history.publish" in r

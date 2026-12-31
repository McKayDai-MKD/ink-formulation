"""Publish gate + state machine + audit — ARCHITECTURE.md §3, ACCEPTANCE.md.

The gate is where a verdict becomes a decision: only a `pass` may enter the
official formula history. `advisory` results (D0 / low coverage) are refused
outright — they are not trustworthy enough to publish.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

# States a formula can be in.
STATES = ("draft", "designing", "validating", "reviewing", "published", "frozen", "retired")
ALLOWED_TRANSITIONS = {
    "draft": {"designing"},
    "designing": {"validating"},
    "validating": {"reviewing", "retired"},
    "reviewing": {"published", "retired"},
    "published": {"frozen", "retired"},
    "frozen": {"retired"},
    "retired": set(),
}

# Human-readable reason the gate refused.
REJECT_ADVISORY = "advisory: not trustworthy enough to publish (D0 / low coverage)"
REJECT_WARN = "warn: requires a human approval step, not a silent publish"
REJECT_REJECT = "reject: blocked by a rule"


@dataclass
class AuditEvent:
    at: str
    who: str
    action: str
    detail: str = ""

    @staticmethod
    def now(who: str, action: str, detail: str = "") -> "AuditEvent":
        return AuditEvent(
            at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            who=who,
            action=action,
            detail=detail,
        )


@dataclass
class GateDecision:
    allowed: bool
    reason: str
    state: str = ""

    @property
    def ok(self) -> bool:
        return self.allowed


class AuditLog:
    """Append-only. No edit / delete API on purpose."""

    def __init__(self) -> None:
        self._events: list[AuditEvent] = []

    def record(self, who: str, action: str, detail: str = "") -> AuditEvent:
        ev = AuditEvent.now(who, action, detail)
        self._events.append(ev)
        return ev

    def events(self) -> list[AuditEvent]:
        return list(self._events)


def decide_publish(verdict: str) -> GateDecision:
    """The publish gate: only `pass` passes."""
    if verdict == "pass":
        return GateDecision(True, "pass: publishable", "published")
    if verdict == "advisory":
        return GateDecision(False, REJECT_ADVISORY)
    if verdict == "warn":
        return GateDecision(False, REJECT_WARN)
    if verdict == "reject":
        return GateDecision(False, REJECT_REJECT)
    return GateDecision(False, f"unknown verdict {verdict!r}")


def transition(state: str, to: str, *, who: str = "system", log: AuditLog | None = None) -> str:
    """Move a formula between states. Refuses illegal transitions."""
    if state not in STATES or to not in STATES:
        raise ValueError(f"unknown state {state!r} -> {to!r}")
    if to not in ALLOWED_TRANSITIONS[state]:
        raise ValueError(f"illegal transition {state} -> {to}")
    if log is not None:
        log.record(who, "transition", f"{state} -> {to}")
    return to

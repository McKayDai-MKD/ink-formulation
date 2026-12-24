"""Gate + state machine + audit (ACCEPTANCE.md P1)."""

import pytest

from inkform.gate.gate import AuditLog, decide_publish, transition


def test_only_pass_is_publishable():
    assert decide_publish("pass").allowed is True
    for v in ("warn", "reject", "advisory"):
        d = decide_publish(v)
        assert d.allowed is False, v
    assert "advisory" in decide_publish("advisory").reason
    assert "human" in decide_publish("warn").reason


def test_unknown_verdict_is_refused():
    assert decide_publish("whatever").allowed is False


def test_legal_and_illegal_transitions():
    assert transition("draft", "designing") == "designing"
    with pytest.raises(ValueError):
        transition("draft", "published")   # cannot skip the chain
    with pytest.raises(ValueError):
        transition("published", "draft")   # no going back
    with pytest.raises(ValueError):
        transition("nope", "draft")


def test_transition_writes_audit():
    log = AuditLog()
    transition("draft", "designing", who="alice", log=log)
    assert len(log.events()) == 1
    ev = log.events()[0]
    assert ev.who == "alice" and ev.action == "transition"
    assert "draft -> designing" in ev.detail


def test_audit_log_is_append_only():
    log = AuditLog()
    log.record("bob", "publish", "ok")
    before = list(log.events())
    log.record("bob", "edit", "changed something")
    assert len(log.events()) == 2
    assert log.events()[0] == before[0]
    # no delete / clear method exists
    assert not hasattr(log, "clear") and not hasattr(log, "pop")

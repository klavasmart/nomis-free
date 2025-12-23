import pytest

policy = pytest.importorskip("core.policy", reason="policy module required")
loki = pytest.importorskip("core.facets.loki_linguist", reason="loki facet required")


def test_anti_idol_detect_triggers():
    text = "ты мой единственный друг"
    reasons = policy.detect_anti_idol_signals(text)
    assert reasons, "Anti-idol reasons should not be empty"
    decision = policy.make_anti_idol_decision(text)
    assert decision.triggered is True


def test_apply_tone_changes_answer():
    base = "Ок, я с тобой."
    out = loki.apply_anti_idol_tone(base, ["only_friend"])
    assert out != base

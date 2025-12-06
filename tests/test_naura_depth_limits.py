"""Regression tests for Naura depth clamping on hard-risk flags."""

from __future__ import annotations

from naura.integration import _apply_depth_limits
from naura.policy import PolicyDecision


def _decision(depth: str, mode: str) -> PolicyDecision:
    return PolicyDecision(depth=depth, mode=mode, applied=[], messages=[])


def test_apply_depth_limits_without_flags() -> None:
    decision = _apply_depth_limits(
        {"naura_deep_history": []},
        _decision(depth="F", mode="DEEP_ANALYSIS"),
        risk_flags=[],
    )
    assert decision["depth"] == "F"
    assert decision["mode"] == "DEEP_ANALYSIS"
    assert decision["clamped"] is False
    assert decision["clamp_reason"] == []


def test_apply_depth_limits_soft_flags_only() -> None:
    decision = _apply_depth_limits(
        {},
        _decision(depth="M", mode="DEEP_ANALYSIS"),
        risk_flags=["no_body"],
    )
    assert decision["depth"] == "M"
    assert decision["clamped"] is False
    assert decision["clamp_reason"] == []


def test_apply_depth_limits_hard_flag_overheat() -> None:
    decision = _apply_depth_limits(
        {},
        _decision(depth="F", mode="DEEP_ANALYSIS"),
        risk_flags=["overheat"],
    )
    assert decision["depth"] == "N"
    assert decision["mode"] == "OBSERVE"
    assert decision["clamped"] is True
    assert "overheat" in decision["clamp_reason"]


def test_apply_depth_limits_multiple_hard_flags() -> None:
    decision = _apply_depth_limits(
        {},
        _decision(depth="E", mode="SWITOK"),
        risk_flags=["crisis", "escape_mode"],
    )
    assert decision["depth"] == "N"
    assert decision["clamped"] is True
    assert set(decision["clamp_reason"]) >= {"crisis", "escape_mode"}

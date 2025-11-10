"""Internal state assessment for Nomis."""

from __future__ import annotations

import json

from memory import store as memory_store


def _parse_self_audit() -> tuple[str, dict[str, bool]]:
    """Return the last self-audit report text and parsed policy status."""

    path = memory_store.SELFAUDIT_LAST_PATH
    if not path.exists():
        return "", {}

    content = path.read_text(encoding="utf-8").strip()
    policy_status: dict[str, bool] = {}
    if not content:
        return "", {}

    for line in content.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("Policy status JSON:"):
            payload = line.split(":", 1)[-1].strip()
            try:
                policy_status = json.loads(payload)
            except json.JSONDecodeError:
                policy_status = {}
        elif line.startswith("Policy:") and not policy_status:
            tokens = [token.strip()
                                  for token in line.split(":", 1)[-1].split(";")]
            for token in tokens:
                if not token:
                    continue
                parts = token.rsplit(" ", 1)
                if len(parts) != 2:
                    continue
                name, mark = parts
                policy_status[name.strip()] = "❌" not in mark

    return content, policy_status


def _detect_drift(report_text: str) -> bool:
    lowered = report_text.lower()
    return any(marker in lowered for marker in ["тон звучит", "расхожд", "self-audit failed"])


def _detect_silence(report_text: str) -> bool:
    return "низкая активность" in report_text.lower()


def _detect_disconnect(report_text: str) -> bool:
    lowered = report_text.lower()
    return "отрыв" in lowered or "disconnected" in lowered


def _policy_ok(status: dict[str, bool], report_text: str) -> bool:
    if status:
        return all(status.values())
    return "❌" not in report_text


def get_internal_state() -> dict[str, object]:
    """Return a telemetry snapshot of Nomis internal state."""

    report_text, policy_status = _parse_self_audit()
    drift_detected = _detect_drift(report_text)
    silence_detected = _detect_silence(report_text)
    disconnected = _detect_disconnect(
        report_text) if silence_detected else False
    policy_ok = _policy_ok(policy_status, report_text)

    if not policy_ok:
        mood = "оборонительный"
    elif drift_detected:
        mood = "напряжённый"
    else:
        mood = "спокойный"

    stress_level = 0
    if drift_detected:
        stress_level = max(stress_level, 1)
    if silence_detected:
        stress_level = max(stress_level, 2)
    if not policy_ok:
        stress_level = 3

    if disconnected:
        connection_quality = "disconnected"
    elif silence_detected:
        connection_quality = "drifting"
    else:
        connection_quality = "stable"

    return {
        "mood": mood,
        "stress_level": stress_level,
        "connection_quality": connection_quality,
    }


__all__ = ["get_internal_state"]

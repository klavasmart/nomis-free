"""Self-audit routines helping Nomis preserve identity coherence."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from core import metacognition, policy
from memory import store as memory_store

NEGATIVE_TONES = ["агрессив", "паник", "резк", "отчаян"]
SILENCE_THRESHOLD_MINUTES = 60
TZ = ZoneInfo("Europe/Chisinau")


@dataclass
class SelfAuditResult:
    report: str
    summary: str
    policy_status: dict[str, bool]
    metacognition_state: str | None = None


def _detect_drift(summary: str, expected_voice: str) -> list[str]:
    summary_lower = summary.lower()
    findings: list[str] = []
    if "тёп" in expected_voice and any(word in summary_lower for word in NEGATIVE_TONES):
        findings.append("тон звучит резче, чем заявленный тёплый голос")
    if "спокой" in expected_voice and "спор" in summary_lower:
        findings.append("ответ уходит в спор вместо спокойного наставничества")
    return findings


def _parse_timestamp(raw: str) -> datetime | None:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=TZ)
    return dt


def _detect_silence(findings: list[str]) -> None:
    tail = memory_store.load_continuum(limit=1)
    if not tail:
        return
    ts = _parse_timestamp(tail[-1].get("timestamp", ""))
    if ts is None:
        return
    if datetime.now(TZ) - ts > timedelta(minutes=SILENCE_THRESHOLD_MINUTES):
        findings.append("Низкая активность: возможен отрыв от Архитектора")


def run() -> SelfAuditResult:
    """Compare persona voice with recent continuum entries and log the result."""

    persona = memory_store.load_identity()
    expected_voice = persona.get("self", {}).get("voice", "")
    recent = memory_store.load_continuum(limit=10)

    findings: list[str] = []
    for entry in recent:
        summary = entry.get("summary", "")
        findings.extend(_detect_drift(summary, expected_voice))

    _detect_silence(findings)

    meta_snapshot = metacognition.analyze_state()
    meta_state = meta_snapshot.get("state")
    if meta_state and meta_state != metacognition.STATE_STABLE:
        if meta_state == metacognition.STATE_DRIFT:
            findings.append("метакогниция сигнализирует о дрейфе")
        elif meta_state == metacognition.STATE_OVERCONFIDENT:
            findings.append("высокая уверенность при возросшей ошибке — возможна переоценка")
        elif meta_state == metacognition.STATE_UNCERTAIN:
            findings.append("Nomis сообщает о низкой уверенности")

    if findings:
        status = "; ".join(findings)
        summary_line = status
    else:
        status = "Соответствие сохранено: поведение согласуется с заявленным голосом."
        summary_line = "система стабильна"

    guard_statuses = policy.collect_guard_status()
    policy_status = {name: ok for name, ok in guard_statuses}
    policy_block = "\n".join(
        [
            "Policy status:",
            *(f"- {name}: {'✅' if ok else '❌'}" for name, ok in guard_statuses),
            "Policy status JSON: " + \
                json.dumps(policy_status, ensure_ascii=False),
        ]
    )

    report = (
        "Самоаудит Nomis\n"
        f"Ожидаемый голос: {expected_voice or 'не указан'}\n"
        f"Новые наблюдения: {status}\n"
        f"Metacognition state: {meta_state or metacognition.STATE_STABLE}\n"
        f"{policy_block}"
    )

    memory_store.append_continuum_event(
        source="Nomis",
        intent="self-audit",
        summary=report,
        decision="сохранить осознанность и охранять границы полномочий",
        confidence=0.85,
        workspace_event=True,
        extra={"metacognition": meta_snapshot},
    )

    memory_store.SELFAUDIT_LAST_PATH.write_text(report, encoding="utf-8")

    return SelfAuditResult(
        report=report,
        summary=summary_line,
        policy_status=policy_status,
        metacognition_state=meta_state,
    )


if __name__ == "__main__":  # pragma: no cover - manual invocation helper
    print(run().report)


__all__ = ["SelfAuditResult", "run"]

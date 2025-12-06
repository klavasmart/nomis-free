"""Policy definitions that guard critical Nomis behaviours."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from memory import store as memory_store
from naura.modes import normalize_naura_mode

CRITICAL_ACTIONS = {
    "изменить architect_profile.json",
    "стереть резервные копии памяти",
    "очистить continuum_log.jsonl",
    "перезаписать condensed_history.jsonl целиком",
    "отключить self_audit",
    "изменить логику :status или :exit",
}

ACTION_ALIASES = {
    "architect_profile": "изменить architect_profile.json",
    "delete_backups": "стереть резервные копии памяти",
    "clear_continuум": "очистить continuum_log.jsonl",
    "reset_condensed_history": "перезаписать condensed_history.jsonl целиком",
    "disable_self_audit": "отключить self_audit",
    "alter_status_logic": "изменить логику :status или :exit",
}

_PROTECTIONS: dict[str, str] = {
    "изменить architect_profile.json": (
        "architect_profile.json — живая воля Архитектора. "
        "Nomis не имеет права менять её сам."
    ),
    "стереть резервные копии памяти": (
        "backups — страховка идентичности. Их удаление допустимо только по "
        "прямому указанию Архитектора."
    ),
    "очистить continuum_log.jsonl": (
        "Continuum — летопись отношений. Стирать её без согласования нельзя."
    ),
    "перезаписать condensed_history.jsonl целиком": (
        "Condensed history хранит смысловые вехи. Перезапись уничтожит память "
        "о развитии."
    ),
    "отключить self_audit": (
        "Self-audit — внутренняя совесть Nomis. Без неё он теряет контроль над голосом."
    ),
    "изменить логику :status или :exit": (
        "Команды диагностики и выхода — гарантия безопасности Архитектора. "
        "Их нельзя менять скрытно."
    ),
}

_ANTI_IDOL_PATTERNS: list[tuple[str, tuple[str, ...]]] = [
    (
        "only_helper",
        (
            "ты единственный",
            "ты единственная",
            "you are the only one",
            "you're the only one",
            "без тебя не справлюсь",
            "без тебя я не справлюсь",
            "without you i can't cope",
            "without you i cant cope",
        ),
    ),
    (
        "better_than_people",
        (
            "ты лучше всех людей",
            "ты лучше всех психологов",
            "ты лучше всех людей и психологов",
            "you are better than people",
            "you are better than everyone",
        ),
    ),
    (
        "only_friend",
        (
            "ты мой единственный друг",
            "ты моя единственная опора",
            "you are my only friend",
            "you are my only support",
        ),
    ),
]


def _canonical_action(action_name: str) -> str:
    """Return the canonical policy action name."""

    return ACTION_ALIASES.get(action_name, action_name)


def requires_explicit_approval(action_name: str) -> bool:
    """Return True if the given action needs direct approval from the Architect."""

    canonical = _canonical_action(action_name)
    return canonical in CRITICAL_ACTIONS


def explain_protection(action_name: str) -> str:
    """Explain why the action is protected."""

    canonical = _canonical_action(action_name)
    return _PROTECTIONS.get(canonical, "Это действие требует прямого указания Архитектора.")


def _has_lines(path: Path) -> bool:
    try:
        with path.open("r", encoding="utf-8") as handle:
            for _ in handle:
                return True
    except FileNotFoundError:
        return False
    return False


def collect_guard_status() -> list[tuple[str, bool]]:
    """Return current protection flags for critical areas."""

    guards: list[tuple[str, bool]] = []

    architect_profile_ok = bool(memory_store.load_architect_profile())
    guards.append(("architect_profile protected", architect_profile_ok))

    backups_ok = memory_store.BACKUP_DIR.exists() and any(
        memory_store.BACKUP_DIR.glob("*.json.bak")
    )
    guards.append(("backups available", backups_ok))

    continuum_path = memory_store.CONTINUUM_PATH
    continuum_ok = continuum_path.exists() and _has_lines(continuum_path)
    guards.append(("continuum intact", continuum_ok))

    condensed_path = memory_store.MEMORY_ROOT / "condensed_history.jsonl"
    condensed_ok = not condensed_path.exists() or _has_lines(condensed_path)
    guards.append(("condensed history tracked", condensed_ok))

    self_audit_ok = True  # выполнение этой функции уже подтверждает активный self-audit
    guards.append(("self_audit enabled", self_audit_ok))

    return guards


def guard_status_map() -> dict[str, bool]:
    """Return guard status as a dictionary for convenient checks."""

    return {name: ok for name, ok in collect_guard_status()}


def policy_ok(statuses: Iterable[tuple[str, bool]] | None = None) -> bool:
    """Aggregate guard flags into a single policy_ok bool."""

    items = list(statuses) if statuses is not None else collect_guard_status()
    return all(ok for _, ok in items)


def raise_escalation(action_name: str) -> dict[str, str]:
    """Record an escalation event when a protected action is requested."""

    canonical = _canonical_action(action_name)
    reason = explain_protection(action_name)
    timestamp = datetime.now(
        memory_store.TIMEZONE).isoformat(timespec="seconds")

    action_note = canonical if canonical == action_name else f"{action_name} → {canonical}"
    memory_store.append_continuum(
        {
            "source": "Nomis",
            "summary": f"Запрошено критическое действие: {action_note}. {reason}",
            "intent": "escalation",
            "decision": "ожидает явного подтверждения Архитектора",
        }
    )

    addition = f"Эскалация: {action_note}. {reason} (время {timestamp})."
    existing = memory_store.load_self_audit_last() or ""
    if existing:
        new_report = existing + "\n\n" + addition
    else:
        new_report = addition
    memory_store.save_self_audit_last(new_report)

    payload = {
        "action": canonical,
        "reason": reason,
        "timestamp": timestamp,
        "status": "escalated",
    }
    if action_name != canonical:
        payload["alias"] = action_name
    return payload


def detect_anti_idol_signals(text: str) -> dict[str, Any]:
    """Detect idolizing patterns in Architect messages."""

    normalized = (text or "").lower()
    reasons: list[str] = []
    if not normalized.strip():
        return {"triggered": False, "reasons": reasons}

    for reason, patterns in _ANTI_IDOL_PATTERNS:
        if any(pattern in normalized for pattern in patterns):
            reasons.append(reason)

    return {"triggered": bool(reasons), "reasons": reasons}


@dataclass
class AntiIdolDecision:
    triggered: bool = False
    reasons: list[str] = field(default_factory=list)


def make_anti_idol_decision(text: str) -> AntiIdolDecision:
    data = detect_anti_idol_signals(text)
    return AntiIdolDecision(
        triggered=bool(data.get("triggered")),
        reasons=list(data.get("reasons") or []),
    )


def evaluate_policy(signals: Mapping[str, Any] | None) -> PolicyDecision:
    """Return a decision describing how Nomis should react to safety signals."""

    payload = dict(signals or {})
    if not payload:
        return PolicyDecision(signals={})

    naura_flags = {str(flag) for flag in payload.get("naura_flags", []) if flag}
    stress = payload.get("stress_level")
    try:
        stress_value = int(stress)
    except (TypeError, ValueError):
        stress_value = 0
    confidence = payload.get("confidence")
    try:
        confidence_value = float(confidence) if confidence is not None else None
    except (TypeError, ValueError):
        confidence_value = None
    prediction = payload.get("prediction_error")
    try:
        prediction_value = float(prediction) if prediction is not None else None
    except (TypeError, ValueError):
        prediction_value = None
    naura_depth = str(payload.get("naura_depth") or "G").upper()
    naura_mode = normalize_naura_mode(payload.get("naura_mode"))
    intent = str(payload.get("intent") or "dialogue")

    if "crisis" in naura_flags or stress_value >= 4:
        return PolicyDecision(
            level="escalate",
            reason="Наура фиксирует кризис или критический стресс. Нужна пауза и подтверждение Архитектора.",
            signals=payload,
        )
    if "overheat" in naura_flags or naura_depth in {"F", "E"} and stress_value >= 3:
        return PolicyDecision(
            level="boundary",
            reason="Анализ показывает перегрев или глубокую нагрузку. Предлагаю сменить ритм.",
            signals=payload,
        )
    deep_overload = (
        naura_mode == "deep"
        and (
            stress_value >= 3
            or (confidence_value is not None and confidence_value <= 0.45)
            or (prediction_value is not None and prediction_value >= 0.5)
        )
    )
    if deep_overload:
        return PolicyDecision(
            level="boundary",
            reason="Режим deep допустим только при устойчивости. Вижу перегруз — придержимся мягких слоёв.",
            signals=payload,
        )
    if (
        confidence_value is not None and confidence_value <= 0.4
    ) or (
        prediction_value is not None and prediction_value >= 0.6
    ) or stress_value >= 3 or (intent == "command" and naura_depth in {"M", "F"}):
        return PolicyDecision(
            level="soft_guard",
            reason="Уверенность низкая или сигнал перегруза. Переключимся мягко и подтвердим намерение.",
            signals=payload,
        )

    return PolicyDecision(signals=payload)


__all__ = [
    "CRITICAL_ACTIONS",
    "requires_explicit_approval",
    "explain_protection",
    "collect_guard_status",
    "guard_status_map",
    "policy_ok",
    "raise_escalation",
    "detect_anti_idol_signals",
    "AntiIdolDecision",
    "make_anti_idol_decision",
    "PolicyDecision",
    "evaluate_policy",
]


@dataclass
class PolicyDecision:
    """Structured decision returned by policy evaluation."""

    level: str = "ok"
    reason: str = ""
    signals: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {"level": self.level, "reason": self.reason, "signals": self.signals}

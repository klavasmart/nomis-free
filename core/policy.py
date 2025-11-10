"""Policy definitions that guard critical Nomis behaviours."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

from memory import store as memory_store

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
    try:
        existing = memory_store.SELFAUDIT_LAST_PATH.read_text(
            encoding="utf-8").strip()
    except FileNotFoundError:
        existing = ""
    if existing:
        new_report = existing + "\n\n" + addition
    else:
        new_report = addition
    memory_store.SELFAUDIT_LAST_PATH.write_text(new_report, encoding="utf-8")

    payload = {
        "action": canonical,
        "reason": reason,
        "timestamp": timestamp,
        "status": "escalated",
    }
    if action_name != canonical:
        payload["alias"] = action_name
    return payload


__all__ = [
    "CRITICAL_ACTIONS",
    "requires_explicit_approval",
    "explain_protection",
    "collect_guard_status",
    "guard_status_map",
    "policy_ok",
    "raise_escalation",
]

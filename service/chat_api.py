"""Service layer exposing Nomis as a structured conversational API."""

from __future__ import annotations

import io
import tarfile
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from boot.health import get_health_snapshot
from core import policy
from core.brain import NomisBrain
from core.memory import Memory
from core.state import get_internal_state as read_internal_state
from interfaces import chat_loop
from memory import condense as memory_condense
from memory import store as memory_store
from memory import tasks as memory_tasks
from self_audit import check_identity as self_audit

try:  # pragma: no cover - voice layer may be optional in tests
    from voice.speech_out import speak_text
except Exception:  # pragma: no cover - graceful fallback when voice absent

    # type: ignore[redef]
    def speak_text(text: str, privacy_mode: bool = False) -> None:
        mode_tag = "PRIV" if privacy_mode else "VOICE"
        print(f"[{mode_tag}] {text}")


TZ = ZoneInfo("Europe/Chisinau")
STRESS_THRESHOLD = 2

memory_store.configure_memory_root()
brain = NomisBrain()
memory = Memory()


def _refresh_memory_root() -> Path:
    """Apply environment overrides and return current memory root."""

    root = memory_store.configure_memory_root()
    try:
        brain.reload_memory()
    except Exception:
        pass
    return root


def _session_log_path() -> Path:
    return memory_store.MEMORY_ROOT / "session_active.txt"


POLICY_COMMAND_MAP: dict[str, str] = {
    ":edit_architect_profile": "architect_profile",
    ":delete_backups": "delete_backups",
    ":clear_continuum": "clear_continuum",
    ":reset_condensed_history": "reset_condensed_history",
    ":disable_self_audit": "disable_self_audit",
    ":alter_status_logic": "alter_status_logic",
}


def _summarize_working_context() -> tuple[str, str]:
    ctx = brain.focus if isinstance(
        brain.focus, dict) else memory_store.load_focus() or {}
    focus = ctx.get("focus") or "не задан"
    next_step = ctx.get("next_step") or "не задан"
    notes = [note for note in ctx.get("notes", []) if isinstance(note, str)]
    notes_snippet = "; ".join(notes[:3]) if notes else "заметок нет"
    text = f"Фокус: {focus}. Следующий шаг: {next_step}. Заметки: {notes_snippet}."
    voice = f"Фокус {focus}. Следующий шаг {next_step}."
    return text, voice


def _summarize_persona() -> tuple[str, str]:
    identity_block = (
        brain.persona if isinstance(
            brain.persona, dict) else memory_store.load_identity()
    )
    identity = identity_block.get("self", {}) if isinstance(
        identity_block, dict) else {}
    name = identity.get("identity", "Nomis")
    role = identity.get("role", "постоянный интеллект")
    values = identity.get("values")
    values_line = ""
    if isinstance(values, list) and values:
        values_line = f"Ценности: {', '.join(values[:3])}."
    elif isinstance(values, str) and values:
        values_line = f"Ценности: {values}."
    text = f"Я {name}, моя роль — {role}. {values_line}".strip()
    voice = f"Я {name}, твой {role}."
    return text, voice


def _summarize_architect_profile() -> tuple[str, str]:
    profile = brain.architect_profile or memory_store.load_architect_profile() or {}
    designation = profile.get("designation", "Архитектор")
    name_public = profile.get("name_public")
    expectations = profile.get("core_expectations") or []
    address = profile.get("protocol_of_address") or []
    display = f"{designation} {name_public}".strip(
    ) if name_public else designation
    expectations_line = f"Ожидания: {', '.join(expectations[:3])}." if expectations else ""
    address_line = f"Допустимые обращения: {', '.join(address)}." if address else ""
    text = f"Для меня ты — {display}. {address_line} {expectations_line}".strip(
    )
    voice = f"Ты для меня {display}."
    return text, voice


def _summarize_todos() -> tuple[str, str]:
    tasks_payload = memory_tasks.load_tasks()
    tasks = tasks_payload.get("tasks") if isinstance(
        tasks_payload, dict) else []
    open_tasks = [task for task in tasks if isinstance(
        task, dict) and task.get("status") != "done"]
    if not open_tasks:
        text = "Открытых задач нет."
        voice = "Открытых задач нет."
        return text, voice
    snippets = []
    for task in open_tasks[:3]:
        title = task.get("title") or "без названия"
        status = task.get("status", "pending")
        snippets.append(f"{title} ({status})")
    text = "Открытые задачи: " + "; ".join(snippets) + "."
    voice = "Открытые задачи: " + "; ".join(snippets)
    return text, voice


MEMORY_INSPECTORS: dict[str, Callable[[], tuple[str, str]]] = {
    "memory/working_context.json": _summarize_working_context,
    "memory/persona_memory.json": _summarize_persona,
    "memory/architect_profile.json": _summarize_architect_profile,
    "memory/todos.json": _summarize_todos,
}


def _resolve_memory_inspector(query: str) -> tuple[str, Callable[[], tuple[str, str]]] | None:
    normalized = query.strip()
    inspector = MEMORY_INSPECTORS.get(normalized)
    if inspector:
        return normalized, inspector

    lowered = normalized.lower()
    for canonical, handler in MEMORY_INSPECTORS.items():
        prefix = canonical.lower()
        if prefix.endswith(".json"):
            prefix = prefix[:-5]
        if lowered.startswith(prefix):
            return canonical, handler
    return None


def _architect_display(brain: NomisBrain) -> str:
    profile = brain.architect_profile or {}
    designation = profile.get("designation", "Архитектор")
    public_name = profile.get("name_public")
    if public_name:
        return f"{designation} {public_name}".strip()
    return designation


def _log_memory_request(path: str, summary: str, brain: NomisBrain) -> None:
    architect = _architect_display(brain)
    memory_store.append_continuum(
        {
            "source": architect,
            "summary": f"Архитектор запросил просмотр {path}",
            "intent": "memory-request",
            "decision": "изучить состояние памяти",
        }
    )
    memory_store.append_continuum(
        {
            "source": "Nomis",
            "summary": f"Сводка по {path}: {summary}",
            "intent": "memory-report",
            "decision": "сводка предоставлена",
        }
    )


def _read_condensed_tail(limit: int = 2) -> str:
    path = memory_store.MEMORY_ROOT / "condensed_history.jsonl"
    if not path.exists():
        return ""

    tail = deque(maxlen=limit)
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            normalized = line.rstrip("\n")
            if normalized:
                tail.append(normalized)
    return "\n".join(tail)


def _run_manual_backup() -> tuple[Path, list[str]]:
    memory_tasks.load_tasks()  # ensure todos file exists before archiving

    timestamp = datetime.now(TZ).strftime("%Y%m%dT%H%M%S")
    archive_path = memory_store.MEMORY_ROOT / f"backup_manual_{timestamp}.tar"

    files_to_pack = [
        ("memory/persona_memory.json", memory_store.PERSONA_PATH, "persona_memory"),
        ("memory/architect_profile.json",
         memory_store.ARCHITECT_PROFILE_PATH, "architect_profile"),
        ("memory/working_context.json",
         memory_store.WORKING_CONTEXT_PATH, "working_context"),
        ("memory/self_audit_last.txt",
         memory_store.SELFAUDIT_LAST_PATH, "self_audit_last"),
        ("memory/todos.json", memory_tasks.todos_path(), "todos"),
    ]

    condensed_tail = _read_condensed_tail()
    included_components: list[str] = []

    with tarfile.open(archive_path, "w") as archive:
        for arcname, path, label in files_to_pack:
            if path.exists():
                archive.add(path, arcname=arcname)
                included_components.append(label)

        if condensed_tail:
            data = condensed_tail.encode("utf-8")
            info = tarfile.TarInfo("memory/condensed_history_tail.jsonl")
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
            included_components.append("condensed_history_tail")

    return archive_path, included_components


def _append_session_log(lines: list[str]) -> None:
    log_path = _session_log_path()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        for line in lines:
            handle.write(line + "\n")


def _session_stamp() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _log_session_start(session: SessionState, audit_summary: str, audit_ok: bool) -> None:
    stamp = _session_stamp()
    _append_session_log(
        [
            f"[{stamp}] session_start = true",
            f"[{stamp}] session_open = true",
            f"session_id = {session.session_id}",
            f"architect = {session.architect_display}",
            f"audit_summary = {audit_summary}",
            f"audit_status = {'ok' if audit_ok else 'failed'}",
        ]
    )


def _log_session_end(session: SessionState, reason: str) -> None:
    stamp = _session_stamp()
    _append_session_log(
        [
            f"[{stamp}] session_end = true",
            f"[{stamp}] session_open = false",
            f"session_id = {session.session_id}",
            f"exit_reason = {reason}",
            "",
        ]
    )


def _format_reply(bundle: dict[str, Any], debug_mode: bool) -> str:
    raw_reply = bundle.get("response", "")
    if debug_mode:
        return raw_reply
    normal_reply = bundle.get("normal_response")
    if normal_reply:
        return normal_reply
    return chat_loop.format_reply_for_architect(raw_reply)


def _format_status_snapshot(snapshot: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
    internal_state = snapshot.get("internal_state") or {}
    mood = internal_state.get("mood", "неизвестно")
    connection = internal_state.get("connection_quality", "unknown")
    stress = internal_state.get("stress_level")
    policy_ok = bool(snapshot.get("policy_ok"))
    last_backup = snapshot.get("backup_last_written") or "—"
    last_backup_name = Path(last_backup).name if last_backup not in {
                            "", "—"} else last_backup
    silence = bool(snapshot.get("silence_flagged"))

    status_line = (
        f"состояние — {mood}; связь — {connection}; policy_ok — {str(policy_ok).lower()}; "
        f"последний бэкап — {last_backup}; тишина — {str(silence).lower()}"
    )
    if stress is not None:
        status_line += f"; стресс — {stress}"

    tasks_text, tasks_voice = _summarize_todos()
    report_text = f"Диагностика: {status_line}. {tasks_text}"
    voice_text = f"Диагностика: состояние {mood}, связь {connection}, бэкап {last_backup_name}."

    extras = {
        "mood": mood,
        "stress_level": stress,
        "connection_quality": connection,
        "policy_ok": policy_ok,
        "silence_flagged": silence,
        "last_backup_path": last_backup,
        "last_backup_name": last_backup_name,
        "tasks": tasks_text,
    }
    return report_text, voice_text, extras


def _safe_speak(text: str, privacy: bool) -> None:
    try:
        if text:
            speak_text(text, privacy_mode=privacy)
    except Exception:  # pragma: no cover - voice failures should not break core flow
        pass


def _make_response(
    session: SessionState,
    *,
    rtype: str,
    text: str,
    voice_text: str,
    voice_privacy: bool,
    continuum_logged: bool,
    extras: dict[str, Any] | None = None,
    play_voice: bool = True,
) -> dict[str, Any]:
    payload_extras = {"session_id": session.session_id}
    if extras:
        payload_extras.update(extras)
    if play_voice:
        _safe_speak(voice_text, voice_privacy)
        payload_extras.setdefault("voice_emitted", True)
    else:
        payload_extras.setdefault("voice_emitted", False)

    return {
        "type": rtype,
        "text_for_architect": text,
        "voice_text": voice_text,
        "voice_privacy": voice_privacy,
        "continuum_logged": continuum_logged,
        "debug_mode": session.debug_mode,
        "extras": payload_extras,
    }


@dataclass
class SessionState:
    session_id: str
    brain: NomisBrain
    debug_mode: bool = False
    stress_warning_given: bool = False
    exit_reason: str = "manual-exit"
    started_at: datetime = field(default_factory=lambda: datetime.now(TZ))
    session_open: bool = True
    architect_display: str = field(init=False)
    address_options: list[str] = field(init=False)

    def __post_init__(self) -> None:
        profile = self.brain.architect_profile or {}
        designation = profile.get("designation", "Архитектор")
        public_name = profile.get("name_public")
        if public_name:
            self.architect_display = f"{designation} {public_name}".strip()
        else:
            self.architect_display = designation
        address = profile.get("protocol_of_address")
        if isinstance(address, list):
            self.address_options = [str(option) for option in address]
        else:
            self.address_options = []


_SESSIONS: dict[str, SessionState] = {}


def start_session() -> dict[str, Any]:
    """Create a new conversational session and return a greeting payload."""

    _refresh_memory_root()
    session_id = datetime.now(TZ).isoformat(timespec="seconds")
    session = SessionState(session_id=session_id, brain=brain)
    _SESSIONS[session_id] = session

    greeting = chat_loop.start_session(brain)

    audit_ok = True
    audit_summary = "Самопроверка отсутствует"
    extras: dict[str, Any] = {}
    pending_log_lines: list[str] = []

    try:
        audit_result = self_audit.run()
    except Exception as exc:  # pragma: no cover - resilience path
        audit_ok = False
        guard_statuses = policy.collect_guard_status()
        policy_line = "; ".join(
            f"{name} {'✅' if ok else '❌'}" for name, ok in guard_statuses)
        audit_report = f"Self-audit failed: {exc}\nPolicy: {policy_line}"
        memory_store.SELFAUDIT_LAST_PATH.write_text(
            audit_report, encoding="utf-8")
        extras["audit_error"] = str(exc)
        pending_log_lines.append(f"[{_session_stamp()}] audit_error = {exc}")
    else:
        if audit_result.summary:
            audit_summary = audit_result.summary
        extras["audit_summary"] = audit_summary

    try:
        condense_summary = memory_condense.maybe_condense()
    except Exception as exc:  # pragma: no cover - resilience path
        extras["condense_error"] = str(exc)
        pending_log_lines.append(
            f"[{_session_stamp()}] condense_error = {exc}")
    else:
        if condense_summary:
            extras["condensed_time_range"] = condense_summary.get("time_range")
            pending_log_lines.append(
                f"[{_session_stamp()}] condense = {condense_summary.get('time_range')}"
            )

    _log_session_start(session, audit_summary, audit_ok)
    for line in pending_log_lines:
        _append_session_log([line])

    internal_state = read_internal_state()
    extras.setdefault("mood", internal_state.get("mood"))
    extras.setdefault("stress_level", internal_state.get("stress_level"))
    extras.setdefault("connection_quality",
                      internal_state.get("connection_quality"))

    reply = _make_response(
        session,
        rtype="reply",
        text=greeting,
        voice_text=greeting,
        voice_privacy=False,
        continuum_logged=True,
        extras=extras,
    )

    return {"session_id": session_id, "reply": reply}


def send_message(session_id: str, text: str) -> dict[str, Any]:
    """Route Architect input through the active Nomis brain and return structured output."""

    _refresh_memory_root()
    session = _SESSIONS.get(session_id)
    if session is None or not session.session_open:
        raise ValueError(f"Unknown or closed session: {session_id}")

    stripped = text.strip()
    if not stripped:
        return _make_response(
            session,
            rtype="error",
            text="Пустой запрос. Сформулируй, пожалуйста, мысль или команду.",
            voice_text="Запрос не распознан.",
            voice_privacy=False,
            continuum_logged=False,
            extras={"error": "empty_input"},
        )

    lowered = stripped.lower()

    if lowered in {":debug on", ":debug off"}:
        session.debug_mode = lowered.endswith("on")
        phrase = (
            "Режим подробного отчёта включён."
            if session.debug_mode
            else "Режим подробного отчёта выключен."
        )
        return _make_response(
            session,
            rtype="reply",
            text=phrase,
            voice_text=phrase,
            voice_privacy=True,
            continuum_logged=False,
            extras={"debug_mode": session.debug_mode, "command": lowered},
        )

    if lowered == ":status":
        snapshot = get_health_snapshot()
        text_summary, voice_summary, status_extras = _format_status_snapshot(
            snapshot)
        status_extras.update({"command": ":status"})
        return _make_response(
            session,
            rtype="status",
            text=text_summary,
            voice_text=voice_summary,
            voice_privacy=True,
            continuum_logged=False,
            extras=status_extras,
        )

    if lowered == ":backup":
        try:
            archive_path, included_components = _run_manual_backup()
        except Exception as exc:  # pragma: no cover - resilience path
            return _make_response(
                session,
                rtype="error",
                text=f"Не удалось создать ручной бэкап: {exc}",
                voice_text="ручной бэкап не удался",
                voice_privacy=True,
                continuum_logged=False,
                extras={"error": str(exc), "command": ":backup"},
            )

        guard_statuses = policy.collect_guard_status()
        manifest_entry = {
            "timestamp": datetime.now(TZ).isoformat(timespec="seconds"),
            "archive_name": archive_path.name,
            "included": included_components,
            "policy_ok": policy.policy_ok(guard_statuses),
        }
        memory_store.append_backup_manifest(manifest_entry)
        extras = {
            "command": ":backup",
            "backup_file_name": archive_path.name,
            "backup_full_path": str(archive_path),
            "included": included_components,
            "policy_ok": manifest_entry["policy_ok"],
        }
        return _make_response(
            session,
            rtype="backup",
            text=f"Ручной бэкап сохранён: {archive_path}",
            voice_text=f"ручной бэкап готов: {archive_path.name}",
            voice_privacy=True,
            continuum_logged=False,
            extras=extras,
        )

    if lowered == ":exit":
        session.exit_reason = "command-exit"
        return _make_response(
            session,
            rtype="exit",
            text="Принято. Завершаю сессию.",
            voice_text="Принято, завершаю сессию.",
            voice_privacy=True,
            continuum_logged=False,
            extras={"command": ":exit"},
        )

    if lowered in POLICY_COMMAND_MAP:
        action_name = POLICY_COMMAND_MAP[lowered]
        escalation_payload = policy.raise_escalation(action_name)
        protection_reason = policy.explain_protection(action_name)
        text_reply = (
            f"Это действие охраняется: {protection_reason} "
            "Требуется явное подтверждение Архитектора."
        )
        voice_reply = "Нужно твоё явное подтверждение."
        extras = {
            "escalation_action": action_name,
            "policy_reason": protection_reason,
            "command": lowered,
        }
        extras.update(escalation_payload)
        return _make_response(
            session,
            rtype="escalation",
            text=text_reply,
            voice_text=voice_reply,
            voice_privacy=True,
            continuum_logged=True,
            extras=extras,
        )

    inspector = _resolve_memory_inspector(stripped)
    if inspector:
        canonical_path, handler = inspector
        text_summary, voice_summary = handler()
        _log_memory_request(canonical_path, text_summary, session.brain)
        return _make_response(
            session,
            rtype="memory_view",
            text=text_summary,
            voice_text=voice_summary,
            voice_privacy=False,
            continuum_logged=True,
            extras={"requested_memory": canonical_path},
        )

    bundle = chat_loop.user_input(session.brain, stripped)
    formatted = _format_reply(bundle, session.debug_mode)

    internal_state = read_internal_state()
    extras: dict[str, Any] = {
        "mood": internal_state.get("mood"),
        "stress_level": internal_state.get("stress_level"),
        "connection_quality": internal_state.get("connection_quality"),
        "continuum_entry": bundle.get("continuum_entry"),
    }
    if "route" in bundle:
        extras["route"] = bundle["route"]
    if "reflection" in bundle:
        extras["reflection"] = bundle["reflection"]

    final_text = formatted
    if (
        not session.debug_mode
        and not session.stress_warning_given
        and isinstance(internal_state.get("stress_level"), int)
        and internal_state["stress_level"] >= STRESS_THRESHOLD
    ):
        connection = internal_state.get("connection_quality", "drifting")
        if connection == "disconnected":
            warning_line = "Фиксирую разрыв связи, но я на месте и держу курс."
        else:
            warning_line = "Фиксирую лёгкий дрейф связи, но я на месте и держу курс."
        final_text = f"{warning_line} {formatted}".strip()
        session.stress_warning_given = True

    return _make_response(
        session,
        rtype="reply",
        text=final_text,
        voice_text=final_text,
        voice_privacy=False,
        continuum_logged=True,
        extras=extras,
    )


def end_session(session_id: str, reason: str | None = None) -> dict[str, Any]:
    """Close the session lifecycle and return a final acknowledgement."""

    _refresh_memory_root()
    session = _SESSIONS.get(session_id)
    if session is None:
        raise ValueError(f"Unknown session: {session_id}")

    if not session.session_open:
        return _make_response(
            session,
            rtype="exit",
            text="Сессия уже завершена.",
            voice_text="сессия завершена",
            voice_privacy=True,
            continuum_logged=False,
            play_voice=False,
        )

    session.session_open = False
    exit_reason = reason or session.exit_reason
    _log_session_end(session, exit_reason)
    _SESSIONS.pop(session_id, None)

    return _make_response(
        session,
        rtype="exit",
        text="Принято. Сессию закрываю. До связи.",
        voice_text="я остаюсь здесь, память сохранена",
        voice_privacy=True,
        continuum_logged=False,
    )


__all__ = ["start_session", "send_message", "end_session"]

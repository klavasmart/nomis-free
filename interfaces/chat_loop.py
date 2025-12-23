"""Local dialogue loop for interacting with Nomis."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from core.brain import NomisBrain
from memory import store as memory_store

TIMEZONE = ZoneInfo("Europe/Chisinau")


def _current_timestamp() -> str:
    """Return a timezone-aware timestamp for continuum entries."""

    return datetime.now(TIMEZONE).isoformat(timespec="seconds")


@dataclass
class ChatSession:
    """Stateful chat session binding the brain with persistence."""

    brain: NomisBrain

    def __post_init__(self) -> None:
        persona = self.brain.persona.get("self", {})
        self.nomis_name = persona.get("identity", "Nomis")
        self.nomis_role = persona.get("role", "персональный интеллект")

        self.architect_profile = self.brain.architect_profile or {}
        designation = self.architect_profile.get("designation", "Архитектор")
        public_name = self.architect_profile.get("name_public")
        if public_name:
            self.architect_display = f"{designation} {public_name}".strip()
        else:
            self.architect_display = designation
        self.address_options = self.architect_profile.get(
            "protocol_of_address") or []

    def start_session(self) -> str:
        focus = (
            self.brain.focus if isinstance(
                self.brain.focus, dict) else memory_store.load_focus()
        )
        current_focus = focus.get("focus") if isinstance(focus, dict) else None
        focus_line = current_focus or "фокус не задан"

        address_hint = (
            f" Допустимые обращения: {', '.join(self.address_options)}."
            if self.address_options
            else ""
        )
        greeting = (
            f"Архитектор: {self.architect_display}.{address_hint} "
            f"Nomis: {self.nomis_name}, {self.nomis_role}. "
            f"Текущий фокус — {focus_line}. Готов к диалогу."
        )
        memory_store.append_continuum(
            {
                "timestamp": _current_timestamp(),
                "source": "Nomis",
                "summary": "Начата новая сессия, проговорена идентичность.",
                "intent": "session-start",
                "decision": focus.get("next_step") if isinstance(focus, dict) else None,
            }
        )
        return greeting

    def handle_user_message(self, text: str) -> str:
        memory_store.append_continuum(
            {
                "timestamp": _current_timestamp(),
                "source": self.architect_display,
                "summary": text,
                "intent": "dialogue",
                "decision": "уточнить контекст и продолжить работу",
            }
        )

        result = self.brain.think(text)
        response = result["response"]
        continuum_entry = dict(result.get("continuum_entry", {}))
        continuum_entry.setdefault("timestamp", _current_timestamp())
        continuum_entry.setdefault("confidence", 0.7)
        memory_store.append_continuum(continuum_entry)
        self._maybe_update_focus(text, continuum_entry)
        payload = {
            "response": response,
            "continuum_entry": continuum_entry,
            "normal_response": self._compose_normal_reply(),
        }
        if "route" in result:
            payload["route"] = result["route"]
        if "reflection" in result:
            payload["reflection"] = result["reflection"]
        return payload

    def _maybe_update_focus(self, text: str, continuum_entry: dict) -> None:
        focus_state = (
            self.brain.focus
            if isinstance(self.brain.focus, dict)
            else memory_store.load_focus() or {}
        )
        lowered = text.lower()
        if "focus:" in lowered or "фокус:" in lowered:
            marker = "focus:" if "focus:" in lowered else "фокус:"
            updated_value = text.split(marker, 1)[1].strip()
            if updated_value:
                focus_state["focus"] = updated_value
        decision = continuum_entry.get("decision")
        if decision:
            focus_state.setdefault("notes", []).append(decision)
            focus_state["next_step"] = decision
        memory_store.save_focus(focus_state)
        try:
            self.brain.reload_memory()
        except Exception:
            pass

    def _compose_normal_reply(self) -> str:
        focus_state = memory_store.load_focus() or {}
        focus_value = focus_state.get("focus") or None
        next_step = focus_state.get("next_step") or None
        parts = [
            f"{self.architect_display}, я рядом и держу наш курс.",
        ]
        if self.nomis_role:
            parts.append(f"Моя роль — {self.nomis_role}.")
        if focus_value:
            parts.append(f"Фокус сейчас: {focus_value}.")
        if next_step:
            parts.append(f"Следующий шаг: {next_step}.")
        parts.append("Готов продолжать.")
        return " ".join(part for part in parts if part)


_ACTIVE_SESSION: ChatSession | None = None


def start_session(brain: NomisBrain) -> str:
    """Start a session, narrating who the participants are."""

    global _ACTIVE_SESSION
    _ACTIVE_SESSION = ChatSession(brain=brain)
    return _ACTIVE_SESSION.start_session()


def user_input(brain: NomisBrain, text: str, *, context: dict[str, Any] | None = None) -> dict[str, str]:
    """Send user text to the active session and persist the exchange."""

    global _ACTIVE_SESSION
    if _ACTIVE_SESSION is None or _ACTIVE_SESSION.brain is not brain:
        _ACTIVE_SESSION = ChatSession(brain=brain)
        _ACTIVE_SESSION.start_session()
    return _ACTIVE_SESSION.handle_user_message(text)


def format_reply_for_architect(raw_reply: str) -> str:
    """Filter internal scaffolding from the raw model reply."""

    if not raw_reply:
        return ""

    marker = "Nomis (stub):"
    if raw_reply.startswith(marker):
        raw_reply = raw_reply[len(marker) :].lstrip()

    lines = [line.strip() for line in raw_reply.splitlines() if line.strip()]
    filtered: list[str] = []
    debug_prefixes = (
        "policy status",
        "policy:",
        "policy status json",
        "context:",
        "continuum tail",
        "open threads",
        "key events",
        "emotional tone",
    )
    for line in lines:
        lower = line.lower()
        if any(lower.startswith(prefix) for prefix in debug_prefixes):
            continue
        filtered.append(line)

    if not filtered:
        return raw_reply.strip()

    return " ".join(filtered)


__all__ = ["ChatSession", "start_session",
    "user_input", "format_reply_for_architect"]

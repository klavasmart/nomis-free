"""Event bus and stimulus routing support for the Nomis organism."""

from __future__ import annotations

import json
import logging
from collections import defaultdict, deque
from collections.abc import Callable, Iterable, MutableSequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any, Optional

from .dna import DNAConfig, load_dna

_EVENT_LOG_LOCK = RLock()
_CONTINUUM_LOG_LOCK = RLock()
_LOGGER = logging.getLogger("nomis.nervous_system")


@dataclass(frozen=True)
class Event:
    """Lightweight description of what happened inside the organism."""
    type: str
    payload: dict[str, Any]
    tags: tuple[str, ...] = ()


def _ensure_event_log() -> Path:
    root = Path("storage")
    root.mkdir(parents=True, exist_ok=True)
    return root / "agent_events.jsonl"


def _ensure_continuum_log() -> Path:
    root = Path("storage")
    root.mkdir(parents=True, exist_ok=True)
    return root / "continuum_log.jsonl"


def _write_event_log(event: Event) -> None:
    payload = json.dumps(
        {
        "timestamp": datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z"),
            "type": event.type,
            "payload": event.payload,
            "tags": list(event.tags),
        },
        ensure_ascii=False,
    )
    path = _ensure_event_log()
    with _EVENT_LOG_LOCK:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(payload + "\n")


def _write_continuum_log(event_obj: dict[str, Any]) -> None:
    """
    Write a CONTRACTS v0.1 Continuum event to storage/continuum_log.jsonl.
    Strictly validates via contracts_v0_1.ContinuumEvent (Pydantic v2).
    """
    # Lazy import to avoid hard dependency during module import.
    from contracts_v0_1 import ContinuumEvent  # type: ignore

    ContinuumEvent.model_validate(event_obj)  # hard validate

    payload = json.dumps(event_obj, ensure_ascii=False)
    path = _ensure_continuum_log()
    with _CONTINUUM_LOG_LOCK:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(payload + "\n")


def _tail_jsonl(path: Path, n: int) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for ln in lines[-n:]:
        if not ln.strip():
            continue
        try:
            out.append(json.loads(ln))
        except Exception:
            continue
    return out


class NervousSystem:
    """Synchronous event dispatcher with bounded history."""

    def __init__(self, dna: DNAConfig | None = None) -> None:
        self._dna = dna or load_dna()
        self._history: deque[Event] = deque(maxlen=self._dna.nervous_system.event_buffer or 128)
        self._handlers: defaultdict[str, MutableSequence[Callable[[Event], None]]] = defaultdict(list)
        self._lock = RLock()

        for event_name in getattr(self._dna.nervous_system, "default_listeners", []) or []:
            self.register(event_name, self._noop_handler)

    @staticmethod
    def _noop_handler(event: Event) -> None:  # pragma: no cover
        return None

    def register(self, event_type: str, handler: Callable[[Event], None]) -> None:
        normalized = event_type or "*"
        with self._lock:
            if handler in self._handlers[normalized]:
                return
            self._handlers[normalized].append(handler)

    def unregister(self, event_type: str, handler: Callable[[Event], None]) -> None:
        normalized = event_type or "*"
        with self._lock:
            handlers = self._handlers.get(normalized)
            if not handlers:
                return
            try:
                handlers.remove(handler)
            except ValueError:
                return

    def emit(
        self,
        event_type: str,
        *,
        payload: dict[str, Any] | None = None,
        tags: Iterable[str] | None = None,
    ) -> Event:
        """Emit an event and synchronously invoke interested handlers."""
        event = Event(type=event_type, payload=dict(payload or {}), tags=tuple(tags or ()))

        with self._lock:
            self._history.append(event)
            handlers: list[Callable[[Event], None]] = []
            handlers.extend(self._handlers.get(event.type, []))
            handlers.extend(self._handlers.get("*", []))

        for handler in handlers:
            try:
                handler(event)
            except Exception as exc:  # pragma: no cover
                _LOGGER.debug("event handler failed", exc_info=exc)

        try:
            _write_event_log(event)
        except Exception as exc:  # pragma: no cover
            _LOGGER.debug("event log write failed", exc_info=exc)

        return event

    # ---- Continuum v0.1 channel ----
    def append_continuum(self, event_obj: dict[str, Any]) -> None:
        """
        Append a CONTRACTS v0.1 Continuum event to memory/continuum_log.jsonl.
        Does NOT emit it on internal bus (separate channel).
        """
        _write_continuum_log(event_obj)

    def continuum_tail(self, n: int = 200) -> list[dict[str, Any]]:
        path = _ensure_continuum_log()
        with _CONTINUUM_LOG_LOCK:
            return _tail_jsonl(path, n)

    def history(self) -> list[Event]:
        with self._lock:
            return list(self._history)

    def clear_history(self) -> None:
        with self._lock:
            self._history.clear()


__all__ = ["Event", "NervousSystem"]

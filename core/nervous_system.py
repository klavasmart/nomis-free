"""Event bus and stimulus routing support for the Nomis organism."""

from __future__ import annotations

import json
import logging
from collections import defaultdict, deque
from collections.abc import Callable, Iterable, MutableSequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from threading import RLock
from typing import (
    Any,
)

from .dna import DNAConfig, load_dna

_EVENT_LOG_PATH = Path("memory/events.jsonl")
_EVENT_LOG_LOCK = RLock()
_LOGGER = logging.getLogger("nomis.nervous_system")


@dataclass(frozen=True)
class Event:
    """Lightweight description of what happened inside the organism."""

    type: str
    payload: dict[str, Any]
    tags: tuple[str, ...] = ()


def _ensure_event_log() -> Path:
    root = Path("memory")
    root.mkdir(parents=True, exist_ok=True)
    return root / "events.jsonl"


def _write_event_log(event: Event) -> None:
    try:
        payload = json.dumps(
            {
                "timestamp": datetime.utcnow().isoformat(timespec="seconds") + "Z",
                "type": event.type,
                "payload": event.payload,
                "tags": list(event.tags),
            },
            ensure_ascii=False,
        )
    except Exception:
        return
    path = _ensure_event_log()
    with _EVENT_LOG_LOCK:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(payload + "\n")


class NervousSystem:
    """Synchronous event dispatcher with bounded history."""

    def __init__(self, dna: DNAConfig | None = None) -> None:
        self._dna = dna or load_dna()
        self._history: deque[Event] = deque(
            maxlen=self._dna.nervous_system.event_buffer or 128)
        self._handlers: defaultdict[str, MutableSequence[Callable[[Event], None]]] = defaultdict(
            list
        )
        self._lock = RLock()

        for event_name in self._dna.nervous_system.default_listeners:
            # Default listeners are stubs; user can replace them later.
            self.register(event_name, self._noop_handler)

    @staticmethod
    def _noop_handler(event: Event) -> None:  # pragma: no cover - trivial default hook
        return None

    def register(self, event_type: str, handler: Callable[[Event], None]) -> None:
        """Register *handler* for a particular event type."""

        normalized = event_type or "*"
        with self._lock:
            if handler in self._handlers[normalized]:
                return
            self._handlers[normalized].append(handler)

    def unregister(self, event_type: str, handler: Callable[[Event], None]) -> None:
        """Remove *handler* from the registry if present."""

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

        event = Event(type=event_type, payload=dict(
            payload or {}), tags=tuple(tags or ()))

        with self._lock:
            self._history.append(event)
            handlers: list[Callable[[Event], None]] = []
            handlers.extend(self._handlers.get(event.type, []))
            handlers.extend(self._handlers.get("*", []))

        for handler in handlers:
            try:
                handler(event)
            except Exception as exc:  # pragma: no cover - defensive; handlers shouldn't break loop
                _LOGGER.debug("event handler failed", exc_info=exc)
                continue

        try:
            _write_event_log(event)
        except Exception as exc:  # pragma: no cover - logging only
            _LOGGER.debug("event log write failed", exc_info=exc)

        return event

    def history(self) -> list[Event]:
        """Return a snapshot of the recent events."""

        with self._lock:
            return list(self._history)

    def clear_history(self) -> None:
        with self._lock:
            self._history.clear()


__all__ = ["Event", "NervousSystem"]

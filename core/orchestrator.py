from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from .architect_grain import ArchitectGrain

logger = logging.getLogger(__name__)


class Orchestrator:
    """High-level facade compatible with historical tests and utilities."""

    def __init__(self) -> None:
        self.architect = ArchitectGrain()
        self.scheduler = self.architect.scheduler
        self.memory = self.architect.memory
        self.persona = self.architect.persona

    # ------------------------------------------------------------------
    def decide_path(self, user_input: str, preferred: Optional[str] = None) -> str:
        if preferred in {"fast", "heavy"}:
            return preferred
        return self.scheduler.route(user_input, {})

    # ------------------------------------------------------------------
    def talk(self, user_input: str, path: Optional[str] = None, meta: Optional[Dict[str, Any]] = None) -> str:
        text = (user_input or "").strip()
        if not text:
            return "Я на связи. Сформулируй задачу."  # consistent fallback

        chosen_route = self.decide_path(text, preferred=path)
        meta = meta or {}

        if chosen_route == "fast" and path == "fast":
            return self._invoke_fast(text, meta)
        if chosen_route == "heavy" and path == "heavy":
            return self._invoke_heavy(text, meta)

        result = self.architect.process(text, meta=meta)
        reply = str(result.get("text") or "").strip()
        if not reply:
            reply = self.scheduler._outline_from_hits(text)
        return reply

    # ------------------------------------------------------------------
    def _invoke_fast(self, text: str, meta: Dict[str, Any]) -> str:
        self._persist("user", text, meta)
        try:
            reply = (self.scheduler.fast(text, meta) or "").strip()
        except Exception:  # pragma: no cover - defensive
            logger.exception("fast path failed; switching to outline")
            reply = ""
        if not reply:
            reply = self.scheduler._outline_from_hits(text)
        self._persist("assistant", reply, {"route": "fast"})
        return reply

    def _invoke_heavy(self, text: str, meta: Dict[str, Any]) -> str:
        self._persist("user", text, meta)
        try:
            reply = (self.scheduler.heavy(text, meta) or "").strip()
        except Exception:  # pragma: no cover - defensive
            logger.exception("heavy path failed; switching to outline")
            reply = ""
        if not reply:
            reply = self.scheduler._outline_from_hits(text)
        self._persist("assistant", reply, {"route": "heavy"})
        return reply

    def _persist(self, role: str, content: str, meta: Optional[Dict[str, Any]] = None) -> None:
        try:
            self.architect._persist_entry(role, content, meta)
        except Exception:  # pragma: no cover - persistence best-effort
            logger.debug("memory persist failed", exc_info=True)


__all__ = ["Orchestrator"]

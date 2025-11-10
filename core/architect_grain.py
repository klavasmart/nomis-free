# core/architect_grain.py
from __future__ import annotations

import logging
from collections.abc import Iterator
from typing import Any

from .config import (
    StreamingLLMResponse,
    compute_persona_checksum,
    load_persona,
    load_persona_meta,
    load_service_config,
    load_thresholds,
    validate_persona_struct,
)
from .memory_maintainer import MemoryMaintainer
from .response_scheduler import ResponseScheduler

logger = logging.getLogger(__name__)

try:  # pragma: no cover - metrics optional
    from observability.metrics_exporter import PERSONA_VERSION_INFO
except Exception:  # pragma: no cover
    PERSONA_VERSION_INFO = None


class ArchitectGrain:
    """
    Оркестратор: собирает конфиги, память, планировщик.
    Имеет два пути:
      - process(): синхронный fast|heavy (вернёт готовый текст)
      - process_rich(stream=True): отдаёт StreamingLLMResponse с .iter_text()
    """

    def __init__(self) -> None:
        self.service_cfg: dict[str, Any] = load_service_config().get(
            "service", {})
        self.thresholds: dict[str, Any] = load_thresholds()
        self.persona: dict[str, Any] = load_persona()
        self.persona_meta: dict[str, Any] = load_persona_meta()
        computed_checksum = compute_persona_checksum()
        valid, reason = validate_persona_struct(self.persona)
        meta_checksum = self.persona_meta.get("checksum")
        if valid and meta_checksum and computed_checksum and meta_checksum != computed_checksum:
            valid = False
            reason = "persona checksum mismatch"
        version = str(self.persona_meta.get("version") or "unknown")
        self.persona_check: dict[str, Any] = {
            "ok": bool(valid),
            "reason": "" if valid else reason,
            "version": version,
            "checksum": computed_checksum,
            "expected_checksum": meta_checksum,
        }
        if PERSONA_VERSION_INFO is not None:
            try:
                PERSONA_VERSION_INFO.labels(
                    version=version).set(1 if valid else 0)
            except Exception:
                pass
        if not valid:
            logger.error("persona validation failed: %s", reason)
        self.memory = MemoryMaintainer()
        self.scheduler = ResponseScheduler(
            service_cfg=self.service_cfg,
            thresholds=self.thresholds,
            memory=self.memory,
            persona=self.persona,
        )

    # ---- helpers ----------------------------------------------------------
    def _persist_entry(self, role: str, content: str, meta: dict[str, Any] | None = None) -> None:
        payload = (content or "").strip()
        if not payload:
            return
        try:
            self.memory.add_entry(role=role or "assistant",
                                  text=payload, meta=meta)
        except Exception:
            logger.exception("memory.add_entry failed")

    # ---- sync API ---------------------------------------------------------
    def process(self, text: str, *, meta: dict[str, Any] | None = None) -> dict[str, Any]:
        q = (text or "").strip()
        meta = meta or {}
        if not q:
            return {"ok": True, "route": "fast", "text": "Я на связи. Сформулируй задачу."}

        # пишем вход
        self._persist_entry("user", q, meta)

        route = self.scheduler.route(q, meta)
        try:
            if route == "fast":
                out = self.scheduler.fast(q, meta)
            else:
                out = self.scheduler.heavy(q, meta)
        except Exception:
            logger.exception("scheduler failed, falling back to heavy-outline")
            out = self.scheduler._outline_from_hits(q)

        # пишем ответ
        self._persist_entry("assistant", out, {"route": route})
        return {"ok": True, "route": route, "text": out}

    # ---- streaming API ----------------------------------------------------
    def process_rich(
        self, text: str, *, stream: bool = True, meta: dict[str, Any] | None = None
    ) -> StreamingLLMResponse:
        """
        Возвращает StreamingLLMResponse; если модель не даст ни одного чанка — вернём outline.
        """
        q = (text or "").strip()
        meta = meta or {}
        self._persist_entry("user", q, meta)

        def _iter() -> Iterator[str]:
            yielded = 0
            try:
                for chunk in self.scheduler.heavy_stream(q, meta):
                    if not chunk:
                        continue
                    yielded += 1
                    yield chunk
            except Exception:
                logger.exception("heavy_stream raised, outline fallback")
            finally:
                if yielded == 0:
                    # контент не пришёл — вернём читаемый outline
                    outline = self.scheduler._outline_from_hits(q)
                    yield outline

        return StreamingLLMResponse(_iter)

    def persona_status(self) -> dict[str, Any]:
        return dict(self.persona_check)

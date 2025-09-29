# core/architect_grain.py
from __future__ import annotations
from typing import Any, Dict, Iterator, Optional
import logging
import time

from .config import load_service_config, load_thresholds, load_persona, StreamingLLMResponse
from .memory_maintainer import MemoryMaintainer
from .response_scheduler import ResponseScheduler

logger = logging.getLogger(__name__)


class ArchitectGrain:
    """
    Оркестратор: собирает конфиги, память, планировщик.
    Имеет два пути:
      - process(): синхронный fast|heavy (вернёт готовый текст)
      - process_rich(stream=True): отдаёт StreamingLLMResponse с .iter_text()
    """
    def __init__(self) -> None:
        self.service_cfg: Dict[str, Any] = load_service_config().get("service", {})
        self.thresholds: Dict[str, Any] = load_thresholds()
        self.persona: Dict[str, Any] = load_persona()
        self.memory = MemoryMaintainer()
        self.scheduler = ResponseScheduler(
            service_cfg=self.service_cfg,
            thresholds=self.thresholds,
            memory=self.memory,
            persona=self.persona,
        )

    # ---- helpers ----------------------------------------------------------
    def _persist_entry(self, role: str, content: str, meta: Optional[Dict[str, Any]] = None) -> None:
        try:
            self.memory.add_entry({"type": role, "content": content, "metadata": meta or {}, "created_at": int(time.time())})
        except Exception:
            logger.exception("memory.add_entry failed")

    # ---- sync API ---------------------------------------------------------
    def process(self, text: str, *, meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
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
    def process_rich(self, text: str, *, stream: bool = True, meta: Optional[Dict[str, Any]] = None) -> StreamingLLMResponse:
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

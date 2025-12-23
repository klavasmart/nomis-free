from __future__ import annotations

import concurrent.futures
import logging
import os
import re
import time
from collections.abc import Iterator
from typing import Any
import copy

from .deepecho import build_system_prompt, compose_messages
from .model_adapter import ModelAdapter
from .summarizer import top_sentences
from core.response_config import ResponseRoutingConfig

try:  # pragma: no cover - optional metrics
    from observability.metrics_exporter import OUTLINE_FALLBACKS
except Exception:  # pragma: no cover
    OUTLINE_FALLBACKS = None

logger = logging.getLogger(__name__)


class MemoryLike:
    def search(self, q: str, top_k: int = 4): ...
    def recent(self, n: int): ...


def _is_echo(reply: str, query: str) -> bool:
    r = (reply or "").strip().lower()
    q = (query or "").strip().lower()
    if not r or not q:
        return False
    if r == q or r.startswith(q) or r.endswith(q):
        return True
    reply_tokens = re.findall(r"\w+", r)
    query_tokens = re.findall(r"\w+", q)
    if not reply_tokens or not query_tokens:
        return False
    inter = len(set(reply_tokens) & set(query_tokens))
    return inter >= 0.8 * max(1, min(len(reply_tokens), len(query_tokens)))


def _phrasebook(query: str) -> str | None:
    t = (query or "").strip().lower()
    if not t:
        return None
    greetings = {"привет", "здравствуй", "добрый день",
        "добрый вечер", "hello", "hi", "хай", "йо"}
    if any(t.startswith(g) for g in greetings):
        return "Привет! Рад продолжить. Расскажи, что хочешь обсудить или какой файл посмотреть."
    return None


class ResponseScheduler:
    @staticmethod
    def _coerce_positive_int(value: Any, default: int) -> int:
        try:
            candidate = int(value)
        except (TypeError, ValueError):
            return default
        return candidate if candidate > 0 else default

    def __init__(
        self,
        service_cfg: dict[str, Any],
        thresholds: dict[str, Any],
        memory: MemoryLike,
        *,
        persona: dict[str, Any] | None = None,
        routing_config: ResponseRoutingConfig | None = None,
    ) -> None:
        self.service_cfg = service_cfg or {}
        self.thresholds = thresholds or {}
        self.memory = memory
        self.persona = persona or {}
        self.routing_config = routing_config
        llm_cfg = self.service_cfg or {}
        llm_url = llm_cfg.get("llm_url") or os.getenv("LLM_URL")
        model_name = llm_cfg.get("model_name") or os.getenv("NOMIS_MODEL")
        self.model = ModelAdapter(llm_url, model=model_name)

        if routing_config:
            self.fast_max = int(routing_config.fast_path_max_chars)
            hw = routing_config.heavy_keywords or []
        else:
            self.fast_max = int(self.thresholds.get("fast_path_max_chars", 64))
            hw = self.thresholds.get("heavy_keywords") or [
                "план",
                "архитектур",
                "архитектура",
                "пайплайн",
                "pipeline",
                "rag",
                "метрик",
                "метрики",
                "metrics",
                "проект",
            ]
        self.heavy_keywords = [str(x).lower() for x in hw]
        self.top_k = int(self.thresholds.get("search_top_k", 4))
        self.max_recent = int(self.thresholds.get("max_context_items", 4))
        self.rag_chars = int(self.thresholds.get("rag_context_chars", 2000))
        self.max_hit_chars = int(self.thresholds.get("max_hit_chars", 400))
        if routing_config:
            self.detail_tokens = copy.deepcopy(routing_config.detail_tokens)
        else:
            self.detail_tokens = {
                "brief": {"fast": 140, "heavy": 360},
                "auto": {"fast": 180, "heavy": 768},
                "deep": {"fast": 220, "heavy": 1150},
            }
        self.detail_instructions = {
            "brief": "Отвечай кратко (2–3 предложения) и только по сути запроса.",
            "deep": (
                "Ответ должен быть развёрнутым: структурируй текст (списки, подпункты), "
                "раскрывай причины, риски и шаги."
            ),
        }

        heavy_cfg = thresholds.get("heavy") if isinstance(
            thresholds, dict) else None
        fallback_cfg = thresholds.get("fallback") if isinstance(
            thresholds, dict) else None
        heavy_timeout_default = self._coerce_positive_int(
            (thresholds or {}).get("heavy_timeout_ms") if isinstance(
                thresholds, dict) else None,
            30000,
        )
        if isinstance(heavy_cfg, dict):
            heavy_timeout_default = self._coerce_positive_int(
                heavy_cfg.get("timeout_ms"), heavy_timeout_default
            )
        self.heavy_max_ms = self._coerce_positive_int(
            os.getenv("HEAVY_MAX_MS"),
            heavy_timeout_default,
        )

        fallback_timeout_default = self._coerce_positive_int(
            (thresholds or {}).get("fallback_timeout_ms") if isinstance(
                thresholds, dict) else None,
            min(self.heavy_max_ms, 25000),
        )
        if isinstance(fallback_cfg, dict):
            fallback_timeout_default = self._coerce_positive_int(
                fallback_cfg.get("timeout_ms"),
                fallback_timeout_default,
            )
        self.heavy_outline_deadline_ms = min(
            self.heavy_max_ms,
            self._coerce_positive_int(
                os.getenv("HEAVY_OUTLINE_DEADLINE_MS"), fallback_timeout_default
            ),
        )
        if self.heavy_outline_deadline_ms <= 0:
            self.heavy_outline_deadline_ms = min(
                self.heavy_max_ms, fallback_timeout_default or 20000
            )

    def route(self, text: str, meta: dict[str, Any]) -> str:
        t = (text or "").strip()
        if not t:
            return "fast"
        tl = t.lower()
        if any(keyword in tl for keyword in self.heavy_keywords):
            return "heavy"
        if len(t) <= max(0, self.fast_max):
            return "fast"
        return "heavy"

    def _resolve_answer_detail(self, meta: dict[str, Any] | None) -> str:
        if not isinstance(meta, dict):
            return "auto"
        raw = str(meta.get("detail") or "auto").strip().lower()
        if raw not in self.detail_tokens:
            return "auto"
        return raw

        if routing_config:
            self._forced_heavy_delay = max(0, int(routing_config.forced_heavy_delay_ms))
        else:
            self._forced_heavy_delay = self._coerce_positive_int(
                os.getenv("NOMIS_FORCE_HEAVY_DELAY_MS"),
                0,
            )

    def _forced_heavy_delay_ms(self) -> int:
        return self._forced_heavy_delay

    @staticmethod
    def _chunk_for_stream(text: str, limit: int = 256) -> list[str]:
        stripped = (text or "").strip()
        if not stripped:
            return []
        parts = stripped.split()
        if not parts:
            return [stripped]
        chunks: list[str] = []
        current: list[str] = []
        current_len = 0
        for word in parts:
            word_len = len(word)
            if current and current_len + word_len + 1 > limit:
                chunks.append(" ".join(current))
                current = [word]
                current_len = word_len
            else:
                current.append(word)
                current_len += word_len + (1 if current_len else 0)
        if current:
            chunks.append(" ".join(current))
        return chunks

    @staticmethod
    def _record_outline_fallback(reason: str) -> None:
        if OUTLINE_FALLBACKS is None:
            return
        try:
            OUTLINE_FALLBACKS.labels(reason=reason).inc()
        except Exception:  # pragma: no cover - metrics optional
            pass

    def _build_context_lines(self, query: str) -> list[str]:
        lines: list[str] = []
        hits = self.memory.search(query, top_k=max(1, self.top_k)) or []
        if hits:
            lines.append("Memory hits:")
            for i, hit in enumerate(hits, 1):
                txt = (lambda _x: (_x if isinstance(_x, str) else (_x.get("text") or "")))(hit)[
                    : self.max_hit_chars
                ]
                meta = hit.get("meta", {}) if isinstance(hit, dict) else {}
                src = meta.get("filename") or meta.get("source") or "memory"
                idx = meta.get("index")
                sha = meta.get("doc_sha")
                index_suffix = f"#{idx}" if idx is not None else ""
                sha_suffix = f"@{sha}" if sha else ""
                cite = f"[src: {src}{index_suffix}{sha_suffix}]"
                lines.append(f"{i}) {txt} {cite}")
        recent = self.memory.recent(max(0, self.max_recent)) or []
        if recent:
            lines.append("Recent:")
            for entry in recent:
                if isinstance(entry, dict):
                    snippet = (entry.get("content")
                               or entry.get("text") or "")[:240]
                else:
                    snippet = (getattr(entry, "text", "") or "")[:240]
                snippet = (snippet or "").strip()
                if snippet and snippet.lower() != (query or "").strip().lower():
                    lines.append(f"— {snippet}")
        return lines

    def _messages_for_llm(
        self, query: str, *, persona_detail: str, answer_detail: str
    ) -> list[dict[str, str]]:
        sys_prompt = (
            build_system_prompt(
                self.persona, detail="high" if persona_detail == "high" else "auto"
            )
            + " Не повторяй вопрос пользователя дословно. Если запрос слишком общий — задай "
            "1 уточняющий вопрос."
            + " Правила вывода: не пиши служебные теги ([INST],[USER],<<HUMAN>>, <s> и т.п.); "
            "термин RAG трактуй как Retrieval-Augmented Generation (по-русски: "
            "«поиск-обогащение-генерация»); пиши на языке пользователя."
        )
        instruction = self.detail_instructions.get(answer_detail)
        if instruction:
            sys_prompt += " " + instruction
        ctx = self._build_context_lines(query)
        return compose_messages(query, system_prompt=sys_prompt, context_lines=ctx)

    def _outline_from_hits(self, query: str) -> str:
        hits = self.memory.search(query, top_k=max(1, self.top_k)) or []
        corpus = []
        sources: list[str] = []
        for hit in hits:
            text = hit if isinstance(hit, str) else hit.get("text") or ""
            if not text:
                continue
            corpus.append(text[: self.max_hit_chars])
            if isinstance(hit, dict):
                meta = hit.get("meta") or {}
                src = meta.get("source") or meta.get("filename")
                if src and src not in sources:
                    sources.append(str(src))
        summary = " ".join(top_sentences("\n".join(corpus),
                           max_sentences=5)) if corpus else ""
        if not summary:
            return (
                "Пока не нахожу подходящих фрагментов в памяти."
                " Попробуй уточнить запрос или поделиться дополнительными деталями — "
                "подниму контекст и продолжу."
            )
        narrative = [
            f"Запрос: {query}" if query else "",
            "По памяти всплывает следующее:",
            summary,
        ]
        if sources:
            narrative.append("Источники: " + ", ".join(sources[:5]))
        narrative.append(
            "Если нужно подробнее или в другом ракурсе — скажи, расширю ответ по контексту."
        )
        return " \n".join(part for part in narrative if part)

    def outline_fallback(self, text: str, reason: str = "") -> str:
        query = (text or "").strip()
        ctx = self._outline_from_hits(query)
        blocks: list[str] = []
        if reason:
            blocks.append(f"⚠️ fallback (причина: {reason})")
        blocks.append(
            "Цели:\n- "
            + "\n- ".join(
                [
                    f"Уточнить входные данные для: {query[:80]}…"
                    if query
                    else "Сформулировать уточнённый запрос",
                    "Определить источники знаний (RAG/БД/документация)",
                    "Зафиксировать ограничения (latency, budget, privacy)",
                ]
            )
        )
        blocks.append(
            "Шаги:\n- "
            + "\n- ".join(
                [
                    "Собрать запрос/бриф",
                    "Поднять RAG-контекст",
                    "Сгенерировать ответ",
                    "Проверить (рефлексия/анти-эхо)",
                    "Записать сводку в память",
                ]
            )
        )
        if ctx:
            blocks.append("Контекст памяти:\n" + ctx)
        blocks.append(
            "Риски:\n- "
            + "\n- ".join(
                [
                    "Неполные или устаревшие данные RAG",
                    "Перегрузка контекста и деградация качества",
                    "Таймаут или недоступность LLM",
                ]
            )
        )
        blocks.append(
            "Метрики:\n- "
            + "\n- ".join(
                [
                    "latency (p95)",
                    "доля ответов без эха",
                    "точность/релевантность по эталонам",
                ]
            )
        )
        outline = "\n\n".join(blocks)
        return self._sanitize_instruction_artifacts(self._ensure_identity(outline))

    def fast(self, text: str, meta: dict[str, Any]) -> str:
        t = (text or "").strip()
        if not t:
            return "Я здесь. Чем помочь?"
        phrase_reply = _phrasebook(t)
        if phrase_reply:
            return phrase_reply
        detail_mode = self._resolve_answer_detail(meta)
        profile = self.detail_tokens.get(
            detail_mode, self.detail_tokens["auto"])
        fast_tokens = profile["fast"]
        msgs = self._messages_for_llm(
            t, persona_detail="auto", answer_detail=detail_mode)
        out = ""
        if self.model.available():
            out = (self.model.generate(msgs, temperature=0.3,
                   max_tokens=fast_tokens) or "").strip()
            if _is_echo(out, t):
                anti_echo_msgs = self._messages_for_llm(
                    "Ответь по делу на предыдущий запрос, не повторяя его текст.",
                    persona_detail="auto",
                    answer_detail=detail_mode,
                )
                retry = (
                    self.model.generate(
                        anti_echo_msgs, temperature=0.2, max_tokens=fast_tokens)
                    or ""
                ).strip()
                if retry and not _is_echo(retry, t):
                    out = retry
        out = self._sanitize_instruction_artifacts(self._ensure_identity(out))
        if not out:
            out = "Я на связи. Сформулируй задачу или приведи пример, и я предложу конкретные шаги."
        return out

    def heavy_with_meta(self, text: str, meta: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        query = (text or "").strip()
        detail_mode = self._resolve_answer_detail(meta)
        profile = self.detail_tokens.get(
            detail_mode, self.detail_tokens["auto"])
        heavy_tokens = profile["heavy"]
        meta_out: dict[str, Any] = {"route": "heavy"}
        start = time.perf_counter()
        forced_delay_ms = self._forced_heavy_delay_ms()
        reason: str | None = None

        def _invoke() -> str:
            if not self.model.available():
                raise RuntimeError("model_unavailable")
            msgs = self._messages_for_llm(
                query, persona_detail="high", answer_detail=detail_mode)
            candidate = (
                self.model.generate(msgs, temperature=0.35,
                                    max_tokens=heavy_tokens) or ""
            ).strip()
            if forced_delay_ms:
                time.sleep(forced_delay_ms / 1000.0)
            return candidate

        candidate = ""
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(_invoke)
                timeout_sec = max(self.heavy_outline_deadline_ms, 1) / 1000.0
                try:
                    candidate = future.result(timeout=timeout_sec)
                except concurrent.futures.TimeoutError:
                    reason = "timeout"
                    future.cancel()
        except RuntimeError:
            reason = reason or "unavailable"
        except Exception:
            reason = reason or "exception"

        duration_ms = int((time.perf_counter() - start) * 1000)
        meta_out["took_ms"] = duration_ms

        if not reason and duration_ms > self.heavy_max_ms:
            reason = "slow"

        candidate = (candidate or "").strip() if not reason else ""
        if not reason:
            if not candidate:
                reason = "empty"
            elif _is_echo(candidate, query):
                reason = "echo"

        if reason:
            meta_out["fallback"] = "outline"
            meta_out["reason"] = reason
            self._record_outline_fallback(reason)
            return self.outline_fallback(query, reason=reason), meta_out

        sanitized = self._sanitize_instruction_artifacts(
            self._ensure_identity(candidate))
        if not sanitized:
            meta_out["fallback"] = "outline"
            meta_out["reason"] = "blank"
            self._record_outline_fallback("blank")
            return self.outline_fallback(query, reason="blank"), meta_out

        return sanitized, meta_out

    def heavy(self, text: str, meta: dict[str, Any]) -> str:
        reply, _ = self.heavy_with_meta(text, meta)
        return reply

    def heavy_stream_with_meta(
        self, text: str, meta: dict[str, Any]
    ) -> tuple[Iterator[str], dict[str, Any]]:
        reply, meta_out = self.heavy_with_meta(text, meta)
        chunks = self._chunk_for_stream(reply)

        def generator() -> Iterator[str]:
            yield from chunks or [reply]

        return generator(), meta_out

    def heavy_stream(self, text: str, meta: dict[str, Any]) -> Iterator[str]:
        stream, _ = self.heavy_stream_with_meta(text, meta)
        return stream

    def ensure_identity_public(self, text: str) -> str:
        """Expose identity normalization for external callers."""
        return self._ensure_identity(text)

    def _ensure_identity(self, text: str) -> str:
        if not text:
            return text
        lowered = text.lower()
        if "rag" not in lowered:
            return text
        triggers = (
            r"my\s+name\s+is\s+rag",
            r"i\s*am\s*rag",
            r"i['’]?m\s*rag",
            r"я\s*[-–—=]?\s*(?:это|есть)?\s*rag",
            r"меня\s+зовут\s+rag",
            r"мо[её]\s+имя\s+rag",
        )
        if not any(re.search(pattern, lowered) for pattern in triggers):
            # Generic mention of RAG – swap acronym but leave other words intact
            return re.sub(r"(?i)\brag\b", "Nomis", text)
        prefix = (
            "Я Nomis — локальная сущность памяти и смыслов этого репозитория."
            " Отвечаю на русском и опираюсь на свитки и контекст проекта."
        )
        cleaned = text
        for pattern in (
            r"(?i)my\s+name\s+is\s+rag[^.!?]*[.!?]?",
            r"(?i)i\s*am\s*rag[^.!?]*[.!?]?",
            r"(?i)i['’]?m\s*rag[^.!?]*[.!?]?",
            r"(?i)я\s*[-–—=]?\s*(?:это|есть)?\s*rag[^.!?]*[.!?]?",
            r"(?i)меня\s+зовут\s+rag[^.!?]*[.!?]?",
            r"(?i)мо[её]\s+имя\s+rag[^.!?]*[.!?]?",
        ):
            cleaned = re.sub(pattern, "", cleaned)
        cleaned = re.sub(r"(?i)\brag\b", "Nomis", cleaned).strip()
        if cleaned:
            if cleaned.startswith(prefix):
                return cleaned
            return f"{prefix} {cleaned}".strip()
        return prefix

    def _sanitize_instruction_artifacts(self, text: str) -> str:
        if not text:
            return text
        stripped = text.strip()
        lower = stripped.lower()
        instruction_tokens = (
            "ответь по делу",
            "answer the previous question",
            "respond directly",
            "please answer the previous",
        )
        if any(token in lower for token in instruction_tokens):
            return (
                "Я Nomis — локальный архитектурный ассистент этого репозитория."
                " Расскажи, что нужно сделать или про кого уточнить — опираюсь на память проекта."
            )
        return stripped

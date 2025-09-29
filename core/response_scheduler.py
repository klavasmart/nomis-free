from __future__ import annotations

from typing import Any, Dict, Iterator, List, Optional
import logging
import re

from .model_adapter import ModelAdapter
from .summarizer import top_sentences
from .deepecho import build_system_prompt, compose_messages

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

def _phrasebook(query: str) -> Optional[str]:
    t = (query or "").strip().lower()
    pings = ["пинг", "ping", "проверка связи", "ты тут", "на связи", "алло", "ау"]
    greets = ["привет", "здаров", "добрый день", "привет!", "хай", "йо"]
    if any(w in t for w in pings):
        return "На связи ✓ Что делаем в первую очередь?"
    if any(t.startswith(g) for g in greets):
        return "Привет! Я здесь. О какой задаче поговорим?"
    return None

class ResponseScheduler:
    def __init__(
        self,
        service_cfg: Dict[str, Any],
        thresholds: Dict[str, Any],
        memory: MemoryLike,
        *,
        persona: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.service_cfg = service_cfg or {}
        self.thresholds = thresholds or {}
        self.memory = memory
        self.persona = persona or {}
        self.model = ModelAdapter({"service": self.service_cfg})

        self.fast_max = int(self.thresholds.get("fast_path_max_chars", 64))
        hw = self.thresholds.get("heavy_keywords") or [
            "план","архитектур","архитектура","пайплайн","pipeline","rag","метрик","метрики","metrics","проект",
        ]
        self.heavy_keywords = [str(x).lower() for x in hw]
        self.top_k = int(self.thresholds.get("search_top_k", 4))
        self.max_recent = int(self.thresholds.get("max_context_items", 4))
        self.rag_chars = int(self.thresholds.get("rag_context_chars", 2000))
        self.max_hit_chars = int(self.thresholds.get("max_hit_chars", 400))

    def route(self, text: str, meta: Dict[str, Any]) -> str:
        t = (text or "").strip()
        if not t:
            return "fast"
        tl = t.lower()
        if any(keyword in tl for keyword in self.heavy_keywords):
            return "heavy"
        if len(t) <= max(0, self.fast_max):
            return "fast"
        return "heavy"

    def _build_context_lines(self, query: str) -> List[str]:
        lines: List[str] = []
        hits = self.memory.search(query, top_k=max(1, self.top_k)) or []
        if hits:
            lines.append("Memory hits:")
            for i, hit in enumerate(hits, 1):
                txt = (lambda _x: (_x if isinstance(_x, str) else (_x.get("text") or "")))(hit)[: self.max_hit_chars]
                meta = hit.get("meta", {}) if isinstance(hit, dict) else {}
                src = meta.get("filename") or meta.get("source") or "memory"
                idx = meta.get("index")
                sha = meta.get("doc_sha")
                cite = f"[src: {src}{'#'+str(idx) if idx is not None else ''}{'@'+sha if sha else ''}]"
                lines.append(f"{i}) {txt} {cite}")
        recent = self.memory.recent(max(0, self.max_recent)) or []
        if recent:
            lines.append("Recent:")
            for entry in recent:
                if isinstance(entry, dict):
                    snippet = (entry.get("content") or entry.get("text") or "")[:240]
                else:
                    snippet = (getattr(entry, "text", "") or "")[:240]
                snippet = (snippet or "").strip()
                if snippet and snippet.lower() != (query or "").strip().lower():
                    lines.append(f"— {snippet}")
        return lines

    def _messages_for_llm(self, query: str, *, detail: str) -> List[Dict[str, str]]:
        sys_prompt = (
            build_system_prompt(self.persona, detail="high" if detail == "high" else "auto")
            + " Не повторяй вопрос пользователя дословно. Если запрос слишком общий — задай 1 уточняющий вопрос."
            + " Правила вывода: не пиши служебные теги ([INST],[USER],<<HUMAN>>, <s> и т.п.); термин RAG трактуй как Retrieval-Augmented Generation (по-русски: «поиск-обогащение-генерация»); пиши на языке пользователя."
        )
        ctx = self._build_context_lines(query)
        return compose_messages(query, system_prompt=sys_prompt, context_lines=ctx)

    def _outline_from_hits(self, query: str) -> str:
        hits = self.memory.search(query, top_k=max(1, self.top_k)) or []
        corpus = [(lambda _x: (_x if isinstance(_x, str) else (_x.get("text") or "")))(h)[: self.max_hit_chars] for h in hits]
        summary = " ".join(top_sentences("\n".join(corpus), max_sentences=6)) if corpus else ""
        parts: List[str] = []
        parts.append(f"Цель: {query}")
        parts.append("Входы: пользовательский запрос, релевантные хиты памяти, последние сообщения.")
        parts.append("Пайплайн: интерфейс → планировщик → контекст → модель → рефлексия → запись в память.")
        if summary:
            parts.append(f"RAG-контекст (кратко): {summary}")
        parts.append("Метрики: latency_fast/heavy, recall@k, persona_match, hallucination_rate.")
        parts.append("Риски: эхо-ответ, перегруз контекста, рассинхронизация индексов.")
        parts.append("Next: проверить heavy на 2–3 реальных кейсах и зафиксировать метрики.")
        return "\n".join(f"- {p}" for p in parts)

    def fast(self, text: str, meta: Dict[str, Any]) -> str:
        t = (text or "").strip()
        if not t:
            return "Я здесь. Чем помочь?"
        phrase_reply = _phrasebook(t)
        if phrase_reply:
            return phrase_reply
        msgs = self._messages_for_llm(t, detail="auto")
        out = ""
        if self.model.available():
            out = (self.model.generate(msgs, temperature=0.3, max_tokens=160) or "").strip()
            if _is_echo(out, t):
                anti_echo_msgs = self._messages_for_llm(
                    "Ответь коротко и по делу на предыдущий запрос, не повторяя его текст.", detail="auto",
                )
                retry = (self.model.generate(anti_echo_msgs, temperature=0.2, max_tokens=160) or "").strip()
                if retry and not _is_echo(retry, t):
                    out = retry
        if not out:
            out = "Я на связи. Сформулируй задачу или приведи пример, и я предложу конкретные шаги."
        return out

    def heavy(self, text: str, meta: Dict[str, Any]) -> str:
        query = (text or "").strip()
        try:
            if self.model.available():
                msgs = self._messages_for_llm(query, detail="high")
                candidate = (self.model.generate(msgs, temperature=0.35, max_tokens=768) or "").strip()
                if candidate and not _is_echo(candidate, query):
                    return candidate
        except Exception:
            pass

        hits = self.memory.search(query, top_k=max(1, self.top_k)) or []
        snippets: List[str] = []
        seen: set[str] = set()
        for hit in hits:
            snippet = (lambda _x: (_x if isinstance(_x, str) else (_x.get("text") or "")))(hit)[: self.max_hit_chars].strip()
            if not snippet:
                continue
            low = snippet.lower()
            if low == query.lower():
                continue
            if low in seen:
                continue
            seen.add(low)
            snippets.append(snippet)

        ctx = " | ".join(snippets)
        if self.rag_chars and len(ctx) > max(0, self.rag_chars):
            ctx = ctx[: self.rag_chars] + "…"

        bullets = [
            f"- Цель: {query}" if query else "- Цель: не указана",
            "- Входы: пользовательский запрос, релевантные хиты памяти, последние сообщения.",
        ]
        if ctx:
            bullets.append(f"- RAG-контекст (кратко): {ctx}")
        bullets.extend(
            [
                "- Пайплайн: интерфейс → планировщик → контекст → модель → рефлексия → запись в память.",
                "- Метрики: latency_fast/heavy, recall@k, persona_match, hallucination_rate.",
                "- Риски: эхо-ответ, перегруз контекста, рассинхронизация индексов.",
                "- Next: проверить heavy на 2–3 реальных кейсах и зафиксировать метрики.",
            ]
        )
        return "\n".join(bullets)

    def heavy_stream(self, text: str, meta: Dict[str, Any]) -> Iterator[str]:
        query = (text or "").strip()
        msgs = self._messages_for_llm(query, detail="high")
        logger.debug("scheduler heavy_stream start", extra={"query_preview": query[:120], "meta": meta})
        upstream = self.model.stream(msgs, temperature=0.35, max_tokens=768)

        def generator() -> Iterator[str]:
            chunk_count = 0
            try:
                for chunk in upstream:
                    if chunk is None:
                        continue
                    chunk_count += 1
                    yield chunk
                if chunk_count == 0:
                    logger.debug("scheduler heavy_stream empty", extra={"query_preview": query[:120]})
            finally:
                logger.debug("scheduler heavy_stream end", extra={"query_preview": query[:120], "chunks": chunk_count})
        return generator()

# ---- injected safe fallback (idempotent) ------------------------------------
try:
    # Добавляем метод только если его нет у класса
    _RS = ResponseScheduler  # class is defined above
    if not hasattr(_RS, "outline_fallback"):
        def outline_fallback(self, text: str, reason: str = "") -> str:
            """Лёгкий локальный план на случай сбоя heavy-пути/таймаута.
            Возвращает краткий конспект: цели, шаги, риски, метрики.
            Никаких внешних вызовов, только синтез локально.
            """
            goals = [
                f"Уточнить входные данные для: {text[:80]}…",
                "Определить источники знаний (RAG/БД/документация)",
                "Зафиксировать ограничения (latency, budget, privacy)"
            ]
            steps = [
                "Сформировать бриф/запрос",
                "Собрать RAG-контекст",
                "Запустить генерацию",
                "Проверить (рефлексия/анти-эхо)",
                "Записать вывод в память"
            ]
            risks = [
                "Неполные/устаревшие данные RAG",
                "Чрезмерный контекст → деградация качества",
                "Нестабильный LLM-эндпоинт/таймаут"
            ]
            metrics = [
                "Время ответа (p95)",
                "Доля ответов без эха",
                "Точность/релевантность по эталонам"
            ]
            blocks = []
            if reason:
                blocks.append(f"⚠️ fallback (причина: {reason})")
            blocks.append("Цели:\n- " + "\n- ".join(goals))
            blocks.append("Шаги:\n- " + "\n- ".join(steps))
            blocks.append("Риски:\n- " + "\n- ".join(risks))
            blocks.append("Метрики:\n- " + "\n- ".join(metrics))
            return "\n\n".join(blocks)

        _RS.outline_fallback = outline_fallback
except Exception:
    # Не мешаем загрузке даже если структура класса другая
    pass
# -----------------------------------------------------------------------------

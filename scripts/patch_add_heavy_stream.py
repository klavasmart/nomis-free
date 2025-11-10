import pathlib
import textwrap

p = pathlib.Path("core/response_scheduler.py")
s = p.read_text(encoding="utf-8")

needs_stream = "def heavy_stream(" not in s
needs_outline = "_outline_from_hits(" not in s

patch = ""

if needs_outline:
    patch += textwrap.dedent("""
    # --- injected helper for outline fallback (safe) ---
    def _rs_outline_from_hits(self, query: str):
        # собираем краткий план + подсказку, используя только хиты памяти
        lines = [f"- Цель: {query or 'Ответ'}",
                 "- Входы: пользовательский запрос, релевантные хиты памяти, последние сообщения.",
                 "- Пайплайн: интерфейс → планировщик → контекст → модель → рефлексия → запись в память."]
        try:
            hits = (self.memory.search(query, top_k=max(1, getattr(self, 'top_k', 4))) or [])
        except Exception:
            hits = []
        if hits:
            # короткая выжимка по хитам
            import re
            buf = []
            for h in hits:
                t = (h.get("text") or "")[: max(100, getattr(self, 'max_hit_chars', 400))]
                t = re.sub(r"\\s+", " ", t).strip()
                if t:
                    buf.append(t)
            if buf:
                ctx = " ".join(buf)[: max(200, getattr(self, 'rag_context_chars', 800))]
                lines.append(f"- RAG-контекст (кратко): {ctx}")
        lines += [
            "- Метрики: latency_fast/heavy, recall@k, persona_match, hallucination_rate.",
            "- Риски: эхо-ответ, перегруз контекста, рассинхронизация индексов.",
            "- Next: проверить heavy на 2–3 реальных кейсах и зафиксировать метрики.",
        ]
        return lines
    """)
    patch += "\nResponseScheduler._outline_from_hits = _rs_outline_from_hits\n"

if needs_stream:
    patch += textwrap.dedent("""
    # --- injected streaming method (safe) ---
    def _rs_heavy_stream(self, text: str, meta: dict):
        query = (text or "").strip()
        # пробуем стрим с бэкенда
        try:
            if self.model.available():
                msgs = self._messages_for_llm(query, detail="high")
                for piece in self.model.stream(msgs, temperature=0.35, max_tokens=768):
                    if piece:
                        yield piece
                return
        except Exception:
            pass
        # фолбэк: структурный план (без «эхо»)
        try:
            for ln in self._outline_from_hits(query):
                yield ln + "\\n"
        except Exception:
            yield (self.heavy(query, meta) or "Нет ответа")
    """)
    patch += "\nResponseScheduler.heavy_stream = _rs_heavy_stream\n"

if patch:
    s = (
        s.rstrip()
        + "\n\n# ====== MONKEY-PATCH BEGIN ======\n"
        + patch
        + "# ====== MONKEY-PATCH END ======\n"
    )
    p.write_text(s, encoding="utf-8")
    print("[ok] heavy_stream injected" if needs_stream else "[ok] outline helper injected")
else:
    print("[skip] heavy_stream already present")

import pathlib
import re
import textwrap

fp = pathlib.Path("core/response_scheduler.py")
s = fp.read_text(encoding="utf-8")

# Если наш monkey-patch уже есть — заменим только heavy_stream на outline-only
start = s.find("# ====== MONKEY-PATCH BEGIN (heavy_stream) ======")
if start != -1:
    # Заменим определение heavy_stream в монки-патче
    s = re.sub(
        r"def _rs_heavy_stream\(self, text: str, meta: dict\):[\s\S]*?(?=\n# Привязка к классу|\Z)",
        textwrap.dedent("""
        def _rs_heavy_stream(self, text: str, meta: dict):
            query = (text or "").strip()
            # только детерминированный фолбэк — одним куском
            try:
                block = self._outline_from_hits(query)
                if isinstance(block, (list, tuple)):
                    chunk = "\\n".join(block) + "\\n"
                else:
                    chunk = str(block)
                yield chunk
            except Exception:
                yield (self.heavy(query, meta) or "Нет ответа")
        """).rstrip(),
        s,
        count=1,
    )
else:
    # если вдруг маркера нет, в конец файла добавим компактную версию монки-патча
    s = s.rstrip() + textwrap.dedent("""

    # ====== MONKEY-PATCH BEGIN (heavy_stream) ======
    def _rs_outline_from_hits(self, query: str):
        lines = [f"- Цель: {query or 'Ответ'}",
                 "- Входы: пользовательский запрос, релевантные хиты памяти, последние сообщения.",
                 "- Пайплайн: интерфейс → планировщик → контекст → модель → рефлексия → запись в память."]
        try:
            hits = (self.memory.search(query, top_k=max(1, getattr(self, 'top_k', 4))) or [])
        except Exception:
            hits = []
        # Санитайзер хитов: выкинуть ping/времена и сжать пробелы
        import re
        buf = []
        for h in hits:
            t = (h.get("text") or "")[: max(100, getattr(self, 'max_hit_chars', 400))]
            t = re.sub(r"\\s+", " ", t).strip()
            # фильтры шума
            if re.search(r"\\bping\\b", t, flags=re.I): 
                continue
            if re.search(r"\\d{4}-\\d{2}-\\d{2}.*\\d{2}:\\d{2}:\\d{2}", t):
                continue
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

    def _rs_heavy_stream(self, text: str, meta: dict):
        query = (text or "").strip()
        try:
            block = self._outline_from_hits(query)
            if isinstance(block, (list, tuple)):
                chunk = "\\n".join(block) + "\\n"
            else:
                chunk = str(block)
            yield chunk
        except Exception:
            yield (self.heavy(query, meta) or "Нет ответа")

    try:
        from core.response_scheduler import ResponseScheduler
        ResponseScheduler._outline_from_hits = _rs_outline_from_hits
        ResponseScheduler.heavy_stream = _rs_heavy_stream
    except Exception:
        pass
    # ====== MONKEY-PATCH END (heavy_stream) ======
    """)

fp.write_text(s, encoding="utf-8")
print("[ok] SSE set to outline-only streaming")

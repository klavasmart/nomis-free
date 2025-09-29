import pathlib, textwrap, importlib, sys

root = pathlib.Path(__file__).resolve().parents[1]
fp   = root / "core" / "response_scheduler.py"
s    = fp.read_text(encoding="utf-8").rstrip()

patch = textwrap.dedent("""
# ====== MONKEY-PATCH BEGIN (heavy_stream) ======
def _rs_outline_from_hits(self, query: str):
    lines = [f"- Цель: {query or 'Ответ'}",
             "- Входы: пользовательский запрос, релевантные хиты памяти, последние сообщения.",
             "- Пайплайн: интерфейс → планировщик → контекст → модель → рефлексия → запись в память."]
    try:
        hits = (self.memory.search(query, top_k=max(1, getattr(self, 'top_k', 4))) or [])
    except Exception:
        hits = []
    if hits:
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

def _rs_heavy_stream(self, text: str, meta: dict):
    query = (text or "").strip()
    # стримим из LLM, если доступен
    try:
        if self.model.available():
            msgs = self._messages_for_llm(query, detail="high")
            for piece in self.model.stream(msgs, temperature=0.35, max_tokens=768):
                if piece:
                    yield piece
            return
    except Exception:
        pass
    # фолбэк: структурный план (без эхо)
    try:
        for ln in self._outline_from_hits(query):
            yield ln + "\\n"
    except Exception:
        yield (self.heavy(query, meta) or "Нет ответа")

# привязываем к классу независимо от его текущего содержимого
try:
    from core.response_scheduler import ResponseScheduler
    ResponseScheduler._outline_from_hits = _rs_outline_from_hits
    ResponseScheduler.heavy_stream = _rs_heavy_stream
except Exception:
    # если импорт не удался сейчас (например, во время тестового вызова) —
    # всё равно запишем патч в файл; при следующем импорте он применится ниже.
    pass
# ====== MONKEY-PATCH END (heavy_stream) ======
""")

if "MONKEY-PATCH BEGIN (heavy_stream)" not in s:
    s = s + "\n\n" + patch
    fp.write_text(s, encoding="utf-8")
    print("[ok] patch appended into core/response_scheduler.py")
else:
    # даже если уже есть — перезапишем хвост на всякий случай
    head = s.split("# ====== MONKEY-PATCH BEGIN (heavy_stream) ======", 1)[0].rstrip()
    s = head + "\n\n" + patch
    fp.write_text(s, encoding="utf-8")
    print("[ok] patch refreshed in core/response_scheduler.py")

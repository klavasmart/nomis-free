import pathlib
import textwrap

p = pathlib.Path("core/response_scheduler.py")
s = p.read_text(encoding="utf-8")
orig = s

start = s.find("def heavy(self, text: str, meta: Dict[str, Any]) -> str:")
end = s.find("\n    def heavy_stream(", start)  # следующий метод в файле

if start == -1 or end == -1:
    raise SystemExit(
        "[!] не удалось найти границы heavy() — проверь файл core/response_scheduler.py"
    )

new_heavy = textwrap.dedent("""
def heavy(self, text: str, meta: Dict[str, Any]) -> str:
    query = (text or "").strip()

    # 1) Попытка через LLM
    if self.model.available():
        try:
            msgs = self._messages_for_llm(query, detail="high")
            out = self.model.generate(msgs, temperature=0.35, max_tokens=768)
            if out and not _is_echo(out, query):
                return out.strip()
        except Exception:
            pass

    # Локальный helper: понятный план-оutline
    def _outline(q: str) -> str:
        return (
            "План следующего шага:\\n"
            "1) Архитектура пайплайна\\n"
            "   • Интерфейсы → Оркестратор → Scheduler → Context Composer → ModelAdapter → Reflection → Memory\\n"
            "   • Проверить health: /models/health, /core/status, /memory/health\\n"
            "2) RAG-контекст\\n"
            f"   • Поисковая выборка: top_k={self.top_k}, хитов в ответе ≈ {self.max_recent}\\n"
            f"   • Лимиты: rag_context_chars={self.rag_chars}, max_hit_chars={self.max_hit_chars}\\n"
            "   • Источники: storage/entries.jsonl + memory/* (при наличии)\\n"
            "3) Метрики и наблюдаемость\\n"
            "   • latency_fast/latency_heavy, hit_rate(retrieval), error_rate, token_usage\\n"
            "   • логи: journalctl -u nomis-web, logs/long_prompts.warn.log\\n"
            "4) Дальше\\n"
            "   • Добавь релевантные документы (/memory/append) и повтори запрос\\n"
            "   • Сузь контекст/формат, если нужен конкретный вид ответа\\n"
        )

    # 2) Ключевые слова проектирования → сразу план
    lq = query.lower()
    if any(k in lq for k in ("план","архитектур","пайплайн","pipeline","rag","метрик","metrics")):
        return _outline(query)

    # 3) Фолбэк: суммаризация ТОЛЬКО хитов (без самого запроса), с анти-эхо
    corpus = []
    try:
        for h in self.memory.search(query, top_k=max(1, self.top_k)) or []:
            corpus.append((h.get("text") or "")[: self.max_hit_chars])
    except Exception:
        pass

    if corpus:
        from .summarizer import top_sentences
        summary = top_sentences("\\n".join(corpus), max_sentences=4)
        joined = " ".join(summary).strip()
        if joined and not _is_echo(joined, query):
            return joined

    # 4) Финальный фолбэк
    return _outline(query) if query else "Чтобы дать развёрнутый ответ, уточни цель и входные данные."
""").lstrip("\n")

s = s[:start] + new_heavy + s[end:]
p.write_text(s, encoding="utf-8")
print("[ok] heavy() replaced with safe no-echo fallback")

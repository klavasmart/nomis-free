import pathlib
import re
import textwrap

p = pathlib.Path("core/response_scheduler.py")
s = p.read_text(encoding="utf-8")
orig = s

# 1) гарантируем, что _is_echo корректно определяет эхо
s = re.sub(
    r"def _is_echo\(reply: str, query: str\)[\s\S]*?^def ",
    (
        "def _is_echo(reply: str, query: str) -> bool:\n"
        "    r = (reply or '').strip().lower()\n"
        "    q = (query or '').strip().lower()\n"
        "    if not r or not q:\n"
        "        return False\n"
        "    if r == q:\n"
        "        return True\n"
        "    import re\n"
        '    rt = re.findall(r"\\w+", r)\n'
        '    qt = re.findall(r"\\w+", q)\n'
        "    if not rt or not qt:\n"
        "        return False\n"
        "    inter = len(set(rt) & set(qt))\n"
        "    return inter >= 0.8 * max(1, min(len(rt), len(qt)))\n\n"
        "def "
    ),
    s,
    flags=re.M,
)

# 2) заменяем heavy() на версию с умным фолбэком (план вместо эхо)
pattern = r"def heavy\(self, text: str, meta: Dict\[str, Any\]\) -> str:[\s\S]*?^\s*def "
replacement = textwrap.dedent(r"""
def heavy(self, text: str, meta: Dict[str, Any]) -> str:
    q = (text or "").strip()

    # --- основная попытка через LLM ---
    if self.model.available():
        try:
            msgs = self._messages_for_llm(q, detail="high")
            out = self.model.generate(msgs, temperature=0.35, max_tokens=768)
            if out and not _is_echo(out, q):
                return out.strip()
        except Exception:
            pass  # упадём в фолбэк

    # --- фолбэк: если LLM недоступен/вернул эхо, строим план ---
    lq = q.lower()
    wants_plan = any(k in lq for k in ["план", "архитектур", "пайплайн", "pipeline", "rag", "метрик", "metrics"])
    if wants_plan:
        return (
            "План следующего шага:\n"
            "1) Архитектура пайплайна\n"
            "   • Интерфейсы → Оркестратор → Scheduler → Context Composer → ModelAdapter → Reflection → Memory\n"
            "   • Проверить health: /models/health, /core/status, /memory/health\n"
            "2) RAG-контекст\n"
            f"   • Поисковая выборка: top_k={self.top_k}, хитов в ответе ≈ {self.max_recent}\n"
            f"   • Лимиты: rag_context_chars={self.rag_chars}, max_hit_chars={self.max_hit_chars}\n"
            "   • Источники: storage/entries.jsonl + memory/* (при наличии)\n"
            "3) Метрики и наблюдаемость\n"
            "   • latency_fast / latency_heavy, hit_rate(retrieval), error_rate, token_usage\n"
            "   • логи сервиса: journalctl -u nomis-web, long_prompts.warn.log (watcher)\n"
            "4) Следующие действия\n"
            "   • Добавить релевантные документы в память (/memory/append) и перепробовать запрос\n"
            "   • Прогнать smoke: ping (fast), длинный запрос (heavy) — убедиться, что нет 500\n"
            "   • При необходимости — сузить контекст, уточнить цель и ожидания ответа\n"
        )

    # --- фолбэк: краткая выжимка по найденному контексту (или вопрос, если пусто) ---
    corpus = [q] if q else []
    try:
        for h in self.memory.search(q, top_k=max(1, self.top_k)):
            corpus.append((h.get("text") or "")[: self.max_hit_chars])
    except Exception:
        pass

    from .summarizer import top_sentences
    summary = top_sentences("\n".join(corpus), max_sentences=4) if corpus else []
    if summary:
        joined = " ".join(summary).strip()
        if not _is_echo(joined, q):
            return joined
    return "Чтобы дать развёрнутый ответ, уточни цель и входные данные (что именно собрать/спроектировать)."
    
def 
""")

s2 = re.sub(pattern, replacement, s, flags=re.M)
if s2 != s:
    p.write_text(s2, encoding="utf-8")
    print("[ok] response_scheduler.heavy(): patched with no-echo fallback")
else:
    print("[i] pattern not found; no changes")

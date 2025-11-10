import pathlib
import re
import textwrap

p = pathlib.Path("core/response_scheduler.py")
s = p.read_text(encoding="utf-8")

m1 = re.search(r"\n\s*def\s+heavy\s*\(self,", s)
m2 = re.search(r"\n\s*def\s+heavy_stream\s*\(", s)
if not (m1 and m2 and m2.start() > m1.start()):
    raise SystemExit(
        "[!] не нашёл границы heavy() — откати изменения или покажи файл")

head, tail = s[: m1.start()], s[m2.start() :]

body = textwrap.dedent("""\
def heavy(self, text: str, meta: Dict[str, Any]) -> str:
    query = (text or "").strip()

    # 1) Попытка через LLM
    try:
        if self.model.available():
            msgs = self._messages_for_llm(query, detail="high")
            out = (self.model.generate(msgs, temperature=0.35, max_tokens=768) or "").strip()
            if out and not _is_echo(out, query):
                return out
    except Exception:
        pass

    # 2) Fallback: план по контексту из памяти (без повтора запроса)
    try:
        hits = self.memory.search(query, top_k=max(1, self.top_k)) or []
    except Exception:
        hits = []

    chunks = []
    for h in hits:
        try:
            chunks.append((h.get("text") or "")[: self.max_hit_chars])
        except Exception:
            pass

    if not chunks:
        return "Уточни цель и желаемый результат; добавь контекст (данные/пример) — соберу пошаговый план."

    corpus = "\\n".join(chunks)
    try:
        summary = top_sentences(corpus, max_sentences=6)
        if summary:
            return "План: " + " ".join(summary)
    except Exception:
        pass

    return corpus[:600]
""")

new = head + "\n" + textwrap.indent(body, "    ") + tail
p.write_text(new, encoding="utf-8")
print("[ok] heavy() repaired")

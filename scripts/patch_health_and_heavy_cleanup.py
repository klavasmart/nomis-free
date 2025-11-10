import pathlib
import re
import textwrap

root = pathlib.Path(__file__).resolve().parents[1]

# ---- A) interfaces/adapter_webhook.py: llm_quick_ping -> GET /v1/models (5s) ----
ap = root / "interfaces" / "adapter_webhook.py"
s = ap.read_text(encoding="utf-8")

pat = re.compile(
    r"\ndef\s+llm_quick_ping\s*\([^\)]*\):[\s\S]*?(?=\n@\w|\ndef\s+|\Z)", re.M)
new_llm = """
def llm_quick_ping(timeout=5):
    import requests
    base, _ = _load_llm_cfg()
    url = f"{base.rstrip('/')}/v1/models"
    r = requests.get(url, timeout=timeout)
    r.raise_for_status()
    return True
"""

if pat.search(s):
    s = pat.sub("\n" + new_llm + "\n", s)
else:
    # если вдруг функции нет — добавим рядом с _load_llm_cfg
    inj_at = s.find("def _load_llm_cfg")
    if inj_at != -1:
        end = s.find("\ndef ", inj_at + 1)
        if end == -1:
            end = len(s)
        s = s[:end] + "\n" + new_llm + s[end:]

ap.write_text(s, encoding="utf-8")

# ---- B) core/response_scheduler.py: heavy() -> аккуратный fallback без эхо ----
rp = root / "core" / "response_scheduler.py"
rs = rp.read_text(encoding="utf-8")

m1 = re.search(r"\n\s*def\s+heavy\s*\(self,", rs)
m2 = re.search(r"\n\s*def\s+heavy_stream\s*\(", rs)
if not (m1 and m2 and m2.start() > m1.start()):
    raise SystemExit(
        "[!] не нашёл heavy()/heavy_stream() — покажи файл core/response_scheduler.py")

head, tail = rs[: m1.start()], rs[m2.start() :]

heavy_body = textwrap.dedent("""\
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

    # 2) Fallback: соберём краткий, не-эховый outline по хитам памяти
    hits = self.memory.search(query, top_k=max(1, self.top_k)) or []
    snippets, seen = [], set()
    for h in hits:
        txt = (h.get("text") or "")[: self.max_hit_chars].strip()
        if not txt:
            continue
        low = txt.lower()
        if not query or low != query.lower():
            if low not in seen:
                seen.add(low)
                snippets.append(txt)

    ctx = " | ".join(snippets)
    if self.rag_chars and len(ctx) > max(0, self.rag_chars):
        ctx = ctx[: self.rag_chars] + "…"

    bullets = []
    bullets.append(f"- Цель: {query}" if query else "- Цель: не указана")
    bullets.append("- Входы: пользовательский запрос, релевантные хиты памяти, последние сообщения.")
    if ctx:
        bullets.append(f"- RAG-контекст (кратко): {ctx}")
    bullets.append("- Пайплайн: интерфейс → планировщик → контекст → модель → рефлексия → запись в память.")
    bullets.append("- Метрики: latency_fast/heavy, recall@k, persona_match, hallucination_rate.")
    bullets.append("- Риски: эхо-ответ, перегруз контекста, рассинхронизация индексов.")
    bullets.append("- Next: проверить heavy на 2–3 реальных кейсах и зафиксировать метрики.")

    return "\\n".join(bullets)
""")

rs_new = head + "\n" + heavy_body + "\n" + tail
rp.write_text(rs_new, encoding="utf-8")

print("[ok] patched: llm_quick_ping + heavy()")

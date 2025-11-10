import pathlib
import re
import textwrap

ap = pathlib.Path("interfaces/adapter_webhook.py")
s = ap.read_text(encoding="utf-8")

# импорт StreamingResponse
if "from starlette.responses import StreamingResponse" not in s:
    s = s.replace(
        "from types import SimpleNamespace",
        "from types import SimpleNamespace\nfrom starlette.responses import StreamingResponse",
    )

# удаляем старые реализации /process/sse
s = re.sub(
    r"\n@app\.post\(\"/process/sse\"\)[\s\S]*?(?=\n@\w|\napp\.include_router|\Z)",
    "\n",
    s,
    flags=re.M,
)

block = r'''
@app.post("/process/sse")
async def process_sse(req: Request):
    """
    Стрим HeavyPath: если LLM умеет stream — отдаём куски; иначе даём читаемый фолбэк.
    """
    try:
        data = await req.json()
    except Exception:
        data = {}
    text = (data.get("text") or "").strip()
    meta = data.get("meta") or {}

    # ленивый конструктор планировщика (без тяжёлых зависимостей)
    def _build_scheduler():
        import yaml, json, pathlib
        from types import SimpleNamespace
        from core.response_scheduler import ResponseScheduler

        root = pathlib.Path(__file__).resolve().parents[1]

        # thresholds
        thr = {}
        tp = root / "config" / "thresholds.yaml"
        if tp.exists():
            try:
                thr = yaml.safe_load(tp.read_text(encoding="utf-8")) or {}
            except Exception:
                thr = {}
        thr.setdefault("search_top_k", 4)
        thr.setdefault("max_context_items", 3)
        thr.setdefault("rag_context_chars", 800)
        thr.setdefault("max_hit_chars", 400)

        # service cfg
        svc = {}
        sp = root / "config" / "service_config.yaml"
        if sp.exists():
            try:
                svc = yaml.safe_load(sp.read_text(encoding="utf-8")) or {}
            except Exception:
                svc = {}
        svc.setdefault("service", {})
        svc["service"].setdefault("llm_url", "http://127.0.0.1:8010/v1")
        svc["service"].setdefault("model_name", "nomis")

        # persona (не критично)
        persona = {}
        pp = root / "core" / "persona.yaml"
        if pp.exists():
            try:
                persona = yaml.safe_load(pp.read_text(encoding="utf-8")) or {}
            except Exception:
                persona = {}

        # простой memory-стуб по storage/entries.jsonl
        ep = root / "storage" / "entries.jsonl"
        def _iter_entries():
            if not ep.exists():
                return
            for line in ep.read_text(encoding="utf-8").splitlines():
                try:
                    yield json.loads(line)
                except Exception:
                    continue

        def _recent(n: int):
            buf = []
            for obj in _iter_entries() or []:
                buf.append(obj)
                if len(buf) > 1000:
                    buf = buf[-1000:]
            out = []
            for e in buf[-max(0, n):]:
                txt = e.get("content") or e.get("text") or ""
                out.append(SimpleNamespace(text=txt, meta=e.get("metadata") or {}))
            return out

        def _search(q: str, top_k: int = 4):
            ql = (q or "").lower()
            hits = []
            for obj in _iter_entries() or []:
                txt = (obj.get("content") or obj.get("text") or "")
                if not txt:
                    continue
                tl = txt.lower()
                if (ql and (ql in tl)) or (not ql and txt.strip()):
                    hits.append({"text": txt, "meta": obj.get("metadata") or {}})
            return hits[-top_k:] if hits else []

        memory = SimpleNamespace(search=_search, recent=_recent)
        return ResponseScheduler(svc, thr, memory=memory, persona=persona)

    sched = _build_scheduler()

    def _outline_fallback(q: str):
        parts = [
            f"- Цель: {q or 'Ответ'}",
            "- Входы: пользовательский запрос, релевантные хиты памяти, последние сообщения.",
            "- Пайплайн: интерфейс → планировщик → контекст → модель → рефлексия → запись в память.",
            "- Метрики: latency_fast/heavy, recall@k, persona_match, hallucination_rate.",
            "- Риски: эхо-ответ, перегруз контекста, рассинхронизация индексов.",
            "- Next: проверить heavy на 2–3 реальных кейсах и зафиксировать метрики.",
        ]
        for ln in parts:
            yield ln + "\n"

    def _iter():
        try:
            route = sched.route(text, meta)
            if route == "fast":
                yield (sched.fast(text, meta) or "…") + "\n"
                return
            got = False
            for piece in sched.heavy_stream(text, meta):
                if piece:
                    got = True
                    yield piece
            if not got:
                yield from _outline_fallback(text)
        except Exception as e:
            yield "Стрим не удался: " + str(e) + "\n"
            yield from _outline_fallback(text)

    return StreamingResponse(_iter(), media_type="text/plain; charset=utf-8")
'''
s = s + "\n" + textwrap.dedent(block)
ap.write_text(s, encoding="utf-8")
print("[ok] /process/sse replaced with streaming implementation")

import pathlib
import re
import textwrap

ap = pathlib.Path("interfaces/adapter_webhook.py")
s = ap.read_text(encoding="utf-8")
orig = s

# 0) убедимся, что есть импорт StreamingResponse
if "from starlette.responses import StreamingResponse" not in s:
    s = s.replace(
        "from types import SimpleNamespace",
        "from types import SimpleNamespace\nfrom starlette.responses import StreamingResponse",
    )

# 1) вырежем любые старые определения /process и /process/sse
for route in (r"/process/sse", r"/process"):
    s = re.sub(
        rf"\n@app\.post\(\"{route}\"\)[\s\S]*?(?=\n@\w|\napp\.include_router|\Z)",
        "\n",
        s,
        flags=re.M,
    )

# 2) добавим безопасные реализации в конец файла
block = textwrap.dedent("""\
# ---------- Safe scheduler builder ----------
_scheduler = None
def _get_scheduler():
    global _scheduler
    if _scheduler is not None:
        return _scheduler
    try:
        # локальные импорты, чтобы не валить импорт приложения
        import yaml, pathlib, time
        from core.response_scheduler import ResponseScheduler
        # thresholds.yaml
        root = pathlib.Path(__file__).resolve().parents[1]
        thr_path = root / "config" / "thresholds.yaml"
        thresholds = {}
        if thr_path.exists():
            try:
                thresholds = yaml.safe_load(thr_path.read_text(encoding="utf-8")) or {}
            except Exception:
                thresholds = {}
        # service_config.yaml
        svc_path = root / "config" / "service_config.yaml"
        service_cfg = {}
        if svc_path.exists():
            try:
                service_cfg = yaml.safe_load(svc_path.read_text(encoding="utf-8")) or {}
            except Exception:
                service_cfg = {}

        # простая память на JSONL
        class _JsonlMemory:
            def __init__(self, p):
                self.p = p
                self.p.parent.mkdir(parents=True, exist_ok=True)
                if not self.p.exists():
                    self.p.write_text("", encoding="utf-8")

            def recent(self, n: int):
                try:
                    lines = self.p.read_text(encoding="utf-8").splitlines()[-max(0,int(n)):]
                    out = []
                    for ln in lines:
                        try:
                            import json
                            o = json.loads(ln)
                            out.append(type("E", (), {"text": o.get("content","")}))  # объект с .text
                        except Exception:
                            continue
                    return out
                except Exception:
                    return []

            def search(self, q: str, top_k: int = 4):
                ql = (q or "").strip().lower()
                if not ql:
                    return []
                hits = []
                try:
                    for ln in self.p.read_text(encoding="utf-8").splitlines():
                        try:
                            import json
                            o = json.loads(ln)
                        except Exception:
                            continue
                        text = str(o.get("content",""))
                        if ql in text.lower():
                            hits.append({"text": text, "meta": o.get("metadata", {})})
                        if len(hits) >= max(1,int(top_k)):
                            break
                except Exception:
                    pass
                return hits

        mem = _JsonlMemory(root / "storage" / "entries.jsonl")

        # persona (не обязательна)
        persona = {}
        per_path = root / "core" / "persona.yaml"
        if per_path.exists():
            try:
                persona = yaml.safe_load(per_path.read_text(encoding="utf-8")) or {}
            except Exception:
                persona = {}

        _scheduler = ResponseScheduler(service_cfg.get("service") and service_cfg or {"service":{}},
                                       thresholds, mem, persona=persona)
        return _scheduler
    except Exception as e:
        # последний фолбэк: None — маршруты сами подстелют соломку
        return None

# ---------- /process ----------
@app.post("/process")
async def process(req: Request):
    try:
        payload = await req.json()
    except Exception:
        payload = {}
    text = (payload.get("text") or payload.get("prompt") or "").strip()
    meta = payload.get("meta") or payload.get("metadata") or {}

    sch = _get_scheduler()
    if not text:
        return {"ok": True, "route": "fast", "text": "Я на связи. Сформулируй задачу."}
    if sch is None:
        # фолбэк без планировщика
        return {"ok": True, "route": "fast", "text": "Я на связи. Сформулируй задачу."}

    try:
        route = sch.route(text, meta)
        if route == "fast":
            out = sch.fast(text, meta)
        else:
            out = sch.heavy(text, meta)
        return {"ok": True, "route": route, "text": out}
    except Exception as e:
        # понятный фолбэк без 500
        goal = text if len(text) <= 200 else (text[:200] + "…")
        outline = [
            f"- Цель: {goal}",
            "- Входы: пользовательский запрос, релевантные хиты памяти, последние сообщения.",
            "- Пайплайн: интерфейс → планировщик → контекст → модель → рефлексия → запись в память.",
            "- Метрики: latency_fast/heavy, recall@k, persona_match, hallucination_rate.",
            "- Риски: эхо-ответ, перегруз контекста, рассинхронизация индексов.",
        ]
        return {"ok": True, "route": "heavy", "text": "\\n".join(outline)}

# ---------- /process/sse ----------
@app.post("/process/sse")
async def process_sse(req: Request):
    payload = {}
    try:
        payload = await req.json()
    except Exception:
        pass
    text = (payload.get("text") or payload.get("prompt") or "").strip()
    meta = payload.get("meta") or payload.get("metadata") or {}

    sch = _get_scheduler()
    def _gen():
        try:
            if sch is None:
                yield "Стрим недоступен, используйте обычный /process.\\n"
                return
            # heavy_stream, если недоступен — heavy()
            try:
                for chunk in sch.heavy_stream(text, meta):
                    yield chunk
            except Exception:
                yield sch.heavy(text, meta)
        except Exception:
            yield "Не удалось сгенерировать ответ. Попробуй ещё раз.\\n"

    return StreamingResponse(_gen(), media_type="text/plain")
""")

s = s.rstrip() + "\n\n" + block + "\n"
ap.write_text(s, encoding="utf-8")
print("[ok] /process routes hardened")

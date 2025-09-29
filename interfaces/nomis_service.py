# interfaces/nomis_service.py
import os, uuid, time, json, re, sqlite3, asyncio
from pathlib import Path
from typing import Dict, Any, Optional, List

from fastapi import FastAPI, Request, Body
from fastapi.responses import JSONResponse, Response, StreamingResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

# ---- metrics (safe fallback) ----------------------------------------------
try:
    from observability.metrics import (
        REQUESTS, LATENCY, TOKENS, FALLBACKS, MEMORY_HITS, QUEUE_DEPTH,
        prom_response, approx_tokens,
    )
except Exception:
    from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
    def _approx_tokens(s: str) -> int: return max(1, len(s) // 4)
    REQUESTS    = Counter("nomis_requests_total", "Total requests", ["route","ok","idempotent"])
    LATENCY     = Histogram("nomis_latency_seconds", "Request latency seconds", ["route"])
    TOKENS      = Counter("nomis_tokens_total", "Approx token usage", ["type","route"])
    FALLBACKS   = Counter("nomis_fallbacks_total", "Fallback reasons", ["reason"])
    MEMORY_HITS = Counter("nomis_memory_hits_total", "RAG hits", ["engine"])
    QUEUE_DEPTH = Counter("nomis_queue_depth_dummy", "Queue depth (dummy)")
    approx_tokens = _approx_tokens
    def prom_response(): return CONTENT_TYPE_LATEST, generate_latest()

# ---- core (safe fallbacks) ------------------------------------------------
from core.memory_maintainer import MemoryMaintainer
from core.model_adapter import ModelAdapter
try:
    from core.model_adapter import ModelTimeoutError
except Exception:
    class ModelTimeoutError(TimeoutError): ...

try:
    from core.deepecho import Deepecho
except Exception:
    class Deepecho:
        def build(self, meta=None, rag=None) -> str: return ""

try:
    from core.response_scheduler import ResponseScheduler
except Exception:
    class ResponseScheduler:
        def __init__(self, **_: Any) -> None: ...
        def route(self, text, meta): return "fast" if len(text) <= 64 else "heavy"
        def outline_fallback(self, text): return (
            "🌀 Контур ответа\n"
            f"Цель: {text[:160]}\n"
            "Шаги: RAG → LLM → рефлексия → запись\n"
            "Риски: timeout/echo/no-hits\n"
            "Метрики: latency, токены, recall@k\n"
        )

try:
    from core.reflection import Reflection
except Exception:
    class Reflection:
        def clean(self, s: str) -> str: return s

# ---- Nomis prompt guard (встроенный) --------------------------------------
SYSTEM_PROMPT = (
    "Всегда отвечай на русском. Ты — Nomis, локальная оффлайн-экосистема персонального ассистента. "
    "Nomis не связан с блокчейном, криптой и dApp. "
    "RAG = Retrieval-Augmented Generation. Отвечай кратко и структурно."
)
NO_CRYPTO_RULE = "Не упоминай блокчейн/крипту/dApp без явного запроса."

def _load_authority_primers_from_sqlite(db_path: str, limit: int = 2) -> List[str]:
    if not Path(db_path).exists():
        return []
    try:
        con = sqlite3.connect(db_path)
        cur = con.cursor()
        cur.execute(
            """SELECT text FROM entries
               WHERE meta LIKE '%"authority": true%' OR meta LIKE '%"authority":true%'
               ORDER BY ts DESC LIMIT ?""",
            (limit,),
        )
        rows = cur.fetchall()
        return [r[0] for r in rows if isinstance(r[0], str) and r[0].strip()]
    except Exception:
        return []
    finally:
        try: con.close()
        except Exception: pass

def build_guarded_system_prompt(deepecho_prompt: str = "") -> str:
    primers = _load_authority_primers_from_sqlite(os.getenv("NOMIS_DB", "memory/retrieval.sqlite"), limit=2)
    parts = [SYSTEM_PROMPT]
    if primers:
        parts += ["\nПРАЙМЕР:", "\n\n".join(primers).strip()]
    if deepecho_prompt:
        parts += ["\n\nDEEP-ECHO:", deepecho_prompt.strip()]
    parts += ["\n\nТРЕБОВАНИЯ:", NO_CRYPTO_RULE]
    txt = "\n".join(parts)
    txt = re.sub(r"\n{3,}", "\n\n", txt).strip()
    return txt

def normalize_response(raw: Dict[str, Any], fallback_route: str = "heavy") -> Dict[str, Any]:
    text = ""
    if isinstance(raw, dict):
        if isinstance(raw.get("text"), str): text = raw["text"]
        elif isinstance(raw.get("answer"), str): text = raw["answer"]
        else:
            ch = raw.get("choices")
            if isinstance(ch, list) and ch and isinstance(ch[0], dict):
                msg = ch[0].get("message")
                if isinstance(msg, dict) and isinstance(msg.get("content"), str):
                    text = msg["content"]
    out = {
        "ok": bool(raw.get("ok", True)) if isinstance(raw, dict) else True,
        "route": (raw.get("route") if isinstance(raw, dict) else None) or fallback_route,
        "text": text or "",
        "answer": text or "",
    }
    # переносим полезные поля, если они есть
    if isinstance(raw, dict):
        for k in ("request_id","session_id","idempotent"):
            if k in raw: out[k] = raw[k]
    return out

# ---- app ------------------------------------------------------------------
app = FastAPI(title="nomis-web", version="real-1.3")

# mount static assets (web/*) and /chat page
WEB_DIR = Path(__file__).resolve().parents[1] / "web"
if WEB_DIR.exists():
    app.mount("/assets", StaticFiles(directory=str(WEB_DIR), html=False), name="assets")

@app.get("/chat", include_in_schema=False)
async def chat_page():
    html = (WEB_DIR / "chat.html")
    if html.exists():
        return HTMLResponse(html.read_text(encoding="utf-8"))
    return HTMLResponse(
        '<!doctype html><meta charset="utf-8"><title>Nomis</title>'
        '<pre>chat.html не найден (ожидается в ./web/chat.html)</pre>'
    )

def _rid() -> str: return "req_" + uuid.uuid4().hex
def _sid() -> str: return "sid_" + uuid.uuid4().hex

def _ensure_ready() -> None:
    for name in ("mm","scheduler","model","reflection","deepecho"):
        if not hasattr(app.state, name):
            raise RuntimeError("service not ready yet")

@app.on_event("startup")
async def _startup():
    # конфиги
    try:
        from core.config import load_service_config, load_thresholds, load_persona
        service_cfg = load_service_config()
        thresholds  = load_thresholds()
        persona     = load_persona()
    except Exception:
        service_cfg, thresholds, persona = {"service":{}}, {}, {}

    # память и компоненты
    mm          = MemoryMaintainer()
    deepecho    = Deepecho()
    reflection  = Reflection()

    # модель
    svc = (service_cfg.get("service") or {})
    llm_url    = str(svc.get("llm_url", os.getenv("LLM_URL","http://127.0.0.1:8010/v1"))).rstrip("/")
    model_name = str(svc.get("model_name", os.getenv("NOMIS_MODEL","nomis")))
    model      = ModelAdapter(llm_url, model_name)

    # планировщик
    scheduler = ResponseScheduler(service_cfg=service_cfg, thresholds=thresholds, memory=mm)

    # state
    app.state.service_cfg = service_cfg
    app.state.thresholds  = thresholds
    app.state.persona     = persona
    app.state.mm          = mm
    app.state.deepecho    = deepecho
    app.state.reflection  = reflection
    app.state.model       = model
    app.state.scheduler   = scheduler

# ---- health / status ------------------------------------------------------
@app.get("/models/health")
async def models_health():
    return {"ok": True}

@app.get("/core/status")
async def core_status():
    svc = getattr(app.state, "service_cfg", {}).get("service", {})
    return {
        "cwd": os.getcwd(),
        "service": {
            "llm_url":  svc.get("llm_url", os.getenv("LLM_URL","http://127.0.0.1:8010/v1")),
            "model_name": svc.get("model_name", os.getenv("NOMIS_MODEL","nomis")),
        },
        "thresholds": getattr(app.state, "thresholds", {}),
    }


@app.get("/core/whoami")
async def core_whoami():
    from pathlib import Path as _P
    persona_path = _P(__file__).resolve().parents[1] / "core" / "persona.yaml"
    exists = persona_path.exists()
    name = "Nomis"
    style = {}
    system_prompt = ""

    # 1) взять из app.state.persona если есть
    try:
        persona = getattr(app.state, "persona", {}) or {}
        if isinstance(persona, dict):
            name = str(persona.get("name") or persona.get("title") or name)
            style = persona.get("style") or style
            system_prompt = persona.get("system_prompt") or system_prompt
    except Exception:
        pass

    # 2) если файл есть и промпт пуст — попробовать прочитать из YAML
    if exists and not system_prompt:
        try:
            import yaml as _yaml
            with persona_path.open("r", encoding="utf-8") as _f:
                y = _yaml.safe_load(_f) or {}
            if isinstance(y, dict):
                name = str(y.get("name") or y.get("title") or name)
                style = y.get("style") or style
                system_prompt = y.get("system_prompt") or system_prompt
        except Exception:
            pass

    # 3) дефолт, если всё ещё пусто
    if not system_prompt:
        system_prompt = (
            "Всегда отвечай на русском. Ты — Nomis, локальная оффлайн-экосистема персонального ассистента. "
            "Nomis не связан с блокчейном, криптой и dApp. RAG = Retrieval-Augmented Generation. "
            "Отвечай кратко и структурно."
        )

    return {
        "ok": True,
        "name": name,
        "style": style,
        "path": str(persona_path),
        "exists": exists,
        "system_prompt": system_prompt,
    }
# ---- /process (sync) ------------------------------------------------------
@app.post("/process")
async def process_endpoint(payload: Dict[str, Any] = Body(...)):
    _ensure_ready()
    t0 = time.perf_counter()

    text: str = (payload.get("text") or payload.get("message") or "").strip()
    meta: Dict[str, Any] = payload.get("meta") or {}
    request_id: str = payload.get("request_id") or _rid()
    session_id: str = (payload.get("session_id") or meta.get("session_id") or _sid())
    meta["session_id"] = session_id

    mm          = app.state.mm
    scheduler   = app.state.scheduler
    model       = app.state.model
    deepecho    = app.state.deepecho
    reflection  = app.state.reflection

    # идемпотентность
    cached = None
    try: cached = mm.idempotency_lookup(request_id)
    except Exception: pass
    if cached:
        route  = cached.get("route", "fast")
        answer = cached.get("answer", "")
        sid_cached = (cached.get("meta") or {}).get("session_id", session_id)
        REQUESTS.labels(route=route, ok="true", idempotent="true").inc()
        LATENCY.labels(route=route).observe(max(1e-6, time.perf_counter() - t0))
        TOKENS.labels(type="prompt", route=route).inc(approx_tokens(text))
        TOKENS.labels(type="completion", route=route).inc(approx_tokens(answer))
        return JSONResponse(normalize_response({
            "ok": True, "route": route, "answer": answer, "idempotent": True,
            "request_id": request_id, "session_id": sid_cached
        }, fallback_route=route))

    # запись user
    try: mm.add_entry("user", text, meta={"request_id": request_id, **meta})
    except Exception: pass

    # маршрутизация + RAG + system prompt (deepecho + guard)
    route = scheduler.route(text, meta)
    rag   = mm.search(text, top_k=meta.get("k", 5))
    if isinstance(rag, dict) and "engine" in rag:
        try: MEMORY_HITS.labels(engine=rag["engine"]).inc()
        except Exception: pass
    try: deep_prompt = deepecho.build(meta=meta, rag=rag)
    except Exception: deep_prompt = ""
    system_prompt = build_guarded_system_prompt(deepecho_prompt=deep_prompt)

    # генерация с фолбэком
    reason: Optional[str] = None
    try:
        answer = model.generate(text=text, system_prompt=system_prompt, route=route)
        ok = True
    except ModelTimeoutError:
        answer = scheduler.outline_fallback(text); ok = True; reason = "timeout"
        FALLBACKS.labels(reason="timeout").inc()
    except Exception:
        answer = scheduler.outline_fallback(text); ok = True; reason = "error"
        FALLBACKS.labels(reason="error").inc()

    try: answer = reflection.clean(answer)
    except Exception: pass

    # запись assistant + idem cache
    try: mm.add_entry("assistant", answer, meta={"request_id":request_id,"route":route, **meta})
    except Exception: pass
    try: mm.idempotency_save(request_id, route, answer, meta=meta)
    except Exception: pass

    # метрики
    try:
        REQUESTS.labels(route=route, ok=str(ok).lower(), idempotent="false").inc()
        LATENCY.labels(route=route).observe(max(1e-6, time.perf_counter() - t0))
        TOKENS.labels(type="prompt", route=route).inc(approx_tokens(text))
        TOKENS.labels(type="completion", route=route).inc(approx_tokens(answer))
    except Exception:
        pass

    body = {"ok": True, "route": route, "answer": answer,
            "idempotent": False, "request_id": request_id, "session_id": session_id}
    if reason: body["fallback"] = reason
    return JSONResponse(normalize_response(body, fallback_route=route))

# ---- /process/sse (stream) ------------------------------------------------
@app.get("/debug/sse")
async def debug_sse():
    headers = {
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
    }
    async def agen():
        yield "event: nomis\n"; yield 'data: "⏳ stream-start"\n\n'
        yield "event: nomis\n"; yield f"data: {json.dumps({'session_id': _sid()}, ensure_ascii=False)}\n\n"
        for i in range(6):
            yield "event: nomis\n"; yield f"data: {json.dumps({'token': f'chunk-{i}'}, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0.15)
        yield "event: nomis\n"; yield "data: [DONE]\n\n"
    return StreamingResponse(agen(), media_type="text/event-stream", headers=headers)

@app.post("/process/sse")
async def process_sse(payload: Dict[str, Any] = Body(...)):
    _ensure_ready()
    text: str = (payload.get("text") or "").strip()
    meta: Dict[str, Any] = payload.get("meta") or {}
    request_id: str = payload.get("request_id") or _rid()
    session_id: str = (payload.get("session_id") or meta.get("session_id") or _sid())
    meta["session_id"] = session_id

    # SSE params (env)
    try: min_emit_chars = int(float(os.getenv("NOMIS_SSE_MIN_EMIT_CHARS", "120")))
    except Exception: min_emit_chars = 120
    try: max_latency = float(os.getenv("NOMIS_SSE_MAX_LATENCY", "0.35"))
    except Exception: max_latency = 0.35
    try: ttfb_s = float(os.getenv("NOMIS_SSE_TTFB_S", "0"))
    except Exception: ttfb_s = 0.0
    strip_tags = str(os.getenv("NOMIS_SSE_STRIP_TAGS", "1")).lower() not in ("0","false","no")
    sse_debug  = str(os.getenv("NOMIS_SSE_DEBUG", "0")).lower() not in ("0","false","no")

    def _sanitize_chunk(s: str) -> str:
        return re.sub(r"</?[^>]+>", "", s) if strip_tags else s

    # кеш по request_id — отдадим и завершим
    cached = None
    try: cached = app.state.mm.idempotency_lookup(request_id)
    except Exception: pass
    if cached:
        async def replay():
            sid_cached = (cached.get('meta') or {}).get('session_id', session_id)
            yield 'event: nomis\n'; yield f"data: {json.dumps({'session_id': sid_cached}, ensure_ascii=False)}\n\n"
            chunk = _sanitize_chunk(cached.get("answer",""))
            yield 'event: nomis\n'; yield f"data: {json.dumps({'token': chunk}, ensure_ascii=False)}\n\n"
            yield 'event: nomis\n'; yield "data: [DONE]\n\n"
        return StreamingResponse(
            replay(), media_type="text/event-stream",
            headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no","Connection":"keep-alive"},
        )

    # запись user
    try: app.state.mm.add_entry("user", text, meta={"request_id": request_id, **meta})
    except Exception: pass

    # SSE всегда heavy; строим system prompt (deepecho + guard)
    route = "heavy"
    rag = app.state.mm.search(text, top_k=meta.get("k", 4))
    try: deep_prompt = app.state.deepecho.build(meta=meta, rag=rag)
    except Exception: deep_prompt = ""
    system_prompt = build_guarded_system_prompt(deepecho_prompt=deep_prompt)

    async def streamer():
        # стартовые события
        yield 'event: nomis\n'; yield 'data: "⏳ stream-start"\n\n'
        yield 'event: nomis\n'; yield f"data: {json.dumps({'session_id': session_id}, ensure_ascii=False)}\n\n"
        yield 'event: nomis\n'; yield 'data: {"token": "start"}\n\n'
        if ttfb_s > 0:
            await asyncio.sleep(ttfb_s)

        acc_all, acc_buf = [], []
        last_flush = time.perf_counter()

        def flush_if_needed(force: bool = False):
            nonlocal acc_buf, last_flush
            if not acc_buf: return None
            now = time.perf_counter()
            buf_text = "".join(acc_buf)
            if force or len(buf_text) >= min_emit_chars or (now - last_flush) >= max_latency:
                out = _sanitize_chunk(buf_text)
                acc_buf = []; last_flush = now
                return out
            return None

        try:
            for tok in app.state.model.stream_generate(text=text, system_prompt=system_prompt, route=route):
                if not tok: continue
                if sse_debug:
                    yield 'event: nomis\n'; yield f"data: {json.dumps({'token': _sanitize_chunk(tok)}, ensure_ascii=False)}\n\n"
                else:
                    acc_all.append(tok); acc_buf.append(tok)
                    out = flush_if_needed(False)
                    if out:
                        yield 'event: nomis\n'; yield f"data: {json.dumps({'token': out}, ensure_ascii=False)}\n\n"

            out = flush_if_needed(True)
            if out:
                yield 'event: nomis\n'; yield f"data: {json.dumps({'token': out}, ensure_ascii=False)}\n\n"
            answer = "".join(acc_all) if acc_all else ""
        except ModelTimeoutError:
            answer = app.state.scheduler.outline_fallback(text)
            FALLBACKS.labels(reason="timeout").inc()
        except Exception:
            answer = app.state.scheduler.outline_fallback(text)
            FALLBACKS.labels(reason="error").inc()

        try: answer = app.state.reflection.clean(answer)
        except Exception: pass
        try: app.state.mm.add_entry("assistant", answer, meta={"request_id": request_id, "route": route, **meta})
        except Exception: pass
        try: app.state.mm.idempotency_save(request_id, route, answer, meta=meta)
        except Exception: pass

        yield 'event: nomis\n'; yield "data: [DONE]\n\n"

    return StreamingResponse(
        streamer(), media_type="text/event-stream",
        headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no","Connection":"keep-alive"},
    )

# ---- memory ops -----------------------------------------------------------
@app.get("/memory/recent")
async def memory_recent(n: int = 20):
    return JSONResponse({"ok": True, "items": app.state.mm.recent(n)})

@app.get("/memory/search")
async def memory_search(q: str, k: int = 5, sid: Optional[str] = None):
    res = app.state.mm.search(q, top_k=k) or {}
    hits = list(res.get("hits") or [])
    if sid:
        def _sid_of(h):
            return ((h.get("meta") or {}).get("session_id") or h.get("session_id"))
        hits = [h for h in hits if isinstance(h, dict) and _sid_of(h) == sid]
    return JSONResponse({"ok": True, "engine": res.get("engine"), "hits": hits})

@app.post("/memory/append")
async def memory_append(payload: Dict[str, Any] = Body(...)):
    role = (payload.get("role") or "system").strip()
    text = (payload.get("text") or "").strip()
    meta = payload.get("meta") or {}
    if not text:
        return JSONResponse({"ok": False, "error": "empty text"}, status_code=200)
    try:
        entry_id = app.state.mm.add_entry(role, text, meta=meta)
    except Exception:
        entry_id = None
    return JSONResponse({"ok": True, "id": entry_id})

@app.get("/memory/health")
async def memory_health():
    try:
        rep = app.state.mm.integrity_report()
        rep["ok"] = True
        return JSONResponse(rep)
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)})

# (оставляем и эти ручки — полезны в админке)
@app.post("/memory/reindex")
async def memory_reindex():
    try:
        return JSONResponse(app.state.mm.reindex_faiss())
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)})

@app.get("/memory/integrity")
async def memory_integrity():
    try:
        return JSONResponse(app.state.mm.integrity_report())
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)})

# ---- metrics --------------------------------------------------------------
@app.get("/metrics")
async def metrics():
    ctype, payload = prom_response()
    return Response(content=payload, media_type=ctype)

# ---- dev run --------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "interfaces.nomis_service:app",
        host="127.0.0.1",
        port=int(os.getenv("NOMIS_PORT", "8090")),
        reload=False,
    )

# ---- global safe-guard: turn 500 into {ok:false,error:...} with 200 -------
@app.exception_handler(Exception)
async def nomis_exception_handler(request: Request, exc: Exception):
    try:
        import logging
        logging.exception("Unhandled error on %s", request.url)
    except Exception:
        pass
    return JSONResponse({"ok": False, "error": str(exc)}, status_code=200)

# interfaces/nomis_real_service.py — REAL, стабильная версия с гарантированным session_id и безопасным SSE
# -*- coding: utf-8 -*-
import os, uuid, time, json, re
from typing import Dict, Any
from fastapi import FastAPI, Body
from fastapi.responses import JSONResponse, Response, StreamingResponse

# --- metrics (есть в проекте)
from observability.metrics import REQUESTS, LATENCY, TOKENS, FALLBACKS, MEMORY_HITS, prom_response, approx_tokens

# --- core
from core.memory_maintainer import MemoryMaintainer
from core.model_adapter import ModelAdapter, ModelTimeoutError

# --- внешние /sessions (подключаем только если явно указано)
try:
    from interfaces.sessions_router import router as sessions_router
except Exception:
    sessions_router = None

# --- мягкие заглушки (если нет полноценных модулей)
class _SimpleScheduler:
    def __init__(self, fast_chars:int=64): self.fast_chars=fast_chars
    def route(self, text, meta): 
        t = (text or "")
        return "fast" if len(t) <= int(meta.get("fast_limit", self.fast_chars)) else "heavy"
    def outline_fallback(self, text):
        head = (text or "")[:80]
        return "\n".join([
            "⚠️ outline-fallback",
            "- goal: " + head,
            "- steps: RAG→LLM→reflection→write",
            "- metrics: latency, token/s, recall@k",
            "- risks: timeout/echo/no-hits",
            "- next: уточнить формат/контекст",
        ])

def _make_scheduler(mm):
    try:
        from core.response_scheduler import ResponseScheduler as RS
        return RS(
            service_cfg={"llm_url": os.getenv("LLM_URL","http://127.0.0.1:8010/v1"),
                         "model_name": os.getenv("NOMIS_MODEL","nomis")},
            thresholds={"fast_path_max_chars": int(os.getenv("FAST_PATH_MAX_CHARS","64"))},
            memory=mm
        )
    except Exception:
        return _SimpleScheduler(int(os.getenv("FAST_PATH_MAX_CHARS","64")))

def _make_deepecho():
    try:
        from core.deepecho import Deepecho
        return Deepecho()
    except Exception:
        class _D: 
            def build(self, meta=None, rag=None): return ""
        return _D()

def _make_reflection():
    try:
        from core.reflection import Reflection
        return Reflection()
    except Exception:
        class _R:
            def clean(self, s:str)->str: return s
        return _R()

app = FastAPI(title="nomis-web", version="1.1")

# Внешний роутер сессий включаем только при NOMIS_SESSIONS_BACKEND=external
if sessions_router is not None and os.getenv("NOMIS_SESSIONS_BACKEND","fallback") == "external":
    app.include_router(sessions_router)

def _rid() -> str: 
    return "req_" + uuid.uuid4().hex

@app.on_event("startup")
async def _startup():
    mm = MemoryMaintainer()
    model = ModelAdapter(
        llm_url=os.getenv("LLM_URL","http://127.0.0.1:8010/v1"),
        model_name=os.getenv("NOMIS_MODEL","nomis")
    )
    app.state.mm = mm
    app.state.model = model
    app.state.scheduler = _make_scheduler(mm)
    app.state.deepecho = _make_deepecho()
    app.state.reflection = _make_reflection()
    try:
        mm.ensure_aux_tables()
    except Exception:
        pass

# ---- health / status ------------------------------------------------------
@app.get("/models/health")
async def models_health():
    return {"ok": True}

@app.get("/core/status")
async def core_status():
    return {
        "ok": True,
        "service": "nomis-web",
        "pid": os.getpid(),
        "cwd": os.getcwd(),
        "time": int(time.time()),
        "llm": {"base_url": os.getenv("LLM_URL","http://127.0.0.1:8010/v1"),
                "model": os.getenv("NOMIS_MODEL","nomis")},
        "config": {
            "service_config_yaml": os.path.join(os.getcwd(), "config", "service_config.yaml"),
            "exists": os.path.exists("config/service_config.yaml"),
        }
    }

# ---- /process (sync) ------------------------------------------------------
@app.post("/process")
async def process(payload: Dict[str, Any] = Body(...)):
    t0 = time.perf_counter()
    text: str = (payload.get("text") or "").strip()
    meta: Dict[str, Any] = payload.get("meta") or {}
    request_id: str = payload.get("request_id") or _rid()
    sid: str = (payload.get("session_id") or str(uuid.uuid4()))

    # idem-cache
    try:
        cached = app.state.mm.idempotency_lookup(request_id)
    except Exception:
        cached = None
    if cached:
        route = cached.get("route", "fast")
        answer = cached.get("answer", "")
        try:
            REQUESTS.labels(route=route, ok="true", idempotent="true").inc()
            LATENCY.labels(route=route).observe(max(1e-6, time.perf_counter() - t0))
            TOKENS.labels(type="prompt", route=route).inc(approx_tokens(text))
            TOKENS.labels(type="completion", route=route).inc(approx_tokens(answer))
        except Exception:
            pass
        return JSONResponse({
            "ok": True, "route": route, "answer": answer,
            "session_id": sid, "idempotent": True, "request_id": request_id
        })

    # запись user
    try: app.state.mm.add_entry("user", text, meta={"request_id":request_id, "session_id":sid, **meta})
    except Exception: pass

    # маршрутизация и RAG
    try:
        route = app.state.scheduler.route(text, meta)
    except Exception:
        route = "fast" if len(text) <= int(meta.get("fast_limit", 64)) else "heavy"
    try:
        rag = app.state.mm.search(text, top_k=meta.get("k", 5))  # без sid — совместимо с текущей MM
        if isinstance(rag, dict) and "engine" in rag:
            try: MEMORY_HITS.labels(engine=rag["engine"]).inc()
            except Exception: pass
    except Exception:
        rag = {"engine":"none","hits":[]}
    try:
        system_prompt = app.state.deepecho.build(meta=meta, rag=rag)
    except Exception:
        system_prompt = ""

    # генерация
    reason = None
    try:
        answer = app.state.model.generate(text=text, system_prompt=system_prompt, route=route)
        ok = True
    except ModelTimeoutError:
        ok=True; reason="timeout"
        try: FALLBACKS.labels(reason="timeout").inc()
        except Exception: pass
        answer = app.state.scheduler.outline_fallback(text)
    except Exception:
        ok=True; reason="error"
        try: FALLBACKS.labels(reason="error").inc()
        except Exception: pass
        answer = app.state.scheduler.outline_fallback(text)

    # пост-обработка и запись
    try: answer = app.state.reflection.clean(answer)
    except Exception: pass
    try: app.state.mm.add_entry("assistant", answer, meta={"request_id":request_id,"route":route,"session_id":sid, **meta})
    except Exception: pass
    try: app.state.mm.idempotency_save(request_id, route, answer, meta={"session_id":sid, **meta})
    except Exception: pass

    # метрики
    try:
        REQUESTS.labels(route=route, ok=str(ok).lower(), idempotent="false").inc()
        LATENCY.labels(route=route).observe(max(1e-6, time.perf_counter()-t0))
        TOKENS.labels(type="prompt", route=route).inc(approx_tokens(text))
        TOKENS.labels(type="completion", route=route).inc(approx_tokens(answer))
    except Exception:
        pass

    body = {"ok": ok, "route": route, "answer": answer, "session_id": sid,
            "idempotent": False, "request_id": request_id}
    if reason: body["fallback"] = reason
    return JSONResponse(body)

# ---- /process/sse (stream) ------------------------------------------------
@app.post("/process/sse")
async def process_sse(payload: Dict[str, Any] = Body(...)):
    text: str = (payload.get("text") or "").strip()
    meta: Dict[str, Any] = payload.get("meta") or {}
    request_id: str = payload.get("request_id") or _rid()
    sid: str = (payload.get("session_id") or str(uuid.uuid4()))

    # сглаживание SSE
    try: min_emit_chars = int(float(os.getenv("NOMIS_SSE_MIN_EMIT_CHARS", "120")))
    except Exception: min_emit_chars = 120
    try: max_latency = float(os.getenv("NOMIS_SSE_MAX_LATENCY", "0.35"))
    except Exception: max_latency = 0.35
    strip_tags = str(os.getenv("NOMIS_SSE_STRIP_TAGS","1")).lower() not in ("0","false","no")

    def _sanitize_chunk(s: str) -> str:
        return re.sub(r"</?[^>]+>", "", s) if strip_tags else s

    # idem replay
    try:
        cached = app.state.mm.idempotency_lookup(request_id)
    except Exception:
        cached = None
    if cached:
        async def replay():
            yield "event: nomis\ndata: ⏳ stream-start\n\n"
            yield "data: " + json.dumps({"session_id": sid}, ensure_ascii=False) + "\n\n"
            chunk = _sanitize_chunk(cached.get("answer",""))
            if chunk:
                yield "data: " + json.dumps({"token": chunk}, ensure_ascii=False) + "\n\n"
            yield "data: [DONE]\n\n"
        return StreamingResponse(replay(), media_type="text/event-stream")

    # запись user
    try: app.state.mm.add_entry("user", text, meta={"request_id":request_id,"session_id":sid, **meta})
    except Exception: pass

    route = "heavy"
    try:
        rag = app.state.mm.search(text, top_k=meta.get("k",5))
        if isinstance(rag, dict) and "engine" in rag:
            try: MEMORY_HITS.labels(engine=rag["engine"]).inc()
            except Exception: pass
    except Exception:
        rag = {"engine":"none","hits":[]}
    try:
        system_prompt = app.state.deepecho.build(meta=meta, rag=rag)
    except Exception:
        system_prompt = ""

    async def streamer():
        # объявляем старт и session_id
        yield "event: nomis\ndata: ⏳ stream-start\n\n"
        yield "data: " + json.dumps({"session_id": sid}, ensure_ascii=False) + "\n\n"

        acc_all, acc_buf = [], []
        last_flush = time.perf_counter()

        def flush(force: bool = False):
            nonlocal acc_buf, last_flush
            if not acc_buf: return None
            now = time.perf_counter()
            buf_text = "".join(acc_buf)
            if force or len(buf_text) >= min_emit_chars or (now - last_flush) >= max_latency:
                out = _sanitize_chunk(buf_text); acc_buf = []; last_flush = now; return out
            return None

        try:
            for tok in app.state.model.stream_generate(text=text, system_prompt=system_prompt, route=route):
                if not tok: continue
                acc_all.append(tok); acc_buf.append(tok)
                out = flush(False)
                if out: yield "data: " + json.dumps({"token": out}, ensure_ascii=False) + "\n\n"
            out = flush(True)
            if out: yield "data: " + json.dumps({"token": out}, ensure_ascii=False) + "\n\n"
            answer = "".join(acc_all)
        except ModelTimeoutError:
            answer = app.state.scheduler.outline_fallback(text)
        except Exception:
            answer = app.state.scheduler.outline_fallback(text)

        try: answer = app.state.reflection.clean(answer)
        except Exception: pass
        try: app.state.mm.add_entry("assistant", answer, meta={"request_id":request_id,"route":route,"session_id":sid, **meta})
        except Exception: pass
        try: app.state.mm.idempotency_save(request_id, route, answer, meta={"session_id":sid, **meta})
        except Exception: pass

        yield "data: [DONE]\n\n"

    return StreamingResponse(streamer(), media_type="text/event-stream")

# ---- memory ops (минимальный набор) --------------------------------------
@app.get("/memory/search")
async def memory_search(q: str, k: int = 5):
    try:
        return JSONResponse(app.state.mm.search(q, top_k=k))
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)[:200]}, status_code=500)

@app.get("/memory/health")
async def memory_health():
    try:
        st = app.state.mm.embeddings_status()
    except Exception:
        st = {"available": False, "model": None, "dim": 384}
    return JSONResponse(st)

@app.post("/memory/append")
async def memory_append(payload: Dict[str, Any] = Body(...)):
    role = (payload.get("role") or "user").strip()
    text = (payload.get("text") or "").strip()
    meta = payload.get("meta") or {}
    eid = app.state.mm.add_entry(role, text, meta=meta)
    return JSONResponse({"ok": True, "id": eid})

# ---- metrics --------------------------------------------------------------
@app.get("/metrics")
async def metrics():
    ctype, payload = prom_response()
    return Response(content=payload, media_type=ctype)

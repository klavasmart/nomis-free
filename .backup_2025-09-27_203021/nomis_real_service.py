# interfaces/nomis_real_service.py — REAL, stable with session_id + safe SSE + /memory/search router
# -*- coding: utf-8 -*-
import os, uuid, time, json
from typing import Dict, Any, Optional
from fastapi import FastAPI, Body
from fastapi.responses import JSONResponse, Response, StreamingResponse

# metrics (project-provided)
from observability.metrics import REQUESTS, LATENCY, TOKENS, FALLBACKS, MEMORY_HITS, prom_response, approx_tokens

# core
from core.memory_maintainer import MemoryMaintainer
from core.model_adapter import ModelAdapter, ModelTimeoutError

# external sessions router (optional)
try:
    from interfaces.sessions_router import router as sessions_router
except Exception:
    sessions_router = None

# memory search router (we always include it)
from interfaces.memory_search_router import router as memory_search_router

# simple fallbacks
class _SimpleScheduler:
    def __init__(self, fast_chars:int=64):
        self.fast_chars = fast_chars
    def route(self, text, meta):
        try:
            limit = int(meta.get("fast_limit", self.fast_chars))
        except Exception:
            limit = self.fast_chars
        return "fast" if len(text or "") <= limit else "heavy"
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

class _SimpleDeepecho:
    def build(self, meta=None, rag=None):
        return ""

class _SimpleReflection:
    def clean(self, s: str):
        return s

def _rid() -> str:
    return "req_" + uuid.uuid4().hex

app = FastAPI(title="nomis-web", version="1.1")

# include routers
app.include_router(memory_search_router)
if os.getenv("NOMIS_SESSIONS_BACKEND","fallback") == "external" and sessions_router:
    app.include_router(sessions_router)

@app.on_event("startup")
async def _startup():
    mm = MemoryMaintainer()
    model = ModelAdapter(
        llm_url=os.getenv("LLM_URL","http://127.0.0.1:8010/v1"),
        model_name=os.getenv("NOMIS_MODEL","nomis")
    )
    # try real deps, fallback to simple
    try:
        from core.response_scheduler import ResponseScheduler as RS
        scheduler = RS(service_cfg={"llm_url":os.getenv("LLM_URL","http://127.0.0.1:8010/v1"),
                                    "model_name":os.getenv("NOMIS_MODEL","nomis")},
                       thresholds={"fast_path_max_chars": int(os.getenv("FAST_PATH_MAX_CHARS","64"))},
                       memory=mm)
    except Exception:
        scheduler = _SimpleScheduler(int(os.getenv("FAST_PATH_MAX_CHARS","64")))
    try:
        from core.deepecho import Deepecho
        deepecho = Deepecho()
    except Exception:
        deepecho = _SimpleDeepecho()
    try:
        from core.reflection import Reflection
        reflection = Reflection()
    except Exception:
        reflection = _SimpleReflection()

    app.state.mm = mm
    app.state.model = model
    app.state.scheduler = scheduler
    app.state.deepecho = deepecho
    app.state.reflection = reflection

    try: mm.ensure_aux_tables()
    except Exception: pass

# health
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
        "config": {"service_config_yaml": os.path.join(os.getcwd(), "config/service_config.yaml"),
                   "exists": os.path.exists("config/service_config.yaml")},
    }

@app.get("/core/whoami")
async def core_whoami():
    return {"module": __name__, "file": __file__}

# memory minimal helpers
@app.post("/memory/append")
async def memory_append(payload: Dict[str, Any] = Body(...)):
    text = (payload.get("text") or "").strip()
    role = (payload.get("role") or "user")
    meta = payload.get("meta") or {}
    try:
        eid = app.state.mm.add_entry(role, text, meta=meta)
        return {"ok": True, "id": eid}
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=200)

@app.get("/memory/health")
async def memory_health():
    try:
        return JSONResponse(app.state.mm.embeddings_status())
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=200)

# /process (returns session_id)
@app.post("/process")
async def process(payload: Dict[str, Any] = Body(...)):
    t0 = time.perf_counter()
    text: str = (payload.get("text") or "").strip()
    meta: Dict[str, Any] = payload.get("meta") or {}
    request_id: str = payload.get("request_id") or _rid()
    sid: str = (payload.get("session_id") or str(uuid.uuid4()))

    # idem replay
    try:
        cached = app.state.mm.idempotency_lookup(request_id)
    except Exception:
        cached = None
    if cached:
        route = cached.get("route","fast"); answer = cached.get("answer","")
        try:
            REQUESTS.labels(route=route, ok="true", idempotent="true").inc()
            LATENCY.labels(route=route).observe(max(1e-6, time.perf_counter()-t0))
            TOKENS.labels(type="prompt", route=route).inc(approx_tokens(text))
            TOKENS.labels(type="completion", route=route).inc(approx_tokens(answer))
        except Exception:
            pass
        return JSONResponse({"ok": True, "route": route, "answer": answer,
                             "session_id": sid, "idempotent": True, "request_id": request_id})

    # write user
    try:
        app.state.mm.add_entry("user", text, meta={"request_id":request_id,"session_id":sid, **meta})
    except Exception:
        pass

    # route + RAG + system prompt
    try:
        route = app.state.scheduler.route(text, meta)
    except Exception:
        try:
            limit = int(meta.get("fast_limit", 64))
        except Exception:
            limit = 64
        route = "fast" if len(text) <= limit else "heavy"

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

    # generate with fallback
    reason: Optional[str] = None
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

    # post + persist
    try: answer = app.state.reflection.clean(answer)
    except Exception: pass
    try: app.state.mm.add_entry("assistant", answer, meta={"request_id":request_id,"route":route,"session_id":sid, **meta})
    except Exception: pass
    try: app.state.mm.idempotency_save(request_id, route, answer, meta={"session_id":sid, **meta})
    except Exception: pass

    # metrics
    try:
        REQUESTS.labels(route=route, ok=str(ok).lower(), idempotent="false").inc()
        LATENCY.labels(route=route).observe(max(1e-6, time.perf_counter()-t0))
        TOKENS.labels(type="prompt", route=route).inc(approx_tokens(text))
        TOKENS.labels(type="completion", route=route).inc(approx_tokens(answer))
    except Exception:
        pass

    return JSONResponse({"ok": ok, "route": route, "answer": answer,
                         "session_id": sid, "idempotent": False, "request_id": request_id})

# /process/sse (first event is session_id)
@app.post("/process/sse")
async def process_sse(payload: Dict[str, Any] = Body(...)):
    text: str = (payload.get("text") or "").strip()
    meta: Dict[str, Any] = payload.get("meta") or {}
    request_id: str = payload.get("request_id") or _rid()
    sid: str = (payload.get("session_id") or str(uuid.uuid4()))

    # idem replay
    try:
        cached = app.state.mm.idempotency_lookup(request_id)
    except Exception:
        cached = None
    if cached:
        async def replay():
            # session_id first
            yield "data: " + json.dumps({"session_id": sid}, ensure_ascii=False) + "\n\n"
            # whole cached answer (single chunk)
            yield "data: " + json.dumps({"token": cached.get("answer","")}, ensure_ascii=False) + "\n\n"
            yield "data: [DONE]\n\n"
        return StreamingResponse(replay(), media_type="text/event-stream")

    # write user
    try:
        app.state.mm.add_entry("user", text, meta={"request_id":request_id,"session_id":sid, **meta})
    except Exception:
        pass

    route = "heavy"
    try:
        rag = app.state.mm.search(text, top_k=meta.get("k",5))
    except Exception:
        rag = {"engine":"none","hits":[]}
    try:
        system_prompt = app.state.deepecho.build(meta=meta, rag=rag)
    except Exception:
        system_prompt = ""

    async def streamer():
        # emit session_id first
        yield "event: nomis\n"
        yield "data: ⏳ stream-start\n\n"
        yield "data: " + json.dumps({"session_id": sid}, ensure_ascii=False) + "\n\n"

        acc=[]
        try:
            for tok in app.state.model.stream_generate(text=text, system_prompt=system_prompt, route=route):
                if tok:
                    acc.append(tok)
                    yield "data: " + json.dumps({"token": tok}, ensure_ascii=False) + "\n\n"
            answer = "".join(acc)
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

# metrics endpoint
@app.get("/metrics")
async def metrics():
    ctype, payload = prom_response()
    return Response(content=payload, media_type=ctype)

@app.get("/memory/search")
async def memory_search(q: str, k: int = 5, sid: str = None):
    try:
        res = app.state.mm.search(q, top_k=k)
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=200)

    # res ожидаем вида {"engine":"...", "hits":[{..., "meta": {...}}]}
    if isinstance(res, dict) and sid:
        hits = res.get("hits") or []
        if isinstance(hits, list):
            hits = [h for h in hits if isinstance(h, dict) and ((h.get("meta") or {}).get("session_id") == sid)]
            res["hits"] = hits

    return JSONResponse({"ok": True, "hits": res})

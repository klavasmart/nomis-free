# interfaces/nomis_real_service.py
# -*- coding: utf-8 -*-
import os, uuid, time, json, re
from typing import Dict, Any, Optional
from pathlib import Path

from fastapi import FastAPI, Body
from fastapi.responses import JSONResponse, Response, StreamingResponse

# Метрики (как у тебя сейчас)
from observability.metrics import REQUESTS, LATENCY, TOKENS, FALLBACKS, MEMORY_HITS, prom_response, approx_tokens

from core.memory_maintainer import MemoryMaintainer
from core.model_adapter import ModelAdapter, ModelTimeoutError
from interfaces.sessions_router import router as sessions_router

# ======================= безопасные заглушки для core-* ===================== #
class _SimpleScheduler:
    def __init__(self, fast_chars:int=64): self.fast_chars=fast_chars
    def route(self, text, meta): return "fast" if len(text) <= int(meta.get("fast_limit", self.fast_chars)) else "heavy"
    def outline_fallback(self, text): return f"⚠️ fallback-outline: {text[:60]}..."

class _SimpleDeepecho:
    def build(self, meta=None, rag=None): return ""

class _SimpleReflection:
    def clean(self, s: str): return s

def _make_scheduler(mm: MemoryMaintainer):
    try:
        from core.response_scheduler import ResponseScheduler as RS
        fast_chars = int(os.getenv("FAST_PATH_MAX_CHARS", "64"))
        thresholds = {"fast_path_max_chars": fast_chars}
        service_cfg = {
            "llm_url": os.getenv("LLM_URL","http://127.0.0.1:8010/v1"),
            "model_name": os.getenv("NOMIS_MODEL","nomis")
        }
        try:
            return RS(service_cfg=service_cfg, thresholds=thresholds, memory=mm)
        except TypeError:
            return RS()
        except Exception:
            return _SimpleScheduler(fast_chars)
    except Exception:
        return _SimpleScheduler(int(os.getenv("FAST_PATH_MAX_CHARS","64")))

def _make_deepecho():
    try:
        from core.deepecho import Deepecho
        return Deepecho()
    except Exception:
        return _SimpleDeepecho()

def _make_reflection():
    try:
        from core.reflection import Reflection
        return Reflection()
    except Exception:
        return _SimpleReflection()

# --------------------------- SessionStore (NEW) ---------------------------- #
try:
    from core.session import SessionStore
except Exception:
    SessionStore = None  # type: ignore

# ================================ FastAPI ================================= #
app = FastAPI(title="nomis-real", version="1.1")

# инклюдим /sessions/* роуты
app.include_router(sessions_router)

# Глобальные утилиты

def _new_request_id() -> str:
    return "req_" + uuid.uuid4().hex


def _ensure_session_id(payload: Dict[str, Any]) -> Optional[str]:
    """Вернуть session_id из payload или создать новую сессию (если SessionStore доступен)."""
    sid = payload.get("session_id")
    if sid:
        return sid
    sess = getattr(app.state, "sess", None)
    if sess is None:
        return None
    try:
        title = None
        txt = (payload.get("text") or payload.get("message") or "").strip()
        if txt:
            title = (txt[:60] + ("…" if len(txt) > 60 else "")).strip()
        s = sess.open(title=title or "auto via /process")
        return s.id
    except Exception:
        return None

# ================================ startup ================================= #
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
    mm.ensure_aux_tables()

    # Инициализируем SessionStore
    if SessionStore is not None:
        try:
            sess = SessionStore(Path("memory/retrieval.sqlite"))
            sess.ensure_schema()
            app.state.sess = sess
        except Exception:
            app.state.sess = None
    else:
        app.state.sess = None

# ============================== health / status ============================ #
@app.get("/models/health")
async def health():
    return {"ok": True}

@app.get("/core/status")
async def status():
    return {"ok": True, "service": "nomis-real", "pid": os.getpid(),
            "cwd": os.getcwd(),
            "llm": {"base_url": os.getenv("LLM_URL","http://127.0.0.1:8010/v1"),
                     "model": os.getenv("NOMIS_MODEL","nomis")}}

# ================================== /process =============================== #
@app.post("/process")
async def process(payload: Dict[str, Any] = Body(...)):
    t0 = time.perf_counter()
    text: str = payload.get("text","")
    meta: Dict[str, Any] = payload.get("meta") or {}
    request_id: str = payload.get("request_id") or _new_request_id()

    # session_id: берём из запроса или создаём
    sid = _ensure_session_id({"text": text, **payload})

    cached = app.state.mm.idempotency_lookup(request_id)
    if cached:
        route = cached["route"]; answer = cached["answer"]
        cached_meta = cached.get("meta") or {}
        sid = sid or cached_meta.get("session_id")
        REQUESTS.labels(route=route, ok="true", idempotent="true").inc()
        LATENCY.labels(route=route).observe(max(1e-6, time.perf_counter()-t0))
        TOKENS.labels(type="prompt", route=route).inc(approx_tokens(text))
        TOKENS.labels(type="completion", route=route).inc(approx_tokens(answer))
        return JSONResponse({"ok": True,"route": route,"answer": answer,
                             "session_id": sid, "idempotent": True,"request_id": request_id})

    # user -> entries
    try: app.state.mm.add_entry("user", text, meta={"request_id":request_id, "session_id": sid, **meta})
    except Exception: pass

    # routing + RAG + prompt
    route = app.state.scheduler.route(text, meta)
    rag = app.state.mm.search(text, top_k=meta.get("k",4))
    if isinstance(rag, dict) and "engine" in rag:
        try: MEMORY_HITS.labels(engine=rag["engine"]).inc()
        except Exception: pass
    system_prompt = app.state.deepecho.build(meta=meta, rag=rag)

    # generate
    try:
        answer = app.state.model.generate(text=text, system_prompt=system_prompt, route=route)
        ok=True; reason=None
    except ModelTimeoutError:
        answer = app.state.scheduler.outline_fallback(text); ok=True; reason="timeout"; FALLBACKS.labels(reason="timeout").inc()
    except Exception:
        answer = app.state.scheduler.outline_fallback(text); ok=True; reason="error"; FALLBACKS.labels(reason="error").inc()

    answer = app.state.reflection.clean(answer)

    # assistant -> entries + idem-cache (с session_id)
    try: app.state.mm.add_entry("assistant", answer, meta={"request_id":request_id,"route":route, "session_id": sid, **meta})
    except Exception: pass
    try: app.state.mm.idempotency_save(request_id, route, answer, meta={"session_id": sid, **meta})
    except Exception: pass

    # метрики
    REQUESTS.labels(route=route, ok=str(ok).lower(), idempotent="false").inc()
    LATENCY.labels(route=route).observe(max(1e-6, time.perf_counter()-t0))
    TOKENS.labels(type="prompt", route=route).inc(approx_tokens(text))
    TOKENS.labels(type="completion", route=route).inc(approx_tokens(answer))

    body={"ok": ok,"route": route,"answer": answer, "session_id": sid, "idempotent": False,"request_id": request_id}
    if reason: body["fallback"]=reason
    return JSONResponse(body)

# ================================ /process/sse ============================= #
@app.post("/process/sse")
async def process_sse(payload: Dict[str, Any] = Body(...)):
    text: str = payload.get("text","")
    meta: Dict[str, Any] = payload.get("meta") or {}
    request_id: str = payload.get("request_id") or _new_request_id()

    # session_id (важно получить ДО стрима токенов)
    sid = _ensure_session_id({"text": text, **payload})

    # сглаживание вывода SSE
    try: min_emit_chars = int(float(os.getenv("NOMIS_SSE_MIN_EMIT_CHARS", "120")))
    except Exception: min_emit_chars = 120
    try: max_latency = float(os.getenv("NOMIS_SSE_MAX_LATENCY", "0.35"))
    except Exception: max_latency = 0.35
    strip_tags = str(os.getenv("NOMIS_SSE_STRIP_TAGS", "1")).lower() not in ("0","false","no")

    def _sanitize_chunk(s: str) -> str:
        return re.sub(r"</?[^>]+>", "", s) if strip_tags else s

    # idem replay
    cached = app.state.mm.idempotency_lookup(request_id)
    if cached:
        cached_meta = cached.get("meta") or {}
        sid = sid or cached_meta.get("session_id")
        async def replay():
            yield f"data: {json.dumps({'session_id': sid}, ensure_ascii=False)}\n\n"
            chunk = _sanitize_chunk(cached.get("answer",""))
            if chunk:
                yield f"data: {json.dumps({'token': chunk}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
        return StreamingResponse(replay(), media_type="text/event-stream")

    # user -> entries
    try: app.state.mm.add_entry("user", text, meta={"request_id":request_id, "session_id": sid, **meta})
    except Exception: pass

    route = "heavy"
    rag = app.state.mm.search(text, top_k=meta.get("k",4))
    system_prompt = app.state.deepecho.build(meta=meta, rag=rag)

    async def streamer():
        # Первый event — session_id, чтобы фронт сохранил его
        yield f"data: {json.dumps({'session_id': sid}, ensure_ascii=False)}\n\n"

        acc_all, acc_buf = [], []
        last_flush = time.perf_counter()

        def flush(force: bool = False):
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
                acc_all.append(tok); acc_buf.append(tok)
                out = flush(False)
                if out: yield f"data: {json.dumps({'token': out}, ensure_ascii=False)}\n\n"
            out = flush(True)
            if out: yield f"data: {json.dumps({'token': out}, ensure_ascii=False)}\n\n"
            answer = "".join(acc_all)
        except ModelTimeoutError:
            answer = app.state.scheduler.outline_fallback(text)
        except Exception:
            answer = app.state.scheduler.outline_fallback(text)

        answer = app.state.reflection.clean(answer)
        try: app.state.mm.add_entry("assistant", answer, meta={"request_id":request_id,"route":route, "session_id": sid, **meta})
        except Exception: pass
        try: app.state.mm.idempotency_save(request_id, route, answer, meta={"session_id": sid, **meta})
        except Exception: pass

        yield "data: [DONE]\n\n"

    return StreamingResponse(streamer(), media_type="text/event-stream")

# ================================ memory ops ============================== #
@app.get("/memory/recent")
async def memory_recent(n: int=20):
    return JSONResponse({"ok": True, "items": app.state.mm.recent(n)})

@app.get("/memory/search")
async def memory_search(q: str, k: int=5):
    return JSONResponse(app.state.mm.search(q, top_k=k))

@app.get("/memory/integrity")
async def memory_integrity():
    return JSONResponse(app.state.mm.integrity_report())

@app.post("/memory/reindex")
async def memory_reindex():
    try:
        res = app.state.mm.reindex_faiss()
        return JSONResponse(res)
    except Exception as e:
        try:
            fb = app.state.mm.reindex_faiss_empty()
            fb["error"] = str(e)[:200]
            return JSONResponse(fb, status_code=200)
        except Exception as e2:
            return JSONResponse({"ok": False, "error": str(e2)[:200]}, status_code=500)

@app.get("/memory/embeddings/status")
async def embeddings_status():
    return JSONResponse(app.state.mm.embeddings_status())

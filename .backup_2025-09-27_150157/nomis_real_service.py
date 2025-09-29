# interfaces/nomis_real_service.py — REAL c сессиями (fallback через entries.session_id)
# -*- coding: utf-8 -*-
import os, uuid, time, json, re, sqlite3
from typing import Dict, Any, Optional, List
from pathlib import Path
from fastapi import FastAPI, Body, Path as FPath, Query
from fastapi.responses import JSONResponse, Response, StreamingResponse

from observability.metrics import REQUESTS, LATENCY, TOKENS, FALLBACKS, MEMORY_HITS, prom_response, approx_tokens
from core.memory_maintainer import MemoryMaintainer
from core.model_adapter import ModelAdapter, ModelTimeoutError

# Попытаемся подключить полноценный роутер сессий; если его нет — включим наш фолбэк
try:
    from interfaces.sessions_router import router as external_sessions_router  # noqa
except Exception:
    external_sessions_router = None

# Безопасные заглушки (deepecho/reflection/scheduler)
class _SimpleScheduler:
    def __init__(self, fast_chars:int=64): self.fast_chars=fast_chars
    def route(self, text, meta): return "fast" if len(text) <= int(meta.get("fast_limit", self.fast_chars)) else "heavy"
    def outline_fallback(self, text): return (
        "⚠️ outline-fallback\n"
        f"- goal: {text[:80]}\n- steps: RAG→LLM→reflection→write\n"
        "- metrics: latency, token/s, recall@k\n- risks: timeout/echo/no-hits\n"
        "- next: уточнить формат/контекст"
    )

class _SimpleDeepecho:
    def build(self, meta=None, rag=None): return ""

class _SimpleReflection:
    def clean(self, s: str): return s

def _make_scheduler(mm: MemoryMaintainer):
    try:
        from core.response_scheduler import ResponseScheduler as RS
        fast_chars = int(os.getenv("FAST_PATH_MAX_CHARS", "64"))
        thresholds = {"fast_path_max_chars": fast_chars}
        service_cfg = {"llm_url": os.getenv("LLM_URL","http://127.0.0.1:8010/v1"),
                       "model_name": os.getenv("NOMIS_MODEL","nomis")}
        try:    return RS(service_cfg=service_cfg, thresholds=thresholds, memory=mm)
        except TypeError: return RS()
        except Exception: return _SimpleScheduler(fast_chars)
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

app = FastAPI(title="nomis-web", version="1.1")

# --- runtime state ---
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

    # Подключаем внешний роутер сессий, если он есть
    if os.getenv("NOMIS_SESSIONS_BACKEND","fallback")=="external" and external_sessions_router:
        try:
            app.include_router(external_sessions_router)
            app.state.sessions_backend = "external-router"
        except Exception:
            app.state.sessions_backend = "fallback"
            _mount_fallback_sessions()
    else:
        app.state.sessions_backend = "fallback"
        _mount_fallback_sessions()

def _rid() -> str: return "req_" + uuid.uuid4().hex

# --- sessions: fallback на entries.session_id --------------------------------
def _mount_fallback_sessions():
    """Мини-реализация /sessions/* без зависимости от core.session.
       Использует entries.session_id, которую пишет MemoryMaintainer.add_entry()."""
    # stats
    @app.get("/sessions/stats")
    async def sessions_stats():
        with app.state.mm._sqlite() as con:
            tot = con.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
            with_sid = con.execute("SELECT COUNT(*) FROM entries WHERE session_id IS NOT NULL AND session_id <> ''").fetchone()[0]
            sess = con.execute("SELECT COUNT(DISTINCT session_id) FROM entries WHERE session_id IS NOT NULL AND session_id <> ''").fetchone()[0]
        return JSONResponse({"sessions": int(sess), "entries_total": int(tot), "entries_with_session": int(with_sid),
                             "backend": getattr(app.state, 'sessions_backend', 'fallback')})

    # recent
    @app.get("/sessions/recent")
    async def sessions_recent(n: int = Query(5, ge=1, le=100)):
        with app.state.mm._sqlite() as con:
            rows = con.execute("""
              SELECT session_id,
                     MIN(ts) as started_at,
                     MAX(ts) as last_ts
              FROM entries
              WHERE session_id IS NOT NULL AND session_id <> ''
              GROUP BY session_id
              ORDER BY last_ts DESC
              LIMIT ?
            """, (int(n),)).fetchall()
        out = []
        for sid, started_at, last_ts in rows:
            out.append({"id": sid, "started_at": started_at, "title": f"auto {started_at}", "meta": {"source":"fallback"}, "closed_at": None})
        return JSONResponse(out)

    # open — просто генерируем новый sid (без отдельной таблицы)
    @app.post("/sessions/open")
    async def sessions_open(payload: Dict[str, Any] = Body(None)):
        sid = str(uuid.uuid4())
        title = (payload or {}).get("title") or f"ad-hoc {sid[:8]}"
        return JSONResponse({"ok": True, "id": sid, "title": title, "meta": (payload or {}).get("meta") or {}, "closed_at": None})

    # title/close — no-op для fallback (чтобы не падали клиенты)
    @app.post("/sessions/title")
    async def sessions_title(payload: Dict[str, Any] = Body(...)):
        return JSONResponse({"ok": True, "id": payload.get("id"), "title": payload.get("title")})

    @app.post("/sessions/close")
    async def sessions_close(payload: Dict[str, Any] = Body(...)):
        return JSONResponse({"ok": True, "id": payload.get("id")})

    # entries
    @app.get("/sessions/{sid}/entries")
    async def sessions_entries(sid: str = FPath(...), limit: int = Query(50, ge=1, le=500)):
        with app.state.mm._sqlite() as con:
            rows = con.execute(
                "SELECT id, ts, role, text, meta FROM entries WHERE session_id = ? ORDER BY ts ASC LIMIT ?",
                (sid, int(limit))
            ).fetchall()
        items = []
        for i, ts, role, text, meta in rows:
            try: m = json.loads(meta or "{}")
            except Exception: m = {}
            items.append({"id": i, "ts": ts, "role": role, "text": text, "meta": m})
        return JSONResponse(items)

# утилита: создаём sid, если его не прислали
def _ensure_session_id(payload: Dict[str, Any]) -> Optional[str]:
    sid = payload.get("session_id")
    if sid: return sid
    # в fallback просто создаём новый sid для первого сообщения
    return str(uuid.uuid4())

# --- health/identity --------------------------------------------------------
@app.get("/models/health")
async def models_health(): return {"ok": True}

@app.get("/core/status")
async def core_status():
    return {"ok": True, "service": "nomis-web", "pid": os.getpid(),
            "cwd": os.getcwd(),
            "llm": {"base_url": os.getenv("LLM_URL","http://127.0.0.1:8010/v1"),
                    "model": os.getenv("NOMIS_MODEL","nomis")},
            "sessions_backend": getattr(app.state, "sessions_backend", "fallback")}

@app.get("/core/whoami")
async def core_whoami():
    return {"ok": True, "who": "nomis-real", "pid": os.getpid(), "cwd": os.getcwd()}

# --- process (sync) ---------------------------------------------------------
@app.post("/process")
async def process(payload: Dict[str, Any] = Body(...)):
    t0 = time.perf_counter()
    text: str = (payload.get("text") or "").strip()
    meta: Dict[str, Any] = payload.get("meta") or {}
    request_id: str = payload.get("request_id") or _rid()
    sid: Optional[str] = _ensure_session_id({"text": text, **payload})

    cached = app.state.mm.idempotency_lookup(request_id)
    if cached:
        route = cached["route"]; answer = cached["answer"]
        cmeta = cached.get("meta") or {}
        sid = sid or cmeta.get("session_id")
        try:
            REQUESTS.labels(route=route, ok="true", idempotent="true").inc()
            LATENCY.labels(route=route).observe(max(1e-6, time.perf_counter()-t0))
            TOKENS.labels(type="prompt", route=route).inc(approx_tokens(text))
            TOKENS.labels(type="completion", route=route).inc(approx_tokens(answer))
        except Exception: pass
        return JSONResponse({"ok": True,"route": route,"answer": answer,
                             "session_id": sid, "idempotent": True,"request_id": request_id})

    # запись user
    try: app.state.mm.add_entry("user", text, meta={"request_id":request_id,"session_id":sid, **meta})
    except Exception: pass

    route = app.state.scheduler.route(text, meta)
    rag = app.state.mm.search(text, top_k=meta.get("k",4), sid=sid)
    try:
        if isinstance(rag, dict) and "engine" in rag:
            MEMORY_HITS.labels(engine=rag["engine"]).inc()
    except Exception: pass
    system_prompt = app.state.deepecho.build(meta=meta, rag=rag)

    try:
        answer = app.state.model.generate(text=text, system_prompt=system_prompt, route=route)
        ok=True; reason=None
    except ModelTimeoutError:
        answer = app.state.scheduler.outline_fallback(text); ok=True; reason="timeout"; FALLBACKS.labels(reason="timeout").inc()
    except Exception:
        answer = app.state.scheduler.outline_fallback(text); ok=True; reason="error"; FALLBACKS.labels(reason="error").inc()

    try: answer = app.state.reflection.clean(answer)
    except Exception: pass
    try: app.state.mm.add_entry("assistant", answer, meta={"request_id":request_id,"route":route,"session_id":sid, **meta})
    except Exception: pass
    try: app.state.mm.idempotency_save(request_id, route, answer, meta={"session_id":sid, **meta})
    except Exception: pass

    try:
        REQUESTS.labels(route=route, ok=str(ok).lower(), idempotent="false").inc()
        LATENCY.labels(route=route).observe(max(1e-6, time.perf_counter()-t0))
        TOKENS.labels(type="prompt", route=route).inc(approx_tokens(text))
        TOKENS.labels(type="completion", route=route).inc(approx_tokens(answer))
    except Exception: pass

    body={"ok": ok,"route": route,"answer": answer,"session_id": sid,"idempotent": False,"request_id": request_id}
    if reason: body["fallback"]=reason
    return JSONResponse(body)

# --- process (SSE) ----------------------------------------------------------
@app.post("/process/sse")
async def process_sse(payload: Dict[str, Any] = Body(...)):
    text: str = (payload.get("text") or "").strip()
    meta: Dict[str, Any] = payload.get("meta") or {}
    request_id: str = payload.get("request_id") or _rid()
    sid: Optional[str] = _ensure_session_id({"text": text, **payload})

    try: min_emit_chars = int(float(os.getenv("NOMIS_SSE_MIN_EMIT_CHARS", "120")))
    except Exception: min_emit_chars = 120
    try: max_latency = float(os.getenv("NOMIS_SSE_MAX_LATENCY", "0.35"))
    except Exception: max_latency = 0.35
    strip_tags = str(os.getenv("NOMIS_SSE_STRIP_TAGS","1")).lower() not in ("0","false","no")

    def _sanitize_chunk(s: str) -> str:
        return re.sub(r"</?[^>]+>", "", s) if strip_tags else s

    cached = app.state.mm.idempotency_lookup(request_id)
    if cached:
        cmeta = cached.get("meta") or {}
        sid = sid or cmeta.get("session_id")
        async def replay():
            yield "event: nomis\ndata: ⏳ stream-start\n\n"
            yield f"data: {json.dumps({'session_id': sid}, ensure_ascii=False)}\n\n"
            chunk = _sanitize_chunk(cached.get("answer",""))
            if chunk:
                yield f"data: {json.dumps({'token': chunk}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
        return StreamingResponse(replay(), media_type="text/event-stream")

    try: app.state.mm.add_entry("user", text, meta={"request_id":request_id,"session_id":sid, **meta})
    except Exception: pass

    route = "heavy"
    rag = app.state.mm.search(text, top_k=meta.get("k",4), sid=sid)
    system_prompt = app.state.deepecho.build(meta=meta, rag=rag)

    async def streamer():
        yield "event: nomis\ndata: ⏳ stream-start\n\n"
        yield f"data: {json.dumps({'session_id': sid}, ensure_ascii=False)}\n\n"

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
                if out: yield f"data: {json.dumps({'token': out}, ensure_ascii=False)}\n\n"
            out = flush(True)
            if out: yield f"data: {json.dumps({'token': out}, ensure_ascii=False)}\n\n"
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

# --- memory (совместимость REAL) -------------------------------------------
@app.get("/memory/search")
async def memory_search(q: str, k: int=5, sid: Optional[str] = None):
    return JSONResponse({"ok": True, "hits": app.state.mm.search(q, top_k=k, sid=sid)})

@app.get("/memory/health")
async def memory_health():
    s = app.state.mm.embeddings_status()
    return JSONResponse({"ok": True, **s})

@app.post("/memory/append")
async def memory_append(payload: Dict[str, Any] = Body(...)):
    role = (payload.get("role") or "user").strip()
    text = (payload.get("text") or "").strip()
    meta = payload.get("meta") or {}
    _id = app.state.mm.add_entry(role, text, meta=meta)
    return JSONResponse({"ok": True, "id": _id})

# --- metrics ---------------------------------------------------------------
@app.get("/metrics")
async def metrics():
    ctype, payload = prom_response()
    return Response(content=payload, media_type=ctype)

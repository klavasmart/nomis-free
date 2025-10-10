from __future__ import annotations
import os, time, json, threading, uuid
from typing import Any, Dict, List, Optional
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

app = FastAPI(title="nomis-web-min")

# --- config (env) ---
LLM_URL = os.getenv("LLM_URL", "http://127.0.0.1:8010/v1").rstrip("/")
MODEL   = os.getenv("NOMIS_MODEL", "nomis")

# --- in-proc memory & idempotency cache (flat records) ---
_MEM_LOCK = threading.Lock()
_MEMORY: List[Dict[str, Any]] = []     # items: {ts, kind, role/in/out/sid}
_REQUESTS: Dict[str, Dict[str, Any]] = {}

def _remember(kind: str, payload: Dict[str, Any]) -> None:
    entry: Dict[str, Any] = {"ts": time.time(), "kind": kind}
    for k in ("role", "in", "out", "sid"):
        if k in payload:
            entry[k] = payload[k]
    if "role" not in entry and "payload" not in entry:
        entry["payload"] = dict(payload)
    with _MEM_LOCK:
        _MEMORY.append(entry)
        if len(_MEMORY) > 1000:
            del _MEMORY[: len(_MEMORY) - 1000]

# --- health/status ---
@app.get("/models/health")
def models_health() -> Dict[str, Any]:
    return {"ok": True, "models": [{"id": "coder"}]}

@app.get("/core/status")
def core_status() -> Dict[str, Any]:
    return {
        "ok": True,
        "pid": os.getpid(),
        "cwd": os.getcwd(),
        "ts": int(time.time()),
        "llm_url": LLM_URL,
        "model": MODEL,
    }

# --- memory APIs ---
@app.get("/memory/recent")
def memory_recent(n: int = 5) -> Dict[str, Any]:
    with _MEM_LOCK:
        items = list(_MEMORY[-int(n):])
    return {"ok": True, "items": items, "count": len(items)}

@app.get("/memory/search")
def memory_search(q: str, k: int = 5, session_id: Optional[str] = None) -> Dict[str, Any]:
    qq = (q or "").lower()
    hits: List[Dict[str, Any]] = []
    with _MEM_LOCK:
        for it in reversed(_MEMORY):
            text_in  = str(it.get("in")  or "").lower()
            text_out = str(it.get("out") or "").lower()
            if qq in text_in or qq in text_out:
                hits.append({kk: it.get(kk) for kk in ("ts","kind","role","in","out","sid")})
                if len(hits) >= max(1, int(k)):
                    break
    if session_id:
        filt = [h for h in hits if h.get("sid") == session_id]
        hits = filt or hits
    return {"ok": True, "items": hits}

# --- /process (echo + idempotency for tests) ---
@app.post("/process")
async def process(req: Request) -> JSONResponse:
    body = await req.json()
    text = (body.get("text") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="empty text")

    rid = body.get("request_id")
    if rid:
        prev = _REQUESTS.get(str(rid))
        if prev:
            return JSONResponse({
                "ok": True,
                "text": prev["text"],
                "session_id": prev["session_id"],
                "route": "fast",
                "context_used": {"macro":0,"short_term":0,"hits":0},
                "idempotent": True
            })

    sid = str(uuid.uuid4())
    _remember("process", {"role": "user", "in": text, "sid": sid})

    reply = f"Ответ на русском: {'pong' if text.lower()=='ping' else text}"
    _remember("process", {"role": "assistant", "out": reply, "sid": sid})

    out = {
        "ok": True,
        "text": reply,
        "session_id": sid,
        "route": "fast",
        "context_used": {"macro":0,"short_term":0,"hits":0}
    }
    if rid:
        _REQUESTS[str(rid)] = {"text": reply, "session_id": sid}
    return JSONResponse(out)

# --- /process/sse (guaranteed end) ---
@app.post("/process/sse")
async def process_sse(req: Request) -> StreamingResponse:
    body = await req.json()
    text = (body.get("text") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="empty text")

    sid = str(uuid.uuid4())
    _remember("process", {"role": "user", "in": text, "sid": sid})
    reply = "Ответ на русском: " + ("pong" if text.lower()=="ping" else text[:160])
    _remember("process", {"role": "assistant", "out": reply, "sid": sid})

    def gen():
        yield "event: start\n"
        yield "data: {}\n\n"
        yield "data: " + json.dumps({"content": reply}, ensure_ascii=False) + "\n\n"
        yield "event: done\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")

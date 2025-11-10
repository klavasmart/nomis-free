# interfaces/memory_search_router.py
from typing import Optional
from fastapi import APIRouter, Request, Query
from fastapi.responses import JSONResponse

router = APIRouter()

@router.get("/memory/search")
async def memory_search(request: Request, q: str, k: int = 5, sid: Optional[str] = Query(default=None)):
    try:
        res = request.app.state.mm.search(q, top_k=k)
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=200)

    # res expected: {"engine": "...", "hits": [ { ..., "meta": {...} } ]}
    if isinstance(res, dict) and sid:
        hits = res.get("hits") or []
        if isinstance(hits, list):
            hits = [h for h in hits if isinstance(h, dict) and ((h.get("meta") or {}).get("session_id") == sid)]
            res["hits"] = hits

    return JSONResponse({"ok": True, "hits": res})

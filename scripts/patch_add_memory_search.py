#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from pathlib import Path

fp = Path("interfaces/nomis_real_service.py")
src = fp.read_text(encoding="utf-8")

if '@app.get("/memory/search")' in src:
    print("[SKIP] /memory/search already present")
else:
    handler = """
@app.get("/memory/search")
async def memory_search(q: str, k: int = 5, sid: str = None):
    try:
        res = app.state.mm.search(q, top_k=k)
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=200)
    # res: {"engine": "...", "hits":[{..., "meta": {...}}]}
    if isinstance(res, dict) and sid:
        hits = res.get("hits") or []
        if isinstance(hits, list):
            hits = [h for h in hits if isinstance(h, dict) and ((h.get("meta") or {}).get("session_id") == sid)]
            res["hits"] = hits
    return JSONResponse({"ok": True, "hits": res})
"""
    if not src.endswith("\n"):
        src += "\n"
    src += "\n" + handler.lstrip("\n")
    fp.write_text(src, encoding="utf-8")
    print("[OK] appended /memory/search")

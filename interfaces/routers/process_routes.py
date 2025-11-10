import os
import time

import requests
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from core.memory_maintainer import add_entry, search_fts

router = APIRouter(tags=["process"])


class ProcReq(BaseModel):
    text: str
    meta: dict | None = None


def _env():
    cfg = {}
    try:
        for line in open("configs/.env", encoding="utf-8"):
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip()
    except Exception:
        pass
    return cfg


def _llm():
    cfg = _env()
    base = os.getenv("LLM_URL", cfg.get(
        "LLM_URL", "http://127.0.0.1:8010/v1")).rstrip("/")
    model = os.getenv("NOMIS_MODEL", cfg.get("NOMIS_MODEL", "nomis"))
    return base, model


@router.post("/process")
def process(req: ProcReq):
    add_entry("user", req.text, req.meta or {})
    hits = search_fts(req.text, 5)
    base, model = _llm()
    try:
        r = requests.post(
            f"{base}/chat/completions",
            json={
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content": "Кратко и по делу; опирайся на контекст, если уместно.",
                    },
                    {
                        "role": "user",
                        "content": "Контекст:\n"
                        + "\n\n".join(h["text"][:600] for h in hits)
                        + f"\n\nВопрос: {req.text}",
                    },
                ],
                "temperature": 0.3,
                "max_tokens": 512,
            },
            timeout=60,
        )
        ans = (
            r.json()["choices"][0]["message"]["content"]
            if r.ok
            else f"(fallback) LLM error {r.status_code}: {r.text[:160]}"
        )
    except Exception:
        clues = [h["text"][:200] for h in hits][:2]
        ans = (
            "(fallback без модели)\n"
            + "\n".join(clues)
            + "\n— запусти модель: ./scripts/run_llama.sh"
        )
    add_entry("assistant", ans, {"route": "sync"})
    return {"ok": True, "route": "sync", "text": ans}


@router.post("/process/sse")
def process_sse(req: ProcReq):
    add_entry("user", req.text, req.meta or {})
    hits = search_fts(req.text, 5)
    base, model = _llm()

    def gen():
        yield "event: nomis\ndata: ⏳ stream-start\n\n"
        try:
            r = requests.post(
                f"{base}/chat/completions",
                json={
                    "model": model,
                    "messages": [
                        {
                            "role": "system",
                            "content": "Кратко и по делу; опирайся на контекст, если уместно.",
                        },
                        {
                            "role": "user",
                            "content": "Контекст:\n"
                            + "\n\n".join(h["text"][:600] for h in hits)
                            + f"\n\nВопрос: {req.text}",
                        },
                    ],
                    "temperature": 0.3,
                    "max_tokens": 768,
                },
                timeout=60,
            )
            ans = (
                r.json()["choices"][0]["message"]["content"]
                if r.ok
                else f"(fallback) LLM error {r.status_code}: {r.text[:160]}"
            )
        except Exception:
            clues = [h["text"][:200] for h in hits][:3]
            ans = (
                "(fallback без модели)\n"
                + "\n".join(clues)
                + "\n— запусти модель: ./scripts/run_llama.sh"
            )
        for i in range(0, len(ans), 200):
            yield f"data: {ans[i : i + 200]}\n\n"
            time.sleep(0.02)
        yield "event: nomis\ndata: ✅ stream-end\n\n"
        add_entry("assistant", ans, {"route": "sse"})

    return StreamingResponse(gen(), media_type="text/event-stream")

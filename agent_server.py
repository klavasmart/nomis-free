#!/usr/bin/env python3
# agent_server.py — FastAPI agent wrapper for Nomis с MemoryProxy, FAISS и macro-summaries
import logging
import os
import shlex
import subprocess
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from core.memory_proxy import MemoryProxy

ROOT = Path(__file__).resolve().parents[1]
LOG = logging.getLogger("nomis.agent")
logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")

# Configurable via env
LLAMA_BIN = os.environ.get(
    "NOMIS_LLAMA_BIN", str(ROOT / "llama.cpp" / "build" / "bin" / "llama-run")
)
MODEL_PATH = os.environ.get("NOMIS_MODEL_PATH", str(
    ROOT / "models" / "heavy_model" / "model.gguf"))
LLM_TIMEOUT = int(os.environ.get("NOMIS_LLM_TIMEOUT", "300"))  # seconds
LLM_THREADS = int(os.environ.get("NOMIS_LLM_THREADS", "4"))
LLM_TEMP = float(os.environ.get("NOMIS_LLM_TEMP", "0.8"))

app = FastAPI(title="Nomis Agent")

# MemoryProxy
memory_proxy = MemoryProxy()


class Query(BaseModel):
    text: str | None = None
    prompt: str | None = None
    context: list[str] | None = None


def _call_llama_cli(prompt: str) -> str:
    if not Path(LLAMA_BIN).exists() or not Path(MODEL_PATH).exists():
        raise RuntimeError(
            f"LLAMA binary or model missing: {LLAMA_BIN} / {MODEL_PATH}")
    cmd = [
        LLAMA_BIN,
        "--threads",
        str(LLM_THREADS),
        "--temp",
        str(LLM_TEMP),
        MODEL_PATH,
        "-p",
        prompt,
    ]
    LOG.info("Calling LLM CLI: %s", " ".join(shlex.quote(p) for p in cmd))
    try:
        proc = subprocess.run(cmd, capture_output=True,
                              text=True, timeout=LLM_TIMEOUT)
        out = (proc.stdout or proc.stderr or "").strip()
        if proc.returncode != 0:
            LOG.warning("LLM CLI exited %s", proc.returncode)
        return out
    except subprocess.TimeoutExpired:
        raise RuntimeError("LLM CLI timeout")
    except Exception as e:
        raise RuntimeError(f"LLM CLI call error: {e}")


@app.post("/ask")
def ask(q: Query):
    user_text = q.text or q.prompt or ""
    LOG.info("Received /ask text=%s", user_text[:200])

    # 1) Direct answer via MemoryProxy (Fast-Path)
    direct = memory_proxy.try_direct_answer(user_text)
    if direct:
        LOG.info("Fast-Path direct answer found")
        return {"answer": direct}

    # 2) Build prompt for Heavy-Path
    prompt = memory_proxy.assemble_prompt(user_text, q.context)

    # 3) Call LLM CLI (Heavy-Path)
    try:
        answer = _call_llama_cli(prompt)
    except Exception as e:
        LOG.exception("LLM error: %s", e)
        raise HTTPException(status_code=502, detail=f"LLM error: {e}")

    # 4) Save QA pair into short-term memory
    try:
        short_term = memory_proxy.load_json(memory_proxy.short_term_path)
        short_term.append({"user": user_text, "text": answer})
        if len(short_term) > 50:  # keep buffer reasonable
            short_term = short_term[-50:]
        memory_proxy.save_json(memory_proxy.short_term_path, short_term)
    except Exception as e:
        LOG.warning("Failed to save short-term memory: %s", e)

    LOG.info("Returning Heavy-Path answer (len=%d)", len(answer))
    return {"answer": answer}


# Health endpoints
@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/ready")
async def ready():
    checks = {"memory": False, "llama_cli": False}
    try:
        checks["memory"] = memory_proxy is not None
    except Exception:
        checks["memory"] = False
    checks["llama_cli"] = Path(
        LLAMA_BIN).exists() and Path(MODEL_PATH).exists()
    return {"ready": all(checks.values()), "checks": checks}

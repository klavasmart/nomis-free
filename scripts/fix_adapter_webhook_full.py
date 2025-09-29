import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
t = ROOT / "interfaces" / "adapter_webhook.py"
orig = t.read_text(encoding="utf-8")

new = """\
from fastapi import FastAPI, APIRouter
import os
import json
import time
import pathlib
import requests
import yaml

app = FastAPI()

# ----------------- LLM health helpers -----------------
def _load_llm_cfg():
    base = os.getenv("LLM_BASE")
    model = os.getenv("NOMIS_MODEL")
    # читаем правильный путь: config/service_config.yaml
    cfg_path = pathlib.Path(__file__).resolve().parents[1] / "config" / "service_config.yaml"
    if (not base or not model) and cfg_path.exists():
        try:
            cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        except Exception:
            cfg = {}
        # поддержка обеих возможных схем
        base = base or (cfg.get("llm", {}) or cfg.get("service", {})).get("base_url") or (cfg.get("service", {}) or {}).get("llm_url")
        model = model or (cfg.get("llm", {}) or cfg.get("service", {})).get("model") or (cfg.get("service", {}) or {}).get("model_name")
    return (base or "http://127.0.0.1:8010/v1"), (model or "nomis")

def llm_quick_ping(timeout=15):
    base, model = _load_llm_cfg()
    url = f"{base.rstrip('/')}/chat/completions"
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "ping"}],
        "max_tokens": 1,
        "temperature": 0,
        "stream": False,
    }
    r = requests.post(url, json=payload, timeout=timeout)
    r.raise_for_status()
    return True

# ----------------- Routers -----------------
health_router = APIRouter()
core_router = APIRouter(prefix="/core")
memory_router = APIRouter(prefix="/memory")

@health_router.get("/models/health")
def models_health():
    try:
        llm_quick_ping(timeout=15)
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@core_router.get("/status")
def core_status():
    base, model = _load_llm_cfg()
    cfg_path = pathlib.Path(__file__).resolve().parents[1] / "config" / "service_config.yaml"
    return {
        "ok": True,
        "service": "nomis-web",
        "pid": os.getpid(),
        "cwd": str(pathlib.Path.cwd()),
        "time": int(time.time()),
        "llm": {"base_url": base, "model": model},
        "config": {
            "service_config_yaml": str(cfg_path),
            "exists": cfg_path.exists(),
        },
    }

@memory_router.get("/health")
def memory_health():
    root = pathlib.Path(__file__).resolve().parents[1]
    sqlite_path = root / "memory" / "retrieval.sqlite"
    faiss_path = root / "memory" / "retrieval_index.faiss"
    jsonl_path = root / "storage" / "entries.jsonl"
    detail = {
        "retrieval_sqlite": {"path": str(sqlite_path), "exists": sqlite_path.exists()},
        "retrieval_faiss": {"path": str(faiss_path), "exists": faiss_path.exists()},
        "entries_jsonl": {"path": str(jsonl_path), "exists": jsonl_path.exists()},
    }
    ok = any(v["exists"] for v in detail.values())
    return {"ok": ok, "detail": detail}

# ----------------- (опционально) Webhook stub как было -----------------
RESULT_FILE = "results/adapter_webhook_result.txt"
def _import_schedule_response():
    try:
        from core.response_scheduler import schedule_response as _sr
        return _sr
    except Exception as e:
        def _stub(*args, **kwargs):
            return {"status": "skipped", "error": str(e)}
        return _stub
schedule_response = _import_schedule_response()

def handle_webhook(payload):
    schedule_response(str(payload))
    msg = "Webhook stub executed"
    print(msg)
    pathlib.Path(RESULT_FILE).parent.mkdir(parents=True, exist_ok=True)
    with open(RESULT_FILE, "w") as f:
        f.write(msg)

# ----------------- include routers (в самом конце!) -----------------
app.include_router(health_router)
app.include_router(core_router)
app.include_router(memory_router)

if __name__ == "__main__":
    handle_webhook({"event": "test"})
"""
# если файл уже идентичен — не трогаем
if orig.strip() == new.strip():
    print("[i] adapter_webhook.py already up-to-date")
else:
    backup = t.with_suffix(".py.bak_fullfix")
    backup.write_text(orig, encoding="utf-8")
    t.write_text(new, encoding="utf-8")
    print(f"[ok] adapter_webhook.py replaced, backup -> {backup}")

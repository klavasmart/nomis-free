import pathlib
import re

P = pathlib.Path("interfaces/adapter_webhook.py")
s = P.read_text(encoding="utf-8")


def ensure_imports(src: str) -> str:
    if "from fastapi import FastAPI, APIRouter, Request" not in src:
        src = src.replace(
            "from fastapi import FastAPI, APIRouter",
            "from fastapi import FastAPI, APIRouter, Request",
        )
    if "import yaml" not in src:
        src = src.replace(
            "import os, json, time, pathlib, requests",
            "import os, json, time, pathlib, requests, yaml",
        )
    return src


def add_threshold_loader(src: str) -> str:
    if "_load_thresholds()" in src:
        return src
    block = """

# ----------------- Thresholds helper -----------------
def _load_thresholds():
    cfg_path = pathlib.Path(__file__).resolve().parents[1] / "config" / "thresholds.yaml"
    d = {}
    if cfg_path.exists():
        try:
            d = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        except Exception:
            d = {}
    # sane defaults
    d.setdefault("fast_path_max_chars", 64)
    d.setdefault("heavy_keywords", ["план","архитектур","пайплайн","pipeline","rag","метрик","metrics"])
    d.setdefault("force_heavy_min_len", 80)
    return d
"""
    # перед блоком роутеров вставим
    pos = src.find("# ----------------- Routers -----------------")
    return src[:pos] + block + src[pos:] if pos != -1 else src + block


def patch_process_route(src: str) -> str:
    # вырежем старый /process
    src = re.sub(
        r'\n@app\.post\("/process"\)[\s\S]*?(?=\n@\w+|^\Z)', "\n", src, flags=re.M)
    # вставим новый /process сразу перед include_router
    ins_pos = src.rfind("app.include_router(")
    if ins_pos == -1:
        ins_pos = len(src)
    block = """

@app.post("/process")
async def process(payload: dict):
    text = (payload or {}).get("text") or ""
    meta = (payload or {}).get("meta") or {}

    # загрузим конфиги
    base, model = _load_llm_cfg()
    thr = _load_thresholds()

    # ленивая загрузка планировщика и памяти
    try:
        from core.response_scheduler import ResponseScheduler
        from core.memory_maintainer import MemoryMaintainer
        service_cfg = {"service": {"llm_url": base, "model_name": model}}
        sched = ResponseScheduler(service_cfg, thr, MemoryMaintainer())
    except Exception as e:
        # если core не готов — просто вернём короткий ответ
        return {"ok": True, "route": "fast", "text": "Я на связи. Сформулируй задачу."}

    # базовая маршрутизация
    route = sched.route(text, meta)

    # форсируем heavy по длине/ключевым словам (страховка от ошибок в конфиге)
    tnorm = (text or "").strip()
    tl = tnorm.lower()
    if route == "fast":
        force_min = int(thr.get("force_heavy_min_len", 80))
        hw = [str(x).lower() for x in thr.get("heavy_keywords", []) or []]
        if len(tnorm) >= force_min or any(k in tl for k in hw):
            route = "heavy"

    # выполнение
    if route == "heavy":
        out = sched.heavy(tnorm, meta)
    else:
        out = sched.fast(tnorm, meta)

    return {"ok": True, "route": route, "text": out}

# отладка маршрута (не требует LLM): вернёт route и параметры
@core_router.post("/route_probe")
def route_probe(payload: dict):
    text = (payload or {}).get("text") or ""
    meta = (payload or {}).get("meta") or {}
    base, model = _load_llm_cfg()
    thr = _load_thresholds()
    try:
        from core.response_scheduler import ResponseScheduler
        from core.memory_maintainer import MemoryMaintainer
        service_cfg = {"service": {"llm_url": base, "model_name": model}}
        sched = ResponseScheduler(service_cfg, thr, MemoryMaintainer())
        route = sched.route(text, meta)
        return {
            "ok": True,
            "route": route,
            "fast_max": sched.fast_max,
            "heavy_keywords": sched.heavy_keywords,
            "force_heavy_min_len": thr.get("force_heavy_min_len", 80),
            "text_len": len((text or "").strip())
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}
"""
    return src[:ins_pos] + block + src[ins_pos:]


s = ensure_imports(s)
s = add_threshold_loader(s)
s = patch_process_route(s)
P.write_text(s, encoding="utf-8")
print("[ok] adapter_webhook /process patched + /core/route_probe added")

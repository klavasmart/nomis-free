import os
import sys

if os.getenv("NOMIS_DISABLE_WEBHOOK", "0").lower() in ("1", "true", "yes"):
    print("[adapter_webhook] disabled by NOMIS_DISABLE_WEBHOOK", flush=True)
    sys.exit(0)

import json
import logging
import os
import pathlib
import time

from fastapi import APIRouter, FastAPI, HTTPException, Request
from starlette.responses import StreamingResponse

try:
    import yaml  # type: ignore
except Exception:  # pragma: no cover
    yaml = None

from core.architect_grain import ArchitectGrain
from interfaces.nomis_service import (
    NomisHTTPError as LegacyNomisHTTPError,
)
from interfaces.nomis_service import (
    _process_payload as _legacy_process_payload,
)

app = FastAPI()
core_router = APIRouter(prefix="/core")
health_router = APIRouter()
memory_router = APIRouter(prefix="/memory")
ark_router = APIRouter(prefix="/ark")

ROOT = pathlib.Path(__file__).resolve().parents[1]
logger = logging.getLogger(__name__)


def _strip_stream_tags(x: str) -> str:
    import re

    if not x:
        return x
    # типовые ярлыки разных форматов
    tags = r"user|assistant|human|inst|instr|sys|system|context|prompt|input|output|assistant_reply"
    patterns = [
        rf"\[/?(?:{tags})\]",  # [USER], [/CONTEXT], [ASSISTANT]
        rf"<<\s*/?\s*(?:{tags})\s*>>",  # <<HUMAN>>, <</USER>>
        rf"</?\s*(?:{tags})\s*>",  # <INST>, </SYSTEM>
        r"</?s>",  # <s> </s>
        r"<\|im_start\|>|<\|im_end\|>",  # chatml (<|im_start|>, <|im_end|)
        r"^\s*(?:HUMAN|ASSISTANT|USER|SYSTEM)\s*:?\s*",  # префиксы строк
        r"\[[a-z]{2,15}\]",  # одиночные ярлыки: [web], [aside] и т.п.
    ]
    for pat in patterns:
        x = re.sub(pat, "", x, flags=re.I | re.M)
    x = re.sub(r"\s{2,}", " ", x)
    return x.strip()


SANITIZE_STREAM = os.getenv("NOMIS_SSE_STRIP_TAGS", "0") not in (
    "0", "", "false", "False")


def _strip_stream_tags(x: str) -> str:
    import re

    # убираем маркеры: [USER], [/CONTEXT], <<HUMAN>>, <INST>, </s>, chatml и пр.
    tags = r"user|assistant|human|inst|instr|sys|system|context|prompt|input|output|assistant_reply"
    patterns = [
        rf"\[/?(?:{tags})\]",  # [USER], [/CONTEXT]
        rf"<<\s*/?\s*(?:{tags})\s*>>",  # <<HUMAN>>, <</USER>>
        rf"</?\s*(?:{tags})\s*>",  # <INST>, </SYSTEM>
        r"</?s>",  # <s> </s>
        r"<\|im_start\|>|<\|im_end\|>",  # chatml
        # префиксы в начале строк
        r"^\s*(?:HUMAN|ASSISTANT|USER|SYSTEM)\s*:?\s*",
    ]
    for pat in patterns:
        x = re.sub(pat, "", x, flags=re.I | re.M)
    x = re.sub(r"\s{2,}", " ", x)  # схлопываем лишние пробелы
    return x.strip()


def _outline_text(query: str) -> str:
    goal = query if len(query) <= 200 else query[:200] + "…"
    bullets = [
        f"- Цель: {goal or 'не указана'}",
        "- Входы: пользовательский запрос, релевантные хиты памяти, последние сообщения.",
        "- Пайплайн: интерфейс → планировщик → контекст → модель → рефлексия → запись в память.",
        "- Метрики: latency_fast/heavy, recall@k, persona_match, hallucination_rate.",
        "- Риски: эхо-ответ, перегруз контекста, рассинхронизация индексов.",
        "- Next: проверить heavy на 2–3 реальных кейсах и зафиксировать метрики.",
    ]
    return "\n".join(bullets)


def _outline_stream(query: str):
    for line in _outline_text(query).splitlines():
        yield line + "\n"


# ----------------- LLM health helpers -----------------
def _load_llm_cfg():
    base = os.getenv("LLM_URL") or os.getenv(
        "OPENAI_BASE_URL") or os.getenv("LLM_BASE")
    model = os.getenv("NOMIS_MODEL")
    cfg_path = ROOT / "config" / "service_config.yaml"
    cfg = {}
    if cfg_path.exists():
        try:
            text = cfg_path.read_text(encoding="utf-8")
            if yaml is not None:
                cfg = yaml.safe_load(text) or {}
            else:
                cfg = json.loads(text)
        except Exception:
            cfg = {}
    svc = cfg.get("service", {}) or {}
    base = (base or svc.get("llm_url")
            or "http://127.0.0.1:8010/v1").strip().rstrip("/")
    if not base.endswith("/v1"):
        base = base + "/v1"
    model = (model or svc.get("model_name") or "nomis").strip()
    return base, model


def llm_quick_ping(timeout=5):
    import requests

    base, _ = _load_llm_cfg()
    url = f"{base}/models"
    r = requests.get(url, timeout=timeout)
    r.raise_for_status()
    return True


def _load_thresholds():
    p = ROOT / "config" / "thresholds.yaml"
    d = {}
    if p.exists():
        try:
            text = p.read_text(encoding="utf-8")
            if yaml is not None:
                d = yaml.safe_load(text) or {}
            else:
                d = json.loads(text)
        except Exception:
            d = {}
    d.setdefault("fast_path_max_chars", 64)
    d.setdefault("search_top_k", 4)
    d.setdefault("max_hit_chars", 400)
    d.setdefault(
        "heavy_keywords",
        [
            "план",
            "архитектур",
            "архитектура",
            "пайплайн",
            "pipeline",
            "rag",
            "метрик",
            "метрики",
            "metrics",
            "проект",
        ],
    )
    return d


@health_router.get("/models/health")
def models_health():
    try:
        llm_quick_ping(timeout=15)
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@health_router.get("/ready")
def ready():
    base, model = _load_llm_cfg()
    basics = {
        "ts": int(time.time()),
        "cwd": str(ROOT),
    }
    return {"ok": True, "basics": basics, "llm_url": base, "model": model}


@core_router.get("/status")
def core_status():
    try:
        base, model = _load_llm_cfg()
        cfg_path = ROOT / "config" / "service_config.yaml"
        return {
            "ok": True,
            "service": "nomis-web",
            "pid": os.getpid(),
            "cwd": str(ROOT),
            "time": int(time.time()),
            "llm_url": base,
            "model": model,
            "llm": {"base_url": base, "model": model},
            "config": {"service_config_yaml": str(cfg_path), "exists": cfg_path.exists()},
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


@core_router.get("/whoami")
def core_whoami():
    p = ROOT / "core" / "persona.yaml"
    data = {}
    if p.exists():
        try:
            text = p.read_text(encoding="utf-8")
            if yaml is not None:
                data = yaml.safe_load(text) or {}
            else:
                data = json.loads(text)
        except Exception:
            data = {}
    name = data.get("name") or data.get("title") or "Nomis"
    return {
        "ok": True,
        "name": name,
        "style": data.get("style", {}),
        "path": str(p),
        "exists": p.exists(),
    }


@memory_router.get("/health")
def memory_health():
    sqlite_path = ROOT / "memory" / "retrieval.sqlite"
    faiss_path = ROOT / "memory" / "retrieval_index.faiss"
    jsonl_path = ROOT / "storage" / "entries.jsonl"
    detail = {
        "retrieval_sqlite": {"path": str(sqlite_path), "exists": sqlite_path.exists()},
        "retrieval_faiss": {"path": str(faiss_path), "exists": faiss_path.exists()},
        "entries_jsonl": {"path": str(jsonl_path), "exists": jsonl_path.exists()},
    }
    ok = any(v["exists"] for v in detail.values())
    return {"ok": ok, "detail": detail}


@memory_router.post("/append")
def memory_append(entry: dict):
    jsonl_path = ROOT / "storage" / "entries.jsonl"
    jsonl_path.parent.mkdir(parents=True, exist_ok=True)
    with jsonl_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return {"ok": True, "path": str(jsonl_path), "size_bytes": jsonl_path.stat().st_size}


@memory_router.get("/search")
def memory_search(q: str, k: int = 4):
    from core.memory_maintainer import MemoryMaintainer

    mem = MemoryMaintainer()
    hits = mem.search(q, top_k=max(1, int(k)))
    return {"ok": True, "hits": hits}


@ark_router.post("/chat")
def ark_chat(payload: dict):
    text = (payload or {}).get("text")
    if not isinstance(text, str) or not text.strip():
        return {"ok": False, "error": "Field 'text' is required"}
    outline = _outline_text(text.strip())
    return {"ok": True, "final": outline, "text": outline}


# ----------------- Process (fast/heavy) + SSE -----------------

# ---------- Core orchestrator singleton ----------
_architect: ArchitectGrain | None = None


def _get_architect() -> ArchitectGrain | None:
    global _architect
    if _architect is not None:
        return _architect
    try:
        _architect = ArchitectGrain()
    except Exception:
        logger.exception("Failed to initialise ArchitectGrain")
        _architect = None
    return _architect


# ---------- SSE coalescing controls ----------
SSE_MIN_EMIT = int(os.getenv("NOMIS_SSE_MIN_EMIT_CHARS", "64"))
SSE_MAX_LATENCY = float(os.getenv("NOMIS_SSE_MAX_LATENCY", "0.30"))
SSE_STRIP_TAGS = os.getenv("NOMIS_SSE_STRIP_TAGS", "0") not in {
                           "0", "false", "False", ""}


def _strip_stream_tags(x: str) -> str:
    import re

    # Удаляем служебные метки разных форматов
    patterns = [
        r"\[(?:user|assistant|human|inst|sys|system)\]",  # [USER]
        r"<<\s*(?:user|assistant|human|inst|sys|system)\s*>>",  # <<HUMAN>>
        r"</?s>",  # <s> </s>
        r"</?\|?im_start\|?>",  # chatml метки
        # префиксы в начале строки
        r"^(?:HUMAN|ASSISTANT|USER|SYSTEM)\s*:?\s*",
    ]
    for pat in patterns:
        x = re.sub(pat, "", x, flags=re.I | re.M)
    x = re.sub(r"\s{2,}", " ", x)
    return x.strip()


def _coalesce_iter(src_iter):
    """Склеивает токены в фразы.
    Флашим по приоритету:
      1) встретили конец предложения ([.!?…]) и длина >= SSE_MIN_EMIT;
      2) длина > 2*SSE_MIN_EMIT — флашим без пунктуации, чтобы не виснуть на длинных абзацах;
      3) если с момента последнего флаша прошло >= SSE_MAX_LATENCY и длина >= SSE_MIN_EMIT/2 — мягкий тайм-аут.
    Опционально чистим служебные теги (NOMIS_SSE_STRIP_TAGS=1).
    """
    import re as _re
    import time

    buf, size = [], 0
    last = time.time()
    end_sentence = _re.compile(r"[.!?…](?:\s|$)")

    def flush_ready(now: float) -> bool:
        text = "".join(buf)
        if not text:
            return False
        if end_sentence.search(text) and size >= SSE_MIN_EMIT:
            return True
        if size > 2 * SSE_MIN_EMIT:
            return True
        if (now - last) >= SSE_MAX_LATENCY and size >= max(8, SSE_MIN_EMIT // 2):
            return True
        return False

    for ch in src_iter:
        if not ch:
            continue
        buf.append(ch)
        size += len(ch)
        now = time.time()
        if flush_ready(now):
            out = "".join(buf)
            if SSE_STRIP_TAGS:
                out = _strip_stream_tags(out)
            if out:
                yield out
            buf.clear()
            size = 0
            last = now
    if size > 0:
        out = "".join(buf)
        if SSE_STRIP_TAGS:
            out = _strip_stream_tags(out)
        if out:
            yield out


def _direct_stream_fallback(query: str):
    """Прямой стрим в LLM (минимальный промпт) — когда heavy-цепочка не дала ни одного чанка."""
    try:
        from core.model_adapter import ModelAdapter

        base, model = _load_llm_cfg()
        adapter = ModelAdapter(base, model=model)
        msgs = [
            {"role": "system", "content": "Ты ассистент Nomis."},
            {"role": "user", "content": query},
        ]
        return adapter.stream(msgs, temperature=0.35, max_tokens=768)
    except Exception:
        logger.exception("direct stream fallback failed")
        return iter(())


# ---------- /process ----------
@app.post("/process")
async def process(req: Request):
    try:
        payload = await req.json()
    except Exception:
        payload = {}
    try:
        return _legacy_process_payload(payload)
    except LegacyNomisHTTPError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
    except Exception as exc:
        logger.exception("/process handler failed", extra={"payload": payload})
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# ---------- /process/sse ----------
@app.post("/process/sse")
async def process_sse(req: Request):
    """
    Стрим HeavyPath: если LLM умеет stream — отдаём куски; иначе — outline.
    Сверху коалесим токены в фразы (NOMIS_SSE_MIN_EMIT_CHARS / NOMIS_SSE_MAX_LATENCY).
    """
    try:
        data = await req.json()
    except Exception:
        data = {}
    text = (data.get("text") or "").strip()
    meta = data.get("meta") or {}

    arch = _get_architect()

    def _sse_outline():
        yield "event: nomis\n"
        yield "data: ⏳ stream-start\n\n"
        for line in _outline_text(text).splitlines():
            yield f"data: {line}\n\n"
        yield "event: end\n"
        yield "data: [DONE]\n\n"

    if arch is None or not text:
        return StreamingResponse(
            _sse_outline(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    try:
        streaming = arch.process_rich(text, stream=True, meta=meta)
    except Exception:
        logger.exception(
            "Nomis streaming pipeline failed (construct)", extra={"text": text, "meta": meta}
        )
        return StreamingResponse(
            _sse_outline(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    async def event_stream():
        yielded_any = False
        try:
            yield "event: nomis\n"
            yield "data: ⏳ stream-start\n\n"

            # основной поток (через оркестратор)
            for payload in _coalesce_iter(streaming.iter_text()):
                if not payload:
                    continue
                yielded_any = True
                payload = payload.rstrip("\n")
                logger.debug(
                    "SSE chunk sent", extra={"length": len(payload), "preview": payload[:120]}
                )
                payload = _strip_stream_tags(
                    payload) if SANITIZE_STREAM else payload
                yield f"data: {payload}\n\n"

            # если ничего не пришло — прямой фолбэк в модель
            if not yielded_any:
                for payload in _coalesce_iter(_direct_stream_fallback(text)):
                    if not payload:
                        continue
                    yielded_any = True
                    yield f"data: {payload.rstrip()}\n\n"

            # совсем пусто — отдаём outline
            if not yielded_any:
                for line in _outline_text(text).splitlines():
                    yield f"data: {line}\n\n"

            yield "event: end\n"
            yield "data: [DONE]\n\n"

        except Exception:
            logger.exception("SSE stream iterator failed",
                             extra={"text": text, "meta": meta})
            yield "event: nomis\n"
            yield "data: ⏳ stream-start\n\n"
            for line in _outline_text(text).splitlines():
                yield f"data: {line}\n\n"
            yield "event: end\n"
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# Routers (внизу)
app.include_router(core_router)
app.include_router(health_router)
app.include_router(memory_router)
app.include_router(ark_router)

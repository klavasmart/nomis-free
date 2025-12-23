# core/config.py
from __future__ import annotations

import hashlib
import json
import os
import pathlib
from collections.abc import Iterator
from typing import Any

# ---- optional YAML ----------------------------------------------------------
try:
    import yaml  # type: ignore
except Exception:  # pragma: no cover - optional dependency
    yaml = None

# ---- roots & helpers --------------------------------------------------------
ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read_text(p: pathlib.Path) -> str:
    try:
        return p.read_text(encoding="utf-8")
    except Exception:
        return ""


def _read_yaml_or_json(p: pathlib.Path) -> dict[str, Any]:
    if not p.exists():
        return {}
    text = _read_text(p)
    if not text.strip():
        return {}
    if yaml is not None:
        try:
            obj = yaml.safe_load(text)
            return obj or {}
        except Exception:
            pass
    # fallback: try JSON
    try:
        obj = json.loads(text)
        return obj or {}
    except Exception:
        return {}


def _env_bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    v = v.strip().lower()
    return v in ("1", "true", "yes", "on")


def _env_int(name: str, default: int) -> int:
    v = os.getenv(name)
    if v is None or not v.strip():
        return default
    try:
        return int(float(v))
    except Exception:
        return default


def _env_float(name: str, default: float) -> float:
    v = os.getenv(name)
    if v is None or not v.strip():
        return default
    try:
        return float(v)
    except Exception:
        return default


def _env_list(name: str, default: list[str]) -> list[str]:
    v = os.getenv(name)
    if v is None or not v.strip():
        return default
    parts = [x.strip() for x in v.split(",")]
    return [x for x in parts if x]


def _abspath(rel: str | os.PathLike[str]) -> str:
    p = pathlib.Path(rel)
    if not p.is_absolute():
        p = ROOT / p
    return str(p)


# ---- streaming wrapper (как было) ------------------------------------------
class StreamingLLMResponse:
    """Небольшая обёртка над генератором токенов/фрагментов."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        stream: Any = None
        if args:
            stream = args[0]
        stream = kwargs.get("iter_text", stream)
        stream = kwargs.get("iterator", stream)
        if stream is None:
            raise ValueError("StreamingLLMResponse requires iterator")
        self._stream_source = stream

    def iter_text(self) -> Iterator[str]:
        stream = self._stream_source
        iterator = stream() if callable(stream) else stream
        return iter(iterator)


# ---- public loaders ---------------------------------------------------------
def load_service_config() -> dict[str, Any]:
    """
    Истина:
      - config/service_config.yaml:
          service.llm_url: "http://127.0.0.1:8010/v1"
          service.model_name: "nomis"
          service.port: 8090   # необязательно, но полезно для /core/status
      - ENV overrides:
          LLM_URL / OPENAI_BASE_URL, NOMIS_MODEL, NOMIS_PORT
          NOMIS_SSE_MIN_EMIT_CHARS, NOMIS_SSE_MAX_LATENCY, NOMIS_SSE_STRIP_TAGS
    """
    cfg = _read_yaml_or_json(ROOT / "config" / "service_config.yaml")
    svc = dict(cfg.get("service") or {})

    # базовые
    base = (
        os.getenv("LLM_URL")
        or os.getenv("OPENAI_BASE_URL")
        or svc.get("llm_url")
        or "http://127.0.0.1:8010/v1"
    )
    model = os.getenv("NOMIS_MODEL") or svc.get("model_name") or "nomis"
    port = _env_int("NOMIS_PORT", int(svc.get("port") or 8090))

    # SSE-настройки (используются веб-слоем, но отдаём тут для /core/status)
    sse = dict(cfg.get("sse") or {})
    sse_min_emit = _env_int("NOMIS_SSE_MIN_EMIT_CHARS",
                            int(sse.get("min_emit_chars") or 80))
    sse_max_lat = _env_float("NOMIS_SSE_MAX_LATENCY",
                             float(sse.get("max_latency") or 0.35))
    sse_strip = _env_bool("NOMIS_SSE_STRIP_TAGS",
                          bool(sse.get("strip_tags") or True))

    # пути (для удобной диагностики)
    paths = {
        "entries_jsonl": _abspath("storage/entries.jsonl"),
        "sqlite_db": _abspath("memory/retrieval.sqlite"),
        "faiss_index": _abspath("memory/retrieval_index.faiss"),
        "faiss_meta": _abspath("memory/retrieval_meta.json"),
        "short_term": _abspath("memory/short_term.json"),
        "macro_summaries": _abspath("memory/macro_summaries.json"),
        "static_dir": _abspath("static"),
        "logs_dir": _abspath("logs"),
    }

    out = {
        "service": {
            "llm_url": str(base).rstrip("/"),
            "model_name": str(model),
            "port": port,
        },
        "sse": {
            "min_emit_chars": sse_min_emit,
            "max_latency": sse_max_lat,
            "strip_tags": sse_strip,
        },
        "paths": paths,
    }
    return out


def load_thresholds() -> dict[str, Any]:
    """
    Читает config/thresholds.yaml и применяет ENV-override.
    Поддерживаемые ENV:
      NOMIS_FORCE_HEAVY            (0/1)
      NOMIS_FAST_PATH_MAX_CHARS    (int)
      NOMIS_FORCE_HEAVY_MIN_LEN    (int)
      NOMIS_SEARCH_TOP_K           (int)
      NOMIS_RAG_CONTEXT_CHARS      (int)
      NOMIS_MAX_HIT_CHARS          (int)
      NOMIS_MAX_CONTEXT_ITEMS      (int)
      NOMIS_HEAVY_KEYWORDS         (comma-separated)
    """
    th = _read_yaml_or_json(ROOT / "config" / "thresholds.yaml")

    # defaults (разумные)
    fast_path_max_chars = int(th.get("fast_path_max_chars") or 64)
    force_heavy_min_len = int(th.get("force_heavy_min_len") or 120)
    search_top_k = int(th.get("search_top_k") or 5)
    rag_context_chars = int(th.get("rag_context_chars") or 1200)
    max_hit_chars = int(th.get("max_hit_chars") or 300)
    max_context_items = int(th.get("max_context_items") or 3)
    heavy_keywords = list(th.get("heavy_keywords") or [])

    # ENV overrides
    fast_path_max_chars = _env_int(
        "NOMIS_FAST_PATH_MAX_CHARS", fast_path_max_chars)
    force_heavy_min_len = _env_int(
        "NOMIS_FORCE_HEAVY_MIN_LEN", force_heavy_min_len)
    search_top_k = _env_int("NOMIS_SEARCH_TOP_K", search_top_k)
    rag_context_chars = _env_int("NOMIS_RAG_CONTEXT_CHARS", rag_context_chars)
    max_hit_chars = _env_int("NOMIS_MAX_HIT_CHARS", max_hit_chars)
    max_context_items = _env_int("NOMIS_MAX_CONTEXT_ITEMS", max_context_items)
    force_heavy = _env_bool("NOMIS_FORCE_HEAVY", bool(
        th.get("force_heavy") or False))

    extra_keywords = _env_list("NOMIS_HEAVY_KEYWORDS", [])
    if extra_keywords:
        heavy_keywords = list({*heavy_keywords, *extra_keywords})

    # нормализация типов/значений
    heavy_keywords = [str(k) for k in heavy_keywords if str(k).strip()]
    if fast_path_max_chars < 0:
        fast_path_max_chars = 0
    if force_heavy_min_len < 0:
        force_heavy_min_len = 0
    if search_top_k <= 0:
        search_top_k = 1

    return {
        "fast_path_max_chars": fast_path_max_chars,
        "force_heavy_min_len": force_heavy_min_len,
        "search_top_k": search_top_k,
        "rag_context_chars": rag_context_chars,
        "max_hit_chars": max_hit_chars,
        "max_context_items": max_context_items,
        "heavy_keywords": heavy_keywords,
        "force_heavy": force_heavy,
    }


def load_persona() -> dict[str, Any]:
    """
    Предпочитаем YAML-персону (как в спецификации), фолбэк — persona_meta.json.
    """
    yml = ROOT / "core" / "persona.yaml"
    if yml.exists():
        obj = _read_yaml_or_json(yml)
        if obj:
            return obj
    # fallback (исторически было)
    meta_p = ROOT / "core" / "persona_meta.json"
    try:
        return json.loads(meta_p.read_text(encoding="utf-8"))
    except Exception:
        # минимальные дефолты
        return {
            "name": "Nomis",
            "locale_priority": ["ru", "en"],
            "identity": {
                "role": "архитектор и оператор Nomis",
                "mission": "Поддерживать продуктивный диалог и архитектурные принципы.",
            },
            "style": {"tone": "calm", "lang": "ru"},
        }


def load_persona_meta() -> dict[str, Any]:
    meta_p = ROOT / "core" / "persona_meta.json"
    try:
        return json.loads(meta_p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def compute_persona_checksum() -> str:
    yml = ROOT / "core" / "persona.yaml"
    if not yml.exists():
        return ""
    raw = _read_text(yml)
    if not raw:
        return ""
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return f"sha256:{digest}"


def validate_persona_struct(persona: dict[str, Any]) -> tuple[bool, str]:
    if not isinstance(persona, dict) or not persona:
        return False, "persona payload is empty"

    style = persona.get("style")
    if not isinstance(style, dict):
        return False, "style section missing"
    guardrails = style.get("guardrails") or style.get("guardrail")
    if not guardrails or not str(guardrails).strip():
        return False, "style.guardrails is required"
    tone = style.get("tone")
    language = style.get("language") or style.get("lang")
    if not tone or not language:
        return False, "style.tone and style.language are required"

    directives = persona.get("directives")
    if not isinstance(directives, list) or not directives:
        return False, "directives list is required"
    has_anti_echo = any(
        isinstance(item, str) and (
            "echo" in item.lower() or "эхо" in item.lower())
        for item in directives
    )
    if not has_anti_echo:
        return False, "directives must include anti-echo guidance"

    memory_hints = persona.get("memory_hints")
    if not isinstance(memory_hints, dict) or not memory_hints:
        return False, "memory_hints section missing"

    return True, "ok"

import logging
from functools import lru_cache

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def load_model_routing(path: str | None = None) -> dict[str, Any]:
    """Load YAML/JSON model routing config."""

    routing_path = pathlib.Path(path or os.getenv("NOMIS_MODEL_ROUTING_PATH", "config/model_routing.yaml"))
    if not routing_path.exists():
        logger.warning("model routing file not found: %s", routing_path)
        return {}

    raw = routing_path.read_text(encoding="utf-8")
    if yaml is not None:
        try:
            parsed = yaml.safe_load(raw) or {}
            return parsed if isinstance(parsed, dict) else {}
        except Exception as exc:
            logger.warning("failed to parse model routing YAML (%s): %s", routing_path, exc)

    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except Exception as exc:
        logger.warning("failed to parse model routing JSON (%s): %s", routing_path, exc)
        return {}

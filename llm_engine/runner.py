"""Unified entry point for invoking the Nomis language model."""

from __future__ import annotations

import asyncio
import importlib
import os
import threading
from collections.abc import AsyncIterator, Iterable, Iterator
from dataclasses import dataclass
from typing import Any, Optional, Protocol


class LLMBackend(Protocol):
    """Interface for pluggable LLM backends."""

    def generate(self, prompt: str) -> str:  # pragma: no cover - protocol definition
        ...

    def stream(self, prompt: str) -> Iterable[str]:  # pragma: no cover - protocol definition
        ...


@dataclass
class RunnerConfig:
    """Configuration bundle passed to the backend."""

    system_prompt: str
    user_prompt: str
    memory_snippets: str


_BACKEND_CACHE: dict[str, LLMBackend] = {}
_BACKEND_LABELS: dict[str, str] = {}
_LAST_BACKEND_PATH: Optional[str] = None
_LAST_BACKEND_LABEL: str = "stub"
_BACKEND_LABEL_PATHS = {
    "http": "llm_engine.http_backend.HTTPBackend",
    "ollama": "llm_engine.ollama_backend.OllamaBackend",
    "local": "llm_engine.local_llama_backend.LocalLlamaBackend",
    "local_llama": "llm_engine.local_llama_backend.LocalLlamaBackend",
    "stub": "stub",
}


def generate(
    system_prompt: str,
    user_prompt: str,
    memory_snippets: str,
    *,
    backend_profile: str | None = None,
    backend: str | None = None,
) -> str:
    """Combine prompts and dispatch to the active backend.

    The default backend is a deterministic stub that keeps the repository
    usable without a heavyweight model. Provide
    ``NOMIS_LLM_BACKEND=module.ClassName`` to replace it.
    """

    config = RunnerConfig(
        system_prompt=system_prompt, user_prompt=user_prompt, memory_snippets=memory_snippets
    )
    backend_impl = _resolve_backend(backend_profile, backend)
    prompt = _build_prompt(config)
    return backend_impl.generate(prompt)


def stream(
    system_prompt: str,
    user_prompt: str,
    memory_snippets: str,
    *,
    backend_profile: str | None = None,
    backend: str | None = None,
) -> Iterator[str]:
    """Yield completion chunks from the active backend."""

    config = RunnerConfig(
        system_prompt=system_prompt, user_prompt=user_prompt, memory_snippets=memory_snippets
    )
    backend = _resolve_backend(backend_profile, backend)
    prompt = _build_prompt(config)

    if hasattr(backend, "stream"):
        try:
            for chunk in backend.stream(prompt):
                if chunk:
                    yield chunk
            return
        except Exception:
            pass

    text = backend.generate(prompt)
    yield from _chunk_text(text)


def _build_prompt(config: RunnerConfig) -> str:
    context_block = config.memory_snippets.strip()
    if context_block:
        context_block = f"Воспоминания Nomis:\n{context_block}\n\n"
    focus_line = "Сохраняй тепло и осознанность."
    return (
        f"{config.system_prompt}\n"
        f"{context_block}Запрос Архитектора: {config.user_prompt}\n"
        f"{focus_line}"
    )


def _resolve_backend(profile: str | None = None, backend_label: str | None = None) -> LLMBackend:
    global _LAST_BACKEND_LABEL, _LAST_BACKEND_PATH

    dotted_path = _choose_backend_path(profile, backend_label)
    backend = _BACKEND_CACHE.get(dotted_path)
    if backend is None:
        backend, label = _instantiate_backend(dotted_path)
        _BACKEND_CACHE[dotted_path] = backend
        _BACKEND_LABELS[dotted_path] = label
    _LAST_BACKEND_PATH = dotted_path
    _LAST_BACKEND_LABEL = _BACKEND_LABELS.get(dotted_path, "stub")
    return backend


def _profile_override(profile: str | None) -> str | None:
    if not profile:
        return None
    env_map = {
        "fast": "NOMIS_LLM_BACKEND_FAST",
        "deep": "NOMIS_LLM_BACKEND_DEEP",
        "safe": "NOMIS_LLM_BACKEND_SAFE",
    }
    env_name = env_map.get(profile)
    if not env_name:
        return None
    override = (os.getenv(env_name) or "").strip()
    return override or None


def _choose_backend_path(profile: str | None = None, backend_label: str | None = None) -> str:
    override = _backend_path_for_label(backend_label)
    if override:
        return override

    override = _profile_override(profile)
    if override:
        return override

    explicit = (os.getenv("NOMIS_LLM_BACKEND") or "").strip()
    if explicit:
        return explicit

    mode = (os.getenv("NOMIS_BACKEND_MODE") or os.getenv("MODE") or "proxy").strip().lower()
    if mode in {"embedded", "mock", "stub"}:
        return "stub"
    if mode == "ollama":
        return "llm_engine.ollama_backend.OllamaBackend"
    if mode == "local":
        return "llm_engine.local_llama_backend.LocalLlamaBackend"
    return "llm_engine.http_backend.HTTPBackend"


def _backend_path_for_label(label: str | None) -> str | None:
    if not label:
        return None
    text = str(label).strip()
    if not text:
        return None
    lowered = text.lower()
    path = _BACKEND_LABEL_PATHS.get(lowered)
    if path:
        return path
    if "." in text:
        return text
    return None


def _instantiate_backend(path: str) -> tuple[LLMBackend, str]:
    if path == "stub":
        return _StubBackend(), "stub"

    module_path, _, class_name = path.rpartition(".")
    if not module_path:
        raise ValueError(
            "NOMIS_LLM_BACKEND must be a dotted path, e.g. 'mypkg.backend.Backend'"
        )

    module = importlib.import_module(module_path)
    backend_cls = getattr(module, class_name)
    backend = backend_cls()  # type: ignore[call-arg]
    if not hasattr(backend, "generate"):
        raise AttributeError(
            f"Backend {backend_cls!r} must implement generate(prompt: str) -> str"
        )
    label = _label_from_path(path)
    return backend, label


def _label_from_path(path: str | None) -> str:
    if not path:
        return "stub"
    lowered = path.lower()
    if "ollama" in lowered:
        return "ollama"
    if "local_llama" in lowered:
        return "local_llama"
    if "http_backend" in lowered:
        return "http"
    if path == "stub":
        return "stub"
    return lowered.rsplit(".", 1)[-1]


def current_backend_label() -> str:
    if _LAST_BACKEND_PATH is None:
        _resolve_backend()
    return _LAST_BACKEND_LABEL


def current_backend_path() -> str:
    if _LAST_BACKEND_PATH is None:
        _resolve_backend()
    return _LAST_BACKEND_PATH or "stub"


def _chunk_text(text: str, chunk_size: int = 320) -> Iterator[str]:
    if not text:
        yield ""
        return
    start = 0
    end = len(text)
    while start < end:
        stop = min(end, start + chunk_size)
        yield text[start:stop]
        start = stop


def _reset_backend_for_tests() -> None:  # pragma: no cover - helper for pytest
    global _BACKEND_CACHE, _BACKEND_LABELS, _LAST_BACKEND_PATH, _LAST_BACKEND_LABEL
    _BACKEND_CACHE = {}
    _BACKEND_LABELS = {}
    _LAST_BACKEND_PATH = None
    _LAST_BACKEND_LABEL = "stub"


class _StubBackend:
    """Fallback backend used when no real LLM is configured."""

    def generate(self, prompt: str) -> str:
        return (
            "Nomis (stub): я слышу запрос Архитектора и удерживаю память. "
            "Сформированный контекст:\n" + prompt
        )


def get_backend() -> LLMBackend:
    """Expose the currently configured backend instance."""

    return _resolve_backend()


# --- async_generate helper (for Nomis backend integration) ---
async def async_generate(
    prompt: str,
    *,
    stream: bool = False,
    **_: Any,
) -> AsyncIterator[str] | str:
    """Unified async gateway for Nomis backends."""

    backend = get_backend()
    loop = asyncio.get_running_loop()

    if stream:
        queue: asyncio.Queue[str | None] = asyncio.Queue()

        def _worker() -> None:
            try:
                for chunk in backend.stream(prompt):
                    loop.call_soon_threadsafe(queue.put_nowait, chunk)
            except Exception as exc:  # pragma: no cover - surfaced to caller
                loop.call_soon_threadsafe(queue.put_nowait, f"[async_generate error: {exc}]")
            finally:
                loop.call_soon_threadsafe(queue.put_nowait, None)

        threading.Thread(target=_worker, daemon=True).start()

        async def iterator() -> AsyncIterator[str]:
            while True:
                chunk = await queue.get()
                if chunk is None:
                    break
                yield chunk

        return iterator()

    return await loop.run_in_executor(None, lambda: backend.generate(prompt))


__all__ = [
    "generate",
    "stream",
    "RunnerConfig",
    "LLMBackend",
    "current_backend_label",
    "current_backend_path",
    "get_backend",
    "async_generate",
]

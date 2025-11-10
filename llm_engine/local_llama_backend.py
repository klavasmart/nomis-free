"""Local llama.cpp backend for Nomis when HTTP access is unavailable."""

from __future__ import annotations

import os
from typing import Any

try:  # llama_cpp ships with the project; surface friendly error otherwise
    from llama_cpp import Llama
except Exception as exc:  # pragma: no cover - optional dependency
    raise ImportError(
        "llama_cpp is required for LocalLlamaBackend") from exc


_LLM_INSTANCE: Llama | None = None


def _env_int(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, default))
        return value if value > 0 else default
    except (TypeError, ValueError):
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _load_llm() -> Llama:
    global _LLM_INSTANCE
    if _LLM_INSTANCE is not None:
        return _LLM_INSTANCE

    model_path = os.getenv("NOMIS_LOCAL_MODEL_PATH", "models/active/current.gguf")
    if not os.path.exists(model_path):
        raise FileNotFoundError(
            f"Local Llama model not found at {model_path}. Set NOMIS_LOCAL_MODEL_PATH.")

    n_ctx = _env_int("NOMIS_LOCAL_CTX", 4096)
    n_threads = _env_int("NOMIS_LOCAL_THREADS", 8)
    gpu_layers = _env_int("NOMIS_LOCAL_GPU_LAYERS", 0)
    chat_format = os.getenv("NOMIS_LOCAL_CHAT_FORMAT", "chatml")

    llama_kwargs: dict[str, Any] = {
        "model_path": model_path,
        "n_ctx": n_ctx,
        "n_threads": n_threads,
        "chat_format": chat_format,
    }
    if gpu_layers:
        llama_kwargs["n_gpu_layers"] = gpu_layers

    _LLM_INSTANCE = Llama(**llama_kwargs)
    return _LLM_INSTANCE


PROMPT_USER_MARKER = "Запрос Архитектора:"
MEMORY_PREFIX = "Воспоминания Nomis:"
FOCUS_SENTINEL = "Сохраняй тепло"


def _build_messages(prompt: str) -> list[dict[str, str]]:
    """Best-effort reconstruction of system/user messages from Nomis prompt."""

    prompt = prompt.strip()
    if not prompt:
        return [{"role": "system", "content": "Ты Nomis — осознанный помощник."}]

    system_chunk = prompt
    user_chunk = ""
    if PROMPT_USER_MARKER in prompt:
        system_chunk, user_piece = prompt.split(PROMPT_USER_MARKER, 1)
        user_chunk = user_piece
    system_chunk = system_chunk.strip()
    user_chunk = user_chunk.strip()

    focus_hint = ""
    if FOCUS_SENTINEL in user_chunk:
        user_chunk, focus_hint = user_chunk.split(FOCUS_SENTINEL, 1)
        user_chunk = user_chunk.strip()
        focus_hint = focus_hint.strip()

    memory_chunk = ""
    if MEMORY_PREFIX in system_chunk:
        sys_part, mem_part = system_chunk.split(MEMORY_PREFIX, 1)
        system_chunk = sys_part.strip()
        memory_chunk = mem_part.strip()

    messages: list[dict[str, str]] = []
    if system_chunk:
        messages.append({"role": "system", "content": system_chunk})
    if memory_chunk:
        messages.append({"role": "system", "content": f"{MEMORY_PREFIX}\n{memory_chunk}"})
    if focus_hint:
        messages.append({
            "role": "system",
            "content": f"{FOCUS_SENTINEL}. {focus_hint.strip()}",
        })
    if user_chunk:
        messages.append({"role": "user", "content": user_chunk})
    return messages or [{"role": "user", "content": prompt}]


class LocalLlamaBackend:
    """Implements the llm_engine backend protocol on top of llama_cpp."""

    def __init__(self) -> None:
        self._llm = _load_llm()
        self._max_tokens = _env_int("NOMIS_LOCAL_MAX_TOKENS", 512)
        self._temperature = _env_float("NOMIS_LOCAL_TEMPERATURE", 0.7)
        self._top_p = _env_float("NOMIS_LOCAL_TOP_P", 0.9)

    def generate(self, prompt: str) -> str:  # pragma: no cover - exercised via integration
        messages = _build_messages(prompt)
        try:
            response = self._llm.create_chat_completion(
                messages=messages,
                temperature=self._temperature,
                max_tokens=self._max_tokens,
                top_p=self._top_p,
                stream=False,
            )
            text = (response.get("choices") or [{}])[0].get("message", {}).get("content", "")
            return text.strip()
        except AttributeError:
            completion = self._llm(
                prompt,
                max_tokens=self._max_tokens,
                temperature=self._temperature,
                top_p=self._top_p,
            )
            text = (completion.get("choices") or [{}])[0].get("text", "")
            return text.strip()


__all__ = ["LocalLlamaBackend"]

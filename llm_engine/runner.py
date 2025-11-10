"""Unified entry point for invoking the Nomis language model."""

from __future__ import annotations

import importlib
import os
from dataclasses import dataclass
from typing import Protocol


class LLMBackend(Protocol):
    """Interface for pluggable LLM backends."""

    def generate(self, prompt: str) -> str:  # pragma: no cover - protocol definition
        ...


@dataclass
class RunnerConfig:
    """Configuration bundle passed to the backend."""

    system_prompt: str
    user_prompt: str
    memory_snippets: str


def generate(system_prompt: str, user_prompt: str, memory_snippets: str) -> str:
    """Combine prompts and dispatch to the active backend.

    The default backend is a deterministic stub that keeps the repository
    usable without a heavyweight model. Provide
    ``NOMIS_LLM_BACKEND=module.ClassName`` to replace it.
    """

    config = RunnerConfig(
        system_prompt=system_prompt, user_prompt=user_prompt, memory_snippets=memory_snippets
    )
    backend = _resolve_backend()
    prompt = _build_prompt(config)
    return backend.generate(prompt)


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


def _resolve_backend() -> LLMBackend:
    dotted_path = os.getenv("NOMIS_LLM_BACKEND")
    if not dotted_path:
        return _StubBackend()

    module_path, _, class_name = dotted_path.rpartition(".")
    if not module_path:
        raise ValueError(
            "NOMIS_LLM_BACKEND must be a dotted path, e.g. 'mypkg.backend.Backend'")

    module = importlib.import_module(module_path)
    backend_cls = getattr(module, class_name)
    backend = backend_cls()  # type: ignore[call-arg]
    if not hasattr(backend, "generate"):
        raise AttributeError(
            f"Backend {backend_cls!r} must implement generate(prompt: str) -> str")
    return backend  # type: ignore[return-value]


class _StubBackend:
    """Fallback backend used when no real LLM is configured."""

    def generate(self, prompt: str) -> str:
        return (
            "Nomis (stub): я слышу запрос Архитектора и удерживаю память. "
            "Сформированный контекст:\n" + prompt
        )


__all__ = ["generate", "RunnerConfig", "LLMBackend"]

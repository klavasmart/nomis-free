from __future__ import annotations

from pathlib import Path

from . import model_adapter as mdl
from . import reflection as reff
from .memory_proxy import MemoryProxy


class NomisEngine:
    """Провайдер-агностичный движок поверх model_adapter (llama.cpp/OpenAI-совместимый API)."""

    def __init__(self, memory_path: Path | None = None) -> None:
        self.mem = MemoryProxy()

    def ask(self, prompt: str) -> str:
        p = prompt.strip()
        if len(p.split()) <= 3:
            return reff.clean(f"ok: {p}")
        out = mdl.chat(
            [{"role": "system", "content": "You are concise."},
                {"role": "user", "content": p}],
            temperature=0.4,
            max_tokens=160,
        )
        return reff.clean(out)

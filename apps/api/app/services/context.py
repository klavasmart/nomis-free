"""Context assembly helpers for Nomis RAG."""

from __future__ import annotations

import os
from typing import Sequence

MAX_CTX_CHARS = int(os.getenv("RAG_MAX_CTX_CHARS", "1800"))
MAX_CHUNKS = int(os.getenv("RAG_MAX_CHUNKS", "5"))


def build_system_with_context(base_system: str, hits: Sequence[dict]) -> str:
    parts = [
        base_system
        or "You are Nomis. Use the provided context if relevant and cite sources as [n] in the answer."
    ]
    used = 0
    index = 1
    for hit in hits[:MAX_CHUNKS]:
        fragment = hit.get("highlight") or hit.get("text") or ""
        label = hit.get("filename") or hit.get("file_id") or "file"
        line = f"\n[{index}] {label}: {fragment}"
        if used + len(line) > MAX_CTX_CHARS:
            break
        parts.append(line)
        used += len(line)
        index += 1
    return "".join(parts)

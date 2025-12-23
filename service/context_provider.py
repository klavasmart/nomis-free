"""Context provider for subject_adapter.

conversation_engine ожидает функцию fetch_context_chunks и превращает результат в citations v0.1.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Mapping

logger = logging.getLogger(__name__)


def fetch_context_chunks(query: str, *, limit: int = 8, **kwargs: Any) -> list[dict[str, Any]]:
    """Return context chunks for RAG.

    Safe-by-default: если RAG/индекса ещё нет — возвращаем пусто (движок продолжит работать).
    По возможности пытаемся дернуть memory.rag.retrieve_chunks().
    """

    q = (query or "").strip()
    if not q:
        return []

    # 1) Если у вас уже есть модуль memory.rag с retrieve_chunks() — используем его.
    try:
        from memory import rag  # type: ignore
    except Exception:
        rag = None  # type: ignore

    if rag is not None and hasattr(rag, "retrieve_chunks"):
        try:
            raw = rag.retrieve_chunks(q, limit=limit, **kwargs)  # type: ignore
        except Exception:
            logger.debug("memory.rag.retrieve_chunks failed", exc_info=True)
            raw = []

        out: list[dict[str, Any]] = []
        if isinstance(raw, list):
            for i, item in enumerate(raw):
                if not isinstance(item, Mapping):
                    continue
                path_value = item.get("path") or item.get("filename") or "source"
                out.append(
                    {
                        "idx": int(item.get("idx", i + 1)),
                        "title": str(item.get("title") or Path(str(path_value)).name),
                        "path": str(path_value),
                        "snippet": str(item.get("snippet") or item.get("highlight") or ""),
                        "chunk_id": item.get("chunk_id"),
                        "score": item.get("score"),
                    }
                )
                if len(out) >= limit:
                    break
        return out

    # 2) Фоллбек (опционально): очень простой поиск по docs/, чтобы не падать в ноль.
    docs_root = Path(kwargs.get("docs_root") or "docs")
    if not docs_root.exists():
        return []

    needle = q.lower()
    out: list[dict[str, Any]] = []
    try:
        for p in docs_root.rglob("*.md"):
            try:
                content = p.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            low = content.lower()
            pos = low.find(needle)
            if pos < 0:
                continue
            start = max(0, pos - 140)
            end = min(len(content), pos + 140)
            snippet = content[start:end].replace("\n", " ").strip()
            out.append(
                {
                    "idx": len(out) + 1,
                    "title": p.name,
                    "path": str(p),
                    "snippet": snippet,
                }
            )
            if len(out) >= limit:
                break
    except Exception:
        logger.debug("docs fallback search failed", exc_info=True)

    return out


__all__ = ["fetch_context_chunks"]

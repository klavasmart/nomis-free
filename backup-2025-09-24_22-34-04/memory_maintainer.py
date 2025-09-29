from __future__ import annotations

from typing import Any, Dict, Iterable, List, Tuple
import json
import logging
import pathlib
import sqlite3
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
ENTRIES = ROOT / "storage" / "entries.jsonl"
SQLITE_PATH = ROOT / "memory" / "retrieval.sqlite"
FAISS_PATH = ROOT / "memory" / "retrieval_index.faiss"


def _iter_jsonl(path: pathlib.Path) -> Iterable[Dict[str, Any]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except Exception:
                continue


class MemoryMaintainer:
    def __init__(self) -> None:
        self.json_path = ENTRIES
        self.sqlite_path = SQLITE_PATH
        self.faiss_path = FAISS_PATH
        self.json_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_sqlite()

    # ------------------------------------------------------------------
    # Write helpers
    # ------------------------------------------------------------------
    def _ensure_sqlite(self) -> None:
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.sqlite_path)
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT,
                    source TEXT,
                    text TEXT,
                    metadata TEXT
                )
                """
            )
            conn.commit()
        finally:
            conn.close()

    def add_entry(self, entry: Dict[str, Any] | None = None, **kwargs) -> Dict[str, Any]:
        payload: Dict[str, Any] = dict(entry or {})
        if kwargs:
            payload.update(kwargs)
        if not payload:
            return {}

        payload.setdefault("created_at", int(time.time()))
        payload.setdefault("type", "note")
        content = payload.get("content") or payload.get("text") or ""
        metadata = payload.get("metadata") or {}

        try:
            with self.json_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
        except Exception:
            logger = logging.getLogger(__name__)
            logger.exception("Failed to append entry to JSONL")

        try:
            conn = sqlite3.connect(self.sqlite_path)
            conn.execute(
                "INSERT INTO entries (created_at, source, text, metadata) VALUES (?, ?, ?, ?)",
                (
                    payload.get("created_at"),
                    metadata.get("source") or payload.get("type") or "memory",
                    str(content),
                    json.dumps(metadata, ensure_ascii=False),
                ),
            )
            conn.commit()
        except Exception:
            logging.getLogger(__name__).exception("Failed to write entry to sqlite")
        finally:
            try:
                conn.close()
            except Exception:
                pass

        return payload

    # ------------------------------------------------------------------
    # Read helpers
    # ------------------------------------------------------------------
    def recent(self, n: int = 4) -> List[Dict[str, Any]]:
        if n <= 0:
            return []
        try:
            conn = sqlite3.connect(self.sqlite_path)
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT text, metadata FROM entries ORDER BY id DESC LIMIT ?",
                (int(n),),
            ).fetchall()
        finally:
            conn.close()
        items: List[Dict[str, Any]] = []
        for row in rows:
            meta = {}
            try:
                meta = json.loads(row["metadata"] or "{}")
            except Exception:
                meta = {}
            items.append({"text": row["text"], "metadata": meta})
        if len(items) < n:
            tail = list(_iter_jsonl(self.json_path))[-int(n):]
            for obj in tail:
                payload = {
                    "text": obj.get("content") or obj.get("text") or "",
                    "metadata": obj.get("metadata") or {},
                }
                if payload not in items:
                    items.append(payload)
            items = items[-int(n):]
        return items

    def _search_sqlite(self, query: str, top_k: int) -> List[Tuple[str, Dict[str, Any]]]:
        try:
            conn = sqlite3.connect(self.sqlite_path)
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT text, metadata FROM entries WHERE text LIKE ? ORDER BY id DESC LIMIT ?",
                (f"%{query}%", int(top_k)),
            ).fetchall()
        finally:
            conn.close()
        results: List[Tuple[str, Dict[str, Any]]] = []
        for row in rows:
            try:
                meta = json.loads(row["metadata"] or "{}")
            except Exception:
                meta = {}
            results.append((row["text"], meta))
        return results

    def _search_faiss(self, query: str, top_k: int) -> List[Tuple[str, Dict[str, Any]]]:
        try:
            from core.memory_proxy import MemoryProxy, search_faiss

            if not self.faiss_path.exists() or not MemoryProxy.has_embeddings():
                return []
            result = search_faiss(query, topk=int(top_k))
            if not isinstance(result, dict) or result.get("status") != "ok":
                return []
            outputs: List[Tuple[str, Dict[str, Any]]] = []
            for item in result.get("results", []):
                snippet = (item.get("snippet") or "").strip()
                if not snippet:
                    continue
                outputs.append((snippet, item.get("metadata") or {"source": item.get("path")}))
            return outputs
        except Exception:
            return []

    def _search_jsonl(self, query: str, top_k: int) -> List[Tuple[str, Dict[str, Any]]]:
        q = (query or "").lower()
        results: List[Tuple[str, Dict[str, Any]]] = []
        if not q:
            return results
        for obj in _iter_jsonl(self.json_path):
            text = str(obj.get("content") or obj.get("text") or "")
            if not text:
                continue
            if q in text.lower():
                results.append((text, obj.get("metadata") or {}))
            if len(results) >= top_k:
                break
        return results

    def search(self, query: str, top_k: int = 4) -> List[Dict[str, Any]]:
        if not query:
            return []
        limit = max(1, int(top_k))
        seen = set()
        aggregated: List[Tuple[str, Dict[str, Any]]] = []

        for source in (
            self._search_sqlite,
            self._search_faiss,
            self._search_jsonl,
        ):
            for text, meta in source(query, limit * 2):
                signature = (text, json.dumps(meta, sort_keys=True, ensure_ascii=False))
                if signature in seen:
                    continue
                seen.add(signature)
                aggregated.append((text, meta or {}))
                if len(aggregated) >= limit:
                    break
            if len(aggregated) >= limit:
                break

        return [{"text": text, "meta": meta} for text, meta in aggregated[:limit]]

    def all_entries(self) -> List[Dict[str, Any]]:
        entries: List[Dict[str, Any]] = []
        seen = set()

        try:
            conn = sqlite3.connect(self.sqlite_path)
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT id, created_at, source, text, metadata FROM entries ORDER BY id ASC"
            ).fetchall()
        finally:
            conn.close()

        for row in rows:
            text = (row["text"] or "").strip()
            if not text:
                continue
            try:
                metadata = json.loads(row["metadata"] or "{}")
            except Exception:
                metadata = {}
            if row["source"] and not metadata.get("source"):
                metadata["source"] = row["source"]
            payload = {
                "text": text,
                "metadata": metadata,
                "created_at": row["created_at"],
                "origin": "sqlite",
                "sqlite_id": row["id"],
            }
            key = (text, json.dumps(metadata, sort_keys=True, ensure_ascii=False))
            if key in seen:
                continue
            seen.add(key)
            entries.append(payload)

        for obj in _iter_jsonl(self.json_path):
            text = (obj.get("content") or obj.get("text") or "").strip()
            if not text:
                continue
            metadata = obj.get("metadata") or {}
            payload = {
                "text": text,
                "metadata": metadata,
                "created_at": obj.get("created_at"),
                "origin": "jsonl",
            }
            key = (text, json.dumps(metadata, sort_keys=True, ensure_ascii=False))
            if key in seen:
                continue
            seen.add(key)
            entries.append(payload)

        return entries


# совместимость со старым API
def add_entry(**kwargs):
    return MemoryMaintainer().add_entry(**kwargs)

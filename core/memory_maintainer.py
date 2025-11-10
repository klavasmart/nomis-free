from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
import time
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)

# === Optional imports ===
try:
    import numpy as np

    HAS_NUMPY = True
except Exception:
    HAS_NUMPY = False
    np = None

try:
    import faiss  # type: ignore

    HAS_FAISS = True
except Exception:
    HAS_FAISS = False
    faiss = None

# === SQL schemas ===
ENTRIES_SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
  id   TEXT PRIMARY KEY,
  ts   TEXT NOT NULL,
  role TEXT NOT NULL,
  text TEXT NOT NULL,
  meta TEXT
);
"""

FTS_SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS entries_fts USING fts5(
  text, role, meta, id UNINDEXED, ts UNINDEXED, tokenize='porter'
);
"""


# === Deterministic hash embedder ===
class _HashEmbedder:
    def __init__(self, dim: int = 384):
        self.dim = dim

    def encode(self, texts: list[str]) -> Any:
        if not HAS_NUMPY:
            raise RuntimeError("numpy_required_for_hash_embedder")
        vecs = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, t in enumerate(texts):
            seed = hashlib.sha256(t.encode("utf-8")).digest()
            buf = seed
            vals = []
            while len(vals) < self.dim:
                buf = hashlib.sha256(buf + seed).digest()
                for j in range(0, len(buf), 4):
                    chunk = buf[j : j + 4]
                    if len(chunk) < 4:
                        continue
                    vals.append(int.from_bytes(chunk, "little") / 0xFFFFFFFF)
                    if len(vals) >= self.dim:
                        break
            arr = np.array(vals[: self.dim], dtype=np.float32) - 0.5
            n = np.linalg.norm(arr)
            if n > 0:
                arr /= n
            vecs[i] = arr
        return vecs


# === MemoryMaintainer ===
class MemoryMaintainer:
    def __init__(
        self,
        sqlite_path: str = "memory/retrieval.sqlite",
        faiss_index_path: str = "memory/retrieval_index.faiss",
        faiss_meta_path: str = "memory/retrieval_meta.json",
    ):
        os.makedirs(os.path.dirname(sqlite_path), exist_ok=True)
        os.makedirs(os.path.dirname(faiss_index_path), exist_ok=True)
        self.sqlite_path = sqlite_path
        self.faiss_index_path = faiss_index_path
        self.faiss_meta_path = faiss_meta_path
        self._embedder = _HashEmbedder(dim=384)
        self.embed_model_name = "hash"

        with self._sqlite() as con:
            con.executescript(ENTRIES_SCHEMA)
            con.executescript(FTS_SCHEMA)

    # --- SQLite ---
    def _sqlite(self):
        return sqlite3.connect(self.sqlite_path, check_same_thread=False)

    # --- Entries ---
    def add_entry(self, role: str, text: str, meta: dict[str, Any] | None = None) -> str:
        _id = f"msg_{int(time.time() * 1000)}_{abs(hash(text)) % 1_000_000}"
        ts = datetime.utcnow().isoformat() + "Z"
        m = json.dumps(meta or {}, ensure_ascii=False)
        with self._sqlite() as con:
            con.execute(
                "INSERT OR REPLACE INTO entries (id,ts,role,text,meta) VALUES (?,?,?,?,?)",
                (_id, ts, role, text, m),
            )
            con.execute(
                "INSERT INTO entries_fts (text,role,meta,id,ts) VALUES (?,?,?,?,?)",
                (text, role, m, _id, ts),
            )
        return _id

    def recent(self, n: int = 20) -> list[dict[str, any]]:
        """Возвращает последние n записей из памяти."""
        try:
            with self._sqlite() as con:
                rows = con.execute(
                    "SELECT id, ts, role, text, meta FROM entries ORDER BY ts DESC LIMIT ?",
                    (int(n),),
                ).fetchall()
            return [
                {
                    "id": i,
                    "ts": ts,
                    "role": r,
                    "text": t,
                    "meta": json.loads(m or "{}"),
                }
                for i, ts, r, t, m in rows
            ]
        except Exception as e:
            logger.warning(f"recent() failed: {e}")
            return []

    # --- Embedding ---
    def _embed(self, texts: list[str]):
        if not texts:
            return np.zeros((0, self._embedder.dim), dtype=np.float32)
        return self._embedder.encode(texts)

    # --- FAISS ---
    def faiss_supported(self) -> bool:
        return HAS_FAISS and HAS_NUMPY

    def count_indexable_entries(self) -> int:
        """Подсчитать количество непустых записей."""
        try:
            with self._sqlite() as con:
                row = con.execute(
                    "SELECT COUNT(*) FROM entries WHERE TRIM(text) <> ''").fetchone()
            return int(row[0] or 0)
        except Exception:
            return 0

    def fetch_entries_since_rowid(self, last_rowid: int, limit: int = 256):
        """Вернуть записи новее указанного rowid для обновления FAISS индекса."""
        try:
            with self._sqlite() as con:
                rows = con.execute(
                    (
                        "SELECT rowid, id, text FROM entries "
                        "WHERE rowid > ? AND TRIM(text) <> '' ORDER BY rowid ASC LIMIT ?"
                    ),
                    (int(last_rowid), int(limit)),
                ).fetchall()
            return [
                {"rowid": int(rid), "id": str(eid), "text": text}
                for rid, eid, text in rows
                if (text or "").strip()
            ]
        except Exception:
            logger.exception("fetch_entries_since_rowid failed")
            return []

    def _write_faiss_state(self, index, ids, last_rowid, total_indexable=0):
        if not self.faiss_supported():
            return
        faiss.write_index(index, self.faiss_index_path)
        meta = {
            "count": len(ids),
            "ids": list(ids),
            "last_rowid": last_rowid,
            "total_indexable": total_indexable,
            "built_at": datetime.utcnow().isoformat() + "Z",
        }
        with open(self.faiss_meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)

    def load_faiss_state(self) -> tuple[Any, list[str], dict[str, Any]]:
        if not os.path.exists(self.faiss_index_path) or not self.faiss_supported():
            return None, [], {}
        try:
            index = faiss.read_index(self.faiss_index_path)
        except Exception:
            return None, [], {}
        meta = {}
        if os.path.exists(self.faiss_meta_path):
            try:
                with open(self.faiss_meta_path, encoding="utf-8") as f:
                    meta = json.load(f)
            except Exception:
                meta = {}
        ids = meta.get("ids", [])
        return index, ids, meta

    # --- Search ---
    def search(self, q: str, top_k: int = 5):
        q = (q or "").strip()
        if not q:
            return {"engine": "none", "hits": []}

        faiss_hits = []
        if self.faiss_supported() and os.path.exists(self.faiss_index_path):
            try:
                index, ids, _ = self.load_faiss_state()
                if index and ids:
                    qv = self._embed([q])
                    distances, indices = index.search(qv, min(len(ids), top_k))
                    for score, idx in zip(distances[0], indices[0]):
                        if idx >= 0:
                            faiss_hits.append((ids[idx], float(score)))
            except Exception:
                logger.exception("FAISS search failed")

        fts_hits = []
        with self._sqlite() as con:
            try:
                rows = con.execute(
                    (
                        "SELECT id, bm25(entries_fts) AS s FROM entries_fts "
                        "WHERE entries_fts MATCH ? ORDER BY s LIMIT ?"
                    ),
                    (q, top_k),
                ).fetchall()
                for eid, s in rows:
                    fts_hits.append((eid, 1.0 / (1.0 + s)))
            except Exception:
                pass

        scores = {}
        for eid, s in faiss_hits + fts_hits:
            scores[eid] = max(scores.get(eid, 0.0), s)

        if not scores:
            return {"engine": "hybrid", "hits": []}

        eids = list(scores.keys())
        ph = ",".join(["?"] * len(eids))
        with self._sqlite() as con:
            rows = con.execute(
                f"SELECT id, ts, role, text, meta FROM entries WHERE id IN ({ph})", eids
            ).fetchall()
        meta_map = {
            r[0]: {"ts": r[1], "role": r[2], "text": r[3],
                "meta": json.loads(r[4] or "{}")}
            for r in rows
        }
        hits = sorted(
            [{"id": eid, "score": scores[eid], **
                meta_map.get(eid, {})} for eid in eids],
            key=lambda x: x["score"],
            reverse=True,
        )[:top_k]
        return {"engine": "hybrid", "hits": hits}

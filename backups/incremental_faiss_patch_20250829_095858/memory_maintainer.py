import sqlite3
import json
import os
from datetime import datetime
from typing import Optional

# lazy imports for heavy libs
_embedding_model = None

def _get_embedding_model():
    global _embedding_model
    if _embedding_model is None:
        # change model name if you want to use a local model
        from sentence_transformers import SentenceTransformer
        _embedding_model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
    return _embedding_model

def _import_faiss():
    import faiss
    import numpy as np
    return faiss, np

ROOT_DIR = os.path.expanduser("~/nomis_project")
DB_PATH = os.path.expanduser("~/nomis_project/memory/retrieval.sqlite")
JSONL_PATH = os.path.expanduser("~/nomis_project/memory/entries.jsonl")
FAISS_PATH = os.path.expanduser("~/nomis_project/memory/retrieval_index.faiss")
LOG_PATH = os.path.expanduser("~/nomis_project/logs/memory.log")

def _log(msg: str):
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"{datetime.utcnow().isoformat()} {msg}\n")
    except Exception:
        # do not break on logging failure
        pass

def get_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    return conn

def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT,
            source TEXT,
            text TEXT,
            metadata TEXT
        )
    """)
    conn.commit()
    conn.close()
    # ensure jsonl exists
    os.makedirs(os.path.dirname(JSONL_PATH), exist_ok=True)
    if not os.path.exists(JSONL_PATH):
        with open(JSONL_PATH, "w", encoding="utf-8") as f:
            pass

def add_entry(text: str, source: str = "api", metadata: Optional[dict] = None, auto_reindex: bool = True) -> int:
    """
    Add entry to SQLite and append to JSONL. If auto_reindex=True triggers build_faiss_index().
    Returns inserted entry id.
    """
    if metadata is None:
        metadata = {}
    created_at = datetime.utcnow().isoformat()
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO entries (created_at, source, text, metadata) VALUES (?, ?, ?, ?)",
        (created_at, source, text, json.dumps(metadata, ensure_ascii=False))
    )
    conn.commit()
    entry_id = cur.lastrowid
    conn.close()

    # append to jsonl
    try:
        with open(JSONL_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "created_at": created_at,
                "source": source,
                "text": text,
                "metadata": metadata
            }, ensure_ascii=False) + "\n")
    except Exception as e:
        _log(f"[add_entry] jsonl append failed: {e}")

    _log(f"[add_entry] id={entry_id} source={source}")

    # Rebuild FAISS (safe)
    if auto_reindex:
        try:
            build_faiss_index()
            _log(f"[add_entry] reindexed after add id={entry_id}")
        except Exception as e:
            _log(f"[add_entry] reindex failed after add id={entry_id}: {e}")
    return entry_id

def search_text(query: str, limit: int = 5):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, created_at, text FROM entries WHERE text LIKE ? ORDER BY id DESC LIMIT ?",
        (f"%{query}%", limit)
    )
    rows = cur.fetchall()
    conn.close()
    return [{"id": r[0], "created_at": r[1], "text": r[2]} for r in rows]

def load_entries(limit: int = 100, since_id: Optional[int] = None):
    """
    Returns entries as list of dicts:
    [{'id', 'created_at', 'text', 'metadata'}, ...]
    If since_id provided, returns entries with id > since_id ordered ASC (useful for streaming).
    Otherwise returns most recent `limit` entries ordered DESC.
    """
    try:
        conn = get_db()
        cur = conn.cursor()
        if since_id is not None:
            cur.execute("SELECT id, created_at, text, metadata FROM entries WHERE id > ? ORDER BY id ASC LIMIT ?", (since_id, limit))
        else:
            cur.execute("SELECT id, created_at, text, metadata FROM entries ORDER BY id DESC LIMIT ?", (limit,))
        rows = cur.fetchall()
        conn.close()
        out = []
        for r in rows:
            meta = {}
            try:
                meta = json.loads(r[3]) if r[3] else {}
            except Exception:
                meta = {}
            out.append({
                "id": r[0],
                "created_at": r[1],
                "text": r[2],
                "metadata": meta
            })
        return out
    except Exception as e:
        _log(f"[load_entries] failed: {e}")
        try:
            conn.close()
        except Exception:
            pass
        return []

def build_faiss_index():
    """
    Rebuild full FAISS index from all entries.
    Saves: FAISS_PATH and FAISS_PATH.meta (id mapping).
    Returns count of indexed entries.
    """
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, text FROM entries ORDER BY id ASC")
    rows = cur.fetchall()
    conn.close()
    if not rows:
        # remove existing index files if present
        try:
            if os.path.exists(FAISS_PATH):
                os.remove(FAISS_PATH)
            if os.path.exists(FAISS_PATH + ".meta"):
                os.remove(FAISS_PATH + ".meta")
        except Exception:
            pass
        _log("[build_faiss_index] no rows to index")
        return 0

    ids = [r[0] for r in rows]
    texts = [r[1] for r in rows]

    model = _get_embedding_model()
    # ensure we get numpy array
    embeddings = model.encode(texts, convert_to_numpy=True)

    faiss, np = _import_faiss()
    dim = int(embeddings.shape[1])
    index = faiss.IndexFlatL2(dim)
    index.add(np.array(embeddings, dtype="float32"))

    faiss.write_index(index, FAISS_PATH)
    with open(FAISS_PATH + ".meta", "w", encoding="utf-8") as f:
        json.dump(ids, f, ensure_ascii=False)
    _log(f"[build_faiss_index] indexed_count={len(ids)}")
    return len(ids)

def update_index_after_add(entry_id: Optional[int] = None):
    """
    Convenience wrapper to rebuild the FAISS index. Optionally accept entry_id for future incremental updates.
    """
    try:
        count = build_faiss_index()
        return count
    except Exception as e:
        _log(f"[update_index_after_add] failed: {e}")
        return 0

def semantic_search(query: str, top_k: int = 5):
    """
    Returns list of entries (id, created_at, text) by semantic similarity.
    Falls back to empty list if index missing or on error.
    """
    if not os.path.exists(FAISS_PATH) or not os.path.exists(FAISS_PATH + ".meta"):
        return []
    try:
        faiss, np = _import_faiss()
        index = faiss.read_index(FAISS_PATH)
        with open(FAISS_PATH + ".meta", "r", encoding="utf-8") as f:
            ids = json.load(f)
        model = _get_embedding_model()
        q_emb = model.encode([query], convert_to_numpy=True)
        D, I = index.search(np.array(q_emb, dtype="float32"), top_k)
        conn = get_db()
        cur = conn.cursor()
        results = []
        for idx in I[0]:
            if idx < 0 or idx >= len(ids):
                continue
            entry_id = ids[idx]
            cur.execute("SELECT id, created_at, text FROM entries WHERE id=?", (entry_id,))
            row = cur.fetchone()
            if row:
                results.append({"id": row[0], "created_at": row[1], "text": row[2]})
        conn.close()
        return results
    except Exception as e:
        _log(f"[semantic_search] failed: {e}")
        return []

# ensure DB/jsonl exist on import
init_db()

import sqlite3
import json
import os
from datetime import datetime

# lazy imports for heavy libs
_embedding_model = None

def _get_embedding_model():
    global _embedding_model
    if _embedding_model is None:
        # model name can be changed to a local model if needed
        from sentence_transformers import SentenceTransformer
        _embedding_model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
    return _embedding_model

def _import_faiss():
    import faiss
    import numpy as np
    return faiss, np

DB_PATH = os.path.expanduser("~/nomis_project/memory/retrieval.sqlite")
JSONL_PATH = os.path.expanduser("~/nomis_project/memory/entries.jsonl")
FAISS_PATH = os.path.expanduser("~/nomis_project/memory/retrieval_index.faiss")

def get_db():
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

def add_entry(text, source="api", metadata=None, auto_reindex=True):
    """
    Add entry to SQLite and append to JSONL.
    If auto_reindex=True (default) — triggers full FAISS rebuild.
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
    with open(JSONL_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps({
            "created_at": created_at,
            "source": source,
            "text": text,
            "metadata": metadata
        }, ensure_ascii=False) + "\n")

    # rebuild FAISS index (safe fail)
    if auto_reindex:
        try:
            build_faiss_index()
        except Exception as e:
            # Do not raise here: index can be rebuilt later with CLI/API
            print("[memory] Warning: build_faiss_index failed:", e)
    return entry_id

def search_text(query, limit=5):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, created_at, text FROM entries WHERE text LIKE ? ORDER BY id DESC LIMIT ?",
        (f"%{query}%", limit)
    )
    rows = cur.fetchall()
    conn.close()
    return [{"id": r[0], "created_at": r[1], "text": r[2]} for r in rows]

def build_faiss_index():
    """
    Rebuilds full FAISS index from all entries.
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
        return 0

    ids = [r[0] for r in rows]
    texts = [r[1] for r in rows]

    model = _get_embedding_model()
    embeddings = model.encode(texts, convert_to_numpy=True)

    faiss, np = _import_faiss()
    dim = int(embeddings.shape[1])
    index = faiss.IndexFlatL2(dim)
    index.add(np.array(embeddings, dtype="float32"))

    faiss.write_index(index, FAISS_PATH)
    with open(FAISS_PATH + ".meta", "w", encoding="utf-8") as f:
        json.dump(ids, f, ensure_ascii=False)
    return len(ids)

def semantic_search(query, top_k=5):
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
        print("[memory] semantic_search failed:", e)
        return []

# ensure DB/jsonl exist on import
init_db()

# --- Nomis compatibility helper: load_entries ---
def load_entries(limit: int = 100, since_id: int | None = None):
    """
    Returns list of memory entries as dicts:
    [{'id': int, 'created_at': str, 'text': str, 'metadata': dict}, ...]
    - If since_id provided, returns entries with id > since_id ordered ASC (useful for streaming).
    - Otherwise returns most recent `limit` entries ordered DESC.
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
        # safe fallback: return empty list and print a warning
        print("[memory] load_entries failed:", e)
        try:
            conn.close()
        except Exception:
            pass
        return []
# --- end load_entries ---

import sqlite3
import json
import os
from datetime import datetime

# lazy imports for heavy libs
_embedding_model = None

def _get_embedding_model():
    global _embedding_model
    if _embedding_model is None:
        # model name can be changed if you prefer a local/custom model
        from sentence_transformers import SentenceTransformer
        _embedding_model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
    return _embedding_model

# try faiss lazy import in functions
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
    if not os.path.exists(JSONL_PATH):
        with open(JSONL_PATH, "w", encoding="utf-8") as f:
            pass

def add_entry(text, source="api", metadata=None, auto_reindex=True):
    if metadata is None:
        metadata = {}
    created_at = datetime.utcnow().isoformat()
    conn = get_db()
    cur = conn.cursor()
    cur.execute("INSERT INTO entries (created_at, source, text, metadata) VALUES (?, ?, ?, ?)",
                (created_at, source, text, json.dumps(metadata, ensure_ascii=False)))
    conn.commit()
    entry_id = cur.lastrowid
    conn.close()
    os.makedirs(os.path.dirname(JSONL_PATH), exist_ok=True)
    with open(JSONL_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps({
            "created_at": created_at,
            "source": source,
            "text": text,
            "metadata": metadata
        }, ensure_ascii=False) + "\n")
    # optionally reindex (rebuild) FAISS after new entry
    if auto_reindex:
        try:
            build_faiss_index()
        except Exception as e:
            # fail silently but log to stdout for now
            print("[memory] Warning: build_faiss_index failed:", e)
    return entry_id

def search_text(query, limit=5):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, created_at, text FROM entries WHERE text LIKE ? ORDER BY id DESC LIMIT ?",
                (f"%{query}%", limit))
    rows = cur.fetchall()
    conn.close()
    return [{"id": r[0], "created_at": r[1], "text": r[2]} for r in rows]

def build_faiss_index():
    # build a FAISS index for all texts and save index + ids metadata
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, text FROM entries ORDER BY id ASC")
    rows = cur.fetchall()
    conn.close()
    if not rows:
        # nothing to index: remove index files if present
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
    # embeddings
    model = _get_embedding_model()
    embeddings = model.encode(texts, convert_to_numpy=True)
    faiss, np = _import_faiss()
    dim = embeddings.shape[1]
    index = faiss.IndexFlatL2(dim)
    index.add(np.array(embeddings, dtype="float32"))
    faiss.write_index(index, FAISS_PATH)
    with open(FAISS_PATH + ".meta", "w", encoding="utf-8") as f:
        json.dump(ids, f)
    return len(ids)

def semantic_search(query, top_k=5):
    if not os.path.exists(FAISS_PATH) or not os.path.exists(FAISS_PATH + ".meta"):
        return []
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
        # safety: ensure idx in range
        if idx < 0 or idx >= len(ids):
            continue
        entry_id = ids[idx]
        cur.execute("SELECT id, created_at, text FROM entries WHERE id=?", (entry_id,))
        row = cur.fetchone()
        if row:
            results.append({"id": row[0], "created_at": row[1], "text": row[2]})
    conn.close()
    return results

# convenience alias
init_db()  # ensure DB and jsonl exist on import

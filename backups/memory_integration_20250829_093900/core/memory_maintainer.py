import sqlite3
import json
import os
from datetime import datetime
import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

DB_PATH = os.path.expanduser("~/nomis_project/memory/retrieval.sqlite")
JSONL_PATH = os.path.expanduser("~/nomis_project/memory/entries.jsonl")
FAISS_PATH = os.path.expanduser("~/nomis_project/memory/retrieval_index.faiss")

# Загружаем модель для эмбеддингов
embedding_model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    return conn

def init_db():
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

def add_entry(text, source="api", metadata={}):
    created_at = datetime.utcnow().isoformat()
    conn = get_db()
    cur = conn.cursor()
    cur.execute("INSERT INTO entries (created_at, source, text, metadata) VALUES (?, ?, ?, ?)",
                (created_at, source, text, json.dumps(metadata)))
    conn.commit()
    entry_id = cur.lastrowid
    conn.close()
    with open(JSONL_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps({
            "created_at": created_at,
            "source": source,
            "text": text,
            "metadata": metadata
        }, ensure_ascii=False) + "\n")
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
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, text FROM entries")
    rows = cur.fetchall()
    conn.close()
    if not rows:
        return None
    texts = [r[1] for r in rows]
    ids = [r[0] for r in rows]
    embeddings = embedding_model.encode(texts)
    dim = embeddings.shape[1]
    index = faiss.IndexFlatL2(dim)
    index.add(np.array(embeddings, dtype="float32"))
    faiss.write_index(index, FAISS_PATH)
    with open(FAISS_PATH + ".meta", "w") as f:
        json.dump(ids, f)
    return len(ids)

def semantic_search(query, top_k=5):
    if not os.path.exists(FAISS_PATH):
        return []
    index = faiss.read_index(FAISS_PATH)
    with open(FAISS_PATH + ".meta") as f:
        ids = json.load(f)
    query_embedding = embedding_model.encode([query])
    D, I = index.search(np.array(query_embedding, dtype="float32"), top_k)
    conn = get_db()
    cur = conn.cursor()
    results = []
    for idx in I[0]:
        entry_id = ids[idx]
        cur.execute("SELECT id, created_at, text FROM entries WHERE id=?", (entry_id,))
        row = cur.fetchone()
        if row:
            results.append({"id": row[0], "created_at": row[1], "text": row[2]})
    conn.close()
    return results

# Инициализация при первом запуске
if __name__ == "__main__":
    init_db()
    print("DB initialized.")

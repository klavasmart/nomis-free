#!/usr/bin/env python3
# embedding_worker.py — генерация embeddings и FAISS index
import os
import pickle
import sqlite3

import faiss
from sentence_transformers import SentenceTransformer

DB = os.path.expanduser("~/nomis_project/memory_engine/storage.db")
EMB_FILE = os.path.expanduser("~/nomis_project/memory_engine/faiss_index.pkl")

model = SentenceTransformer("all-MiniLM-L6-v2")
index = faiss.IndexFlatL2(384)  # размер embedding


def fetch_texts():
    if not os.path.exists(DB):
        return []
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("SELECT id, text FROM memory")
    rows = cur.fetchall()
    conn.close()
    return rows


def build_index():
    texts = fetch_texts()
    if not texts:
        return
    ids, contents = zip(*texts)
    embeddings = model.encode(list(contents))
    index.add(embeddings)
    with open(EMB_FILE, "wb") as f:
        pickle.dump((index, ids), f)
    print("FAISS index updated.")


if __name__ == "__main__":
    build_index()

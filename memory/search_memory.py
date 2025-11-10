from __future__ import annotations

import json
import os
import pathlib
import sys

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

ROOT = pathlib.Path(__file__).resolve().parents[1]
MEM = ROOT / "memory"
EMB_MODEL = os.getenv("EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
TOPK = int(os.getenv("TOPK", "5"))


def load_meta(path: pathlib.Path):
    meta = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            meta.append(json.loads(line))
    return meta


def main():
    if len(sys.argv) < 2:
        print(
            'usage: search_memory.py "your question" [TOPK in env]', file=sys.stderr)
        sys.exit(2)
    query = sys.argv[1].strip()
    idx_path = MEM / "retrieval_index.faiss"
    meta_path = MEM / "retrieval_meta.jsonl"
    if not idx_path.exists() or not meta_path.exists():
        print("[ERR] index not found. Run bin/nomis-ingest.sh first.",
              file=sys.stderr)
        sys.exit(1)

    index = faiss.read_index(str(idx_path))
    meta = load_meta(meta_path)
    model = SentenceTransformer(EMB_MODEL)
    q = model.encode([query], normalize_embeddings=True)
    q = np.asarray(q, dtype="float32")
    D, I = index.search(q, TOPK)
    for rank, (i, score) in enumerate(zip(I[0], D[0]), start=1):
        r = meta[i]
        text = r["text"]
        if len(text) > 300:
            text = text[:300] + "…"
        print(f"\n[{rank}] score={score:.3f}  {r['title']}  ({r['source_type']})")
        print(f"     {r['source_path']}")
        print(f"     {text}")

#!/usr/bin/env python3
from core.memory_proxy import build_faiss_index, ensure_memory_files

ensure_memory_files()
print("Rebuilding FAISS index... (this may download models on first run)")
res = build_faiss_index()
print(res)

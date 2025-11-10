#!/usr/bin/env python3
import json
import sys

from core.memory_proxy import ensure_memory_files, search_faiss

ensure_memory_files()
if len(sys.argv) < 2:
    print("Usage: recall.py <query> [topk]")
    raise SystemExit(1)
q = " ".join(sys.argv[1:-0]) if len(sys.argv) > 1 else ""
topk = int(sys.argv[-1]) if len(sys.argv) > 2 and sys.argv[-1].isdigit() else 3
res = search_faiss(q, topk=topk)

print(json.dumps(res, ensure_ascii=False, indent=2))

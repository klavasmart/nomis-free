#!/usr/bin/env python3
import sys
from core.memory_proxy import search_faiss, ensure_memory_files
ensure_memory_files()
if len(sys.argv) < 2:
    print("Usage: recall.py <query> [topk]")
    raise SystemExit(1)
q = " ".join(sys.argv[1:-0]) if len(sys.argv)>1 else ""
topk = int(sys.argv[-1]) if len(sys.argv)>2 and sys.argv[-1].isdigit() else 3
res = search_faiss(q, topk=topk)
import json
print(json.dumps(res, ensure_ascii=False, indent=2))

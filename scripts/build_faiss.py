# scripts/build_faiss.py
import os

from core.faiss_indexer import FaissIndexer  # предположим, ты сделал обертку

from core.memory_maintainer import MemoryMaintainer

memory = MemoryMaintainer()
entries = memory.all_entries()  # или аналогичный метод

texts = [e["text"] for e in entries if "text" in e]

indexer = FaissIndexer(index_path="memory/retrieval_index.faiss")
indexer.build(texts)

print("FAISS index built:", os.path.exists("memory/retrieval_index.faiss"))

#!/usr/bin/env python3
import json
import os

MEMORY_DIR = os.path.expanduser("~/nomis_project/memory")
CONTINUUM_DIR = os.path.join(MEMORY_DIR, "continuum")
INDEX_FILE = os.path.join(MEMORY_DIR, "retrieval_index.json")


def build_retrieval_index():
    if not os.path.exists(CONTINUUM_DIR):
        os.makedirs(CONTINUUM_DIR)
    index = []
    files = sorted([f for f in os.listdir(
        CONTINUUM_DIR) if f.endswith(".json")])
    for f in files:
        path = os.path.join(CONTINUUM_DIR, f)
        with open(path, encoding="utf-8") as jf:
            data = json.load(jf)
            text = data.get("text", "")
            # минимальный поисковый индекс: текст + имя файла
            index.append({"file": f, "text": text})
    with open(INDEX_FILE, "w", encoding="utf-8") as idxf:
        json.dump({"index": index}, idxf, ensure_ascii=False, indent=2)
    print(f"✅ Retrieval index built: {len(index)} entries.")


if __name__ == "__main__":
    build_retrieval_index()

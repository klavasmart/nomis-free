#!/usr/bin/env python3
import csv
import json
import os

import faiss
import numpy as np

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV_FILE = os.path.join(BASE_DIR, "memory", "trading_data.csv")
JSONL_FILE = os.path.join(BASE_DIR, "memory", "trading_entries.jsonl")
FAISS_FILE = os.path.join(BASE_DIR, "memory", "trading_index.faiss")


def load_csv():
    entries = []
    with open(CSV_FILE, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            row_data = {
                "timestamp": row["timestamp"],
                "open": float(row["open"]),
                "high": float(row["high"]),
                "low": float(row["low"]),
                "close": float(row["close"]),
                "volume": float(row["volume"]),
            }
            entries.append(row_data)
    return entries


def save_jsonl(entries):
    with open(JSONL_FILE, "w") as f:
        for entry in entries:
            f.write(json.dumps(entry) + "\n")


def build_faiss_index(entries):
    vectors = np.array(
        [[e["open"], e["high"], e["low"], e["close"], e["volume"]]
            for e in entries],
        dtype="float32",
    )
    index = faiss.IndexFlatL2(vectors.shape[1])
    index.add(vectors)
    faiss.write_index(index, FAISS_FILE)
    print(f"FAISS index создан: {FAISS_FILE}")


def main():
    entries = load_csv()
    save_jsonl(entries)
    build_faiss_index(entries)
    print(f"Загружено {len(entries)} записей из {CSV_FILE}")


if __name__ == "__main__":
    main()

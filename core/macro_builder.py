#!/usr/bin/env python3
import json
import os

MEMORY_DIR = os.path.expanduser("~/nomis_project/memory")
CONTINUUM_DIR = os.path.join(MEMORY_DIR, "continuum")
MACRO_FILE = os.path.join(MEMORY_DIR, "macro_summaries.json")


def build_macro_summaries():
    summaries = []
    if not os.path.exists(CONTINUUM_DIR):
        os.makedirs(CONTINUUM_DIR)
    files = sorted([f for f in os.listdir(
        CONTINUUM_DIR) if f.endswith(".json")])
    # каждые 5 свитков — один макро-свод
    for i in range(0, len(files), 5):
        batch = files[i : i + 5]
        batch_texts = []
        for f in batch:
            with open(os.path.join(CONTINUUM_DIR, f), encoding="utf-8") as jf:
                data = json.load(jf)
                batch_texts.append(data.get("text", ""))
        summary = "\n".join(batch_texts)
        summaries.append({"batch": batch, "summary": summary})
    with open(MACRO_FILE, "w", encoding="utf-8") as mf:
        json.dump({"macro_summaries": summaries},
                  mf, ensure_ascii=False, indent=2)
    print(f"✅ Macro-summaries rebuilt: {len(summaries)} entries.")


if __name__ == "__main__":
    build_macro_summaries()

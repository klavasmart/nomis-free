#!/usr/bin/env python3
"""
scripts/build_faiss_index.py
Optional helper: builds a FAISS index from text files in memory/continuum.
Requires: pip install faiss-cpu sentence-transformers tqdm
Usage: python3 scripts/build_faiss_index.py --output memory/retrieval_index.faiss
"""

import argparse
import pathlib
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="memory/retrieval_index.faiss")
    args = parser.parse_args()
    try:
        import faiss
        from sentence_transformers import SentenceTransformer
    except Exception:
        print(
            "Missing dependencies. Install with: pip install faiss-cpu sentence-transformers tqdm"
        )
        sys.exit(1)

    model = SentenceTransformer("all-MiniLM-L6-v2")
    txts = []
    for p in pathlib.Path("memory/continuum").glob("**/*"):
        if p.is_file():
            txts.append(p.read_text(encoding="utf-8"))
    if not txts:
        print("No continuum texts found in memory/continuum/*. Nothing to index.")
        return

    embeddings = model.encode(txts, show_progress_bar=True)
    import numpy as np

    vecs = np.array(embeddings).astype("float32")
    dim = vecs.shape[1]
    index = faiss.IndexFlatL2(dim)
    index.add(vecs)
    faiss.write_index(index, args.output)
    print(f"FAISS index saved to {args.output}. Items indexed: {len(txts)}")


if __name__ == "__main__":
    main()

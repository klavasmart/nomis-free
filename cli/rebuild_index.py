#!/usr/bin/env python3
"""
Utility: rebuild FAISS index from all files under memory/continuum (if embedder+faiss available).
"""

from core.memory_proxy import MemoryProxy

if __name__ == "__main__":
    mp = MemoryProxy()
    mp.rebuild_index()
    print("rebuild_index complete")

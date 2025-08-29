import json
import faiss
import numpy as np
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONTINUUM_DIR = os.path.join(BASE_DIR, "continuum")
INDEX_FILE = os.path.join(BASE_DIR, "retrieval_index.faiss")

# Сбор всех текстов из continuum
texts = []
for fname in os.listdir(CONTINUUM_DIR):
    path = os.path.join(CONTINUUM_DIR, fname)
    if os.path.isfile(path) and path.endswith(".json"):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            for item in data:
                texts.append(item.get("content", ""))

# Простейший векторизатор (bag-of-words как пример)
def vectorize(text):
    vec = np.zeros(512, dtype='float32')
    for i, c in enumerate(text):
        vec[i % 512] += ord(c)
    return vec

vectors = np.array([vectorize(t) for t in texts], dtype='float32')
index = faiss.IndexFlatL2(512)
index.add(vectors)
faiss.write_index(index, INDEX_FILE)

print(f"✅ Индекс FAISS создан: {INDEX_FILE}, {len(texts)} записей.")

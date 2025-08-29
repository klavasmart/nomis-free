import os, json, time, glob, traceback
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
MEM_DIR = BASE / "memory"
CONT_DIR = MEM_DIR / "continuum"
SHORT_TERM_FILE = MEM_DIR / "short_term.json"
MACRO_FILE = MEM_DIR / "macro_summaries.json"
RETRIEVAL_INDEX = MEM_DIR / "retrieval_index.faiss"
RETRIEVAL_META = MEM_DIR / "retrieval_meta.json"

# Try optional deps
try:
    import numpy as np
    from sentence_transformers import SentenceTransformer
    import faiss
    HAS_EMBED = True
except Exception:
    np = None
    SentenceTransformer = None
    faiss = None
    HAS_EMBED = False

EMBED_MODEL = "all-MiniLM-L6-v2"
SHORT_TERM_LIMIT = 12
MACRO_TRIGGER = 5

def ensure_memory_files():
    MEM_DIR.mkdir(parents=True, exist_ok=True)
    CONT_DIR.mkdir(parents=True, exist_ok=True)
    if not SHORT_TERM_FILE.exists():
        SHORT_TERM_FILE.write_text("[]", encoding="utf-8")
    if not MACRO_FILE.exists():
        MACRO_FILE.write_text("[]", encoding="utf-8")
    if not RETRIEVAL_INDEX.exists():
        RETRIEVAL_INDEX.write_text("", encoding="utf-8")
    if not RETRIEVAL_META.exists():
        RETRIEVAL_META.write_text("{}", encoding="utf-8")

def list_svitki():
    ensure_memory_files()
    files = sorted(CONT_DIR.glob("*"), key=lambda p: p.stat().st_mtime)
    items = []
    for f in files:
        try:
            items.append({"path": str(f), "text": f.read_text(encoding="utf-8")})
        except Exception:
            pass
    return items

def add_svitok(title: str, body: str):
    ensure_memory_files()
    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    fname = CONT_DIR / f"{ts}__{title.replace(' ','_')}.svt.txt"
    content = f"{title}\n\n{body}\n"
    fname.write_text(content, encoding="utf-8")
    return str(fname)

def load_short_term():
    ensure_memory_files()
    try:
        with open(SHORT_TERM_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []

def save_short_term(buf):
    ensure_memory_files()
    with open(SHORT_TERM_FILE, "w", encoding="utf-8") as f:
        json.dump(buf[:SHORT_TERM_LIMIT], f, ensure_ascii=False, indent=2)

def append_short_term(user_msg, reply):
    buf = load_short_term()
    entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "user": user_msg, "reply": reply}
    buf.insert(0, entry)
    save_short_term(buf)
    if len(buf) > SHORT_TERM_LIMIT:
        compress_short_term(buf)

def compress_short_term(buf=None):
    ensure_memory_files()
    if buf is None:
        buf = load_short_term()
    texts = [(e.get("user","")+" "+e.get("reply","")).strip() for e in buf if (e.get("user") or e.get("reply"))]
    if not texts:
        return None
    try:
        if HAS_EMBED and SentenceTransformer is not None:
            model = SentenceTransformer(EMBED_MODEL)
            emb = model.encode(texts, convert_to_numpy=True)
            emb = emb / (np.linalg.norm(emb, axis=1, keepdims=True)+1e-9)
            k = min(3, len(texts))
            mean = emb.mean(axis=0, keepdims=True)
            sims = emb.dot(mean.T).squeeze()
            idx = sims.argsort()[::-1][:k]
            reps = [texts[i] for i in idx]
            summary = " || ".join([r[:300].replace("\n"," ") for r in reps])
        else:
            reps = texts[:3]
            summary = " || ".join([r[:300].replace("\n"," ") for r in reps])
    except:
        reps = texts[:3]
        summary = " || ".join([r[:300].replace("\n"," ") for r in reps])
    try:
        macros = []
        if MACRO_FILE.exists():
            macros = json.loads(MACRO_FILE.read_text(encoding="utf-8") or "[]")
        ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        macros.insert(0, {"ts": ts, "summary": summary})
        MACRO_FILE.write_text(json.dumps(macros, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    return summary

def build_faiss_index(embedding_model_name=EMBED_MODEL, force_rebuild=False):
    ensure_memory_files()
    try:
        if not HAS_EMBED:
            return {"status":"no_embeddings"}
        model = SentenceTransformer(embedding_model_name)
        items = list_svitki()
        if not items:
            return {"status":"no_items"}
        texts = [it["text"] for it in items]
        import numpy as np
        embs = model.encode(texts, convert_to_numpy=True)
        embs = embs / (np.linalg.norm(embs, axis=1, keepdims=True)+1e-9)
        d = embs.shape[1]
        import faiss
        index = faiss.IndexFlatIP(d)
        index.add(embs.astype('float32'))
        faiss.write_index(index, str(RETRIEVAL_INDEX))
        meta = {"dim": d, "count": len(texts), "items": [{"id":i,"path":it["path"],"snippet":it["text"][:400].replace("\n"," ")} for i,it in enumerate(items)]}
        RETRIEVAL_META.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"status":"ok", "count": len(texts)}
    except Exception as e:
        traceback.print_exc()
        return {"status":"error", "error": str(e)}

def search_faiss(query, topk=3, embedding_model_name=EMBED_MODEL):
    ensure_memory_files()
    try:
        if not HAS_EMBED:
            return {"status":"no_embeddings"}
        import faiss, numpy as np
        if not RETRIEVAL_INDEX.exists():
            return {"status":"no_index"}
        index = faiss.read_index(str(RETRIEVAL_INDEX))
        model = SentenceTransformer(embedding_model_name)
        qv = model.encode([query], convert_to_numpy=True)
        qv = qv / (np.linalg.norm(qv, axis=1, keepdims=True)+1e-9)
        D, I = index.search(qv.astype('float32'), topk)
        meta = json.loads(RETRIEVAL_META.read_text(encoding="utf-8") or "{}")
        results = []
        for score, idx in zip(D[0], I[0]):
            if idx < 0:
                continue
            item = meta.get("items", [])[int(idx)] if meta else None
            results.append({"score": float(score), "path": item.get("path") if item else None, "snippet": item.get("snippet") if item else None})
        return {"status":"ok", "results": results}
    except Exception as e:
        traceback.print_exc()
        return {"status":"error", "error": str(e)}

# -------------------------------
# Класс для тестов
# -------------------------------
class MemoryProxy:
    @staticmethod
    def list_recent_svitki(limit=5):
        return list_svitki()[-limit:]

    @staticmethod
    def add_entry_short_term(user_msg, reply):
        append_short_term(user_msg, reply)

    @staticmethod
    def build_index():
        return build_faiss_index()

    @staticmethod
    def search_index(query, topk=3):
        return search_faiss(query, topk)

    @staticmethod
    def has_embeddings():
        return HAS_EMBED

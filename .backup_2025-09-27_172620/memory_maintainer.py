import os, json, sqlite3, json, sqlite3, time
from datetime import datetime
from typing import Optional, Dict, Any, List

import faiss
import numpy as np

IDEMPOTENCY_SCHEMA = """
CREATE TABLE IF NOT EXISTS idempotency_cache (
  request_id TEXT PRIMARY KEY,
  route TEXT NOT NULL,
  answer TEXT NOT NULL,
  meta   TEXT,
  ts     TEXT NOT NULL
);
"""

ENTRIES_SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
  id   TEXT PRIMARY KEY,
  ts   TEXT NOT NULL,
  role TEXT NOT NULL,
  text TEXT NOT NULL,
  meta TEXT
);
"""

FTS_SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS entries_fts USING fts5(
  text, role, meta, id UNINDEXED, ts UNINDEXED, tokenize=porter
);
"""

c
    def search(self, q: str, top_k: int = 5, sid: str = None):
        q = (q or "").strip()
        if not q:
            return {"engine": "none", "hits": []}

        # FAISS
        faiss_hits = []
        try:
            index, ids = self._load_faiss()
            if index and ids:
                try:
                    qv = self._embed([q])
                    k = min(max(top_k, 5), len(ids))
                    D, I = index.search(qv, k)
                    for score, idx in zip(D[0].tolist(), I[0].tolist()):
                        if idx >= 0:
                            faiss_hits.append((ids[idx], float(score)))
                except Exception:
                    pass
        except Exception:
            pass

        # FTS5 with fallback to LIKE
        fts_hits = []
        with self._sqlite() as con:
            try:
                rows = con.execute(
                    "SELECT id, bm25(entries_fts, 1.2, 0.75) AS s "
                    "FROM entries_fts WHERE entries_fts MATCH ? "
                    "ORDER BY s LIMIT ?",
                    (q, max(top_k, 5)),
                ).fetchall()
                for eid, s_ in rows:
                    try:
                        score = 1.0 / (1.0 + float(s_))
                    except Exception:
                        score = 0.5
                    fts_hits.append((eid, float(score)))
            except Exception:
                try:
                    like = f"%{q}%"
                    rows = con.execute(
                        "SELECT id, 0.5 AS s FROM entries "
                        "WHERE text LIKE ? OR role LIKE ? OR meta LIKE ? "
                        "LIMIT ?",
                        (like, like, like, max(top_k, 5)),
                    ).fetchall()
                    for eid, s_ in rows:
                        fts_hits.append((eid, float(s_)))
                except Exception:
                    pass

        # merge
        scores = {}
        for eid, sc in faiss_hits:
            scores[eid] = max(scores.get(eid, 0.0), sc)
        for eid, sc in fts_hits:
            scores[eid] = max(scores.get(eid, 0.0), sc)

        if not scores:
            return {"engine": "hybrid", "hits": []}

        eids = list(scores.keys())
        if not eids:
            return {"engine": "hybrid", "hits": []}

        ph = ",".join(["?"] * len(eids))
        with self._sqlite() as con:
            rows = con.execute(
                f"SELECT id, ts, role, text, meta FROM entries WHERE id IN ({ph})",
                eids,
            ).fetchall()

        id2row = {}
        for rid, ts, role, text, meta_json in rows:
            try:
                meta = json.loads(meta_json or "{}")
            except Exception:
                meta = {}
            id2row[rid] = {"ts": ts, "role": role, "text": text, "meta": meta}

        hits = []
        for eid in eids:
            base = {"id": eid, "score": float(scores.get(eid, 0.0))}
            base.update(id2row.get(eid, {}))
            hits.append(base)

        if sid:
            hits = [h for h in hits if (h.get("meta", {}).get("session_id") == sid)]

        hits = sorted(hits, key=lambda x: x.get("score", 0.0), reverse=True)[:top_k]
        return {"engine": "hybrid", "hits": hits}
lass MemoryMaintainer:
    def __init__(self,
                 entries_jsonl_path: str="storage/entries.jsonl",
                 sqlite_path: str="memory/retrieval.sqlite",
                 faiss_index_path: str="memory/retrieval_index.faiss",
                 faiss_meta_path: str="memory/retrieval_meta.json",
                 embed_model_name: str="sentence-transformers/all-MiniLM-L6-v2"):
        self.entries_jsonl_path = entries_jsonl_path
        self.sqlite_path = sqlite_path
        self.faiss_index_path = faiss_index_path
        self.faiss_meta_path = faiss_meta_path
        self.embed_model_name = embed_model_name
        self._embedder = None
        self._dim = None
        self._has_session_col = False

        os.makedirs(os.path.dirname(entries_jsonl_path), exist_ok=True)
        os.makedirs(os.path.dirname(sqlite_path), exist_ok=True)
        os.makedirs(os.path.dirname(faiss_index_path), exist_ok=True)

        with self._sqlite() as con:
            con.executescript(ENTRIES_SCHEMA)
            con.executescript(FTS_SCHEMA)
            con.executescript(IDEMPOTENCY_SCHEMA)
            self._ensure_session_column(con)

    # ---- low-level ---------------------------------------------------------
    def _sqlite(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.sqlite_path, check_same_thread=False)
        con.execute("PRAGMA journal_mode=WAL;")
        con.execute("PRAGMA synchronous=NORMAL;")
        return con

    def _ensure_session_column(self, con: sqlite3.Connection) -> None:
        cols = {r[1] for r in con.execute("PRAGMA table_info(entries)")}
        if "session_id" not in cols:
            try:
                con.execute("ALTER TABLE entries ADD COLUMN session_id TEXT")
            except sqlite3.Error:
                pass
        try:
            con.execute("CREATE INDEX IF NOT EXISTS idx_entries_session_ts ON entries(session_id, ts)")
        except sqlite3.Error:
            pass
        cols2 = {r[1] for r in con.execute("PRAGMA table_info(entries)")}
        self._has_session_col = "session_id" in cols2

    # ---- entries I/O -------------------------------------------------------
    def add_entry(self, role: str, text: str, meta: Optional[Dict[str,Any]]=None) -> str:
        _id = f"msg_{int(time.time()*1000)}_{abs(hash((role,text)))%1_000_000}"
        ts = datetime.utcnow().isoformat()+"Z"
        m = meta or {}
        sid = m.get("session_id")
        meta_json = json.dumps(m, ensure_ascii=False)

        # JSONL — источник истины
        with open(self.entries_jsonl_path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"id":_id,"ts":ts,"role":role,"text":text,"meta":m}, ensure_ascii=False)+"\n")

        # SQLite + FTS
        with self._sqlite() as con:
            self._ensure_session_column(con)
            try:
                if self._has_session_col:
                    con.execute("INSERT OR REPLACE INTO entries (id,ts,role,text,meta,session_id) VALUES (?,?,?,?,?,?)",
                                (_id, ts, role, text, meta_json, sid))
                else:
                    con.execute("INSERT OR REPLACE INTO entries (id,ts,role,text,meta) VALUES (?,?,?,?,?)",
                                (_id, ts, role, text, meta_json))
            except sqlite3.Error:
                con.execute("INSERT OR REPLACE INTO entries (id,ts,role,text,meta) VALUES (?,?,?,?,?)",
                            (_id, ts, role, text, meta_json))
            try:
                con.execute("INSERT INTO entries_fts (text,role,meta,id,ts) VALUES (?,?,?,?,?)",
                            (text, role, meta_json, _id, ts))
            except sqlite3.Error:
                pass
        return _id

    def recent(self, n:int=20):
        with self._sqlite() as con:
            rows = con.execute("SELECT id,ts,role,text,meta FROM entries ORDER BY ts DESC LIMIT ?", (n,)).fetchall()
        return [{"id":i,"ts":ts,"role":r,"text":t,"meta":json.loads(m or "{}")} for i,ts,r,t,m in rows]

    # ---- idempotency -------------------------------------------------------
    def ensure_aux_tables(self):
        with self._sqlite() as con:
            con.executescript(IDEMPOTENCY_SCHEMA)
            self._ensure_session_column(con)

    def idempotency_lookup(self, request_id: str):
        with self._sqlite() as con:
            row = con.execute("SELECT route,answer,meta,ts FROM idempotency_cache WHERE request_id=?",(request_id,)).fetchone()
        if not row: return None
        route, answer, meta, ts = row
        return {"request_id":request_id,"route":route,"answer":answer,"meta":json.loads(meta or "{}"),"ts":ts}

    def idempotency_save(self, request_id: str, route: str, answer: str, meta=None):
        with self._sqlite() as con:
            con.execute("INSERT OR REPLACE INTO idempotency_cache (request_id,route,answer,meta,ts) VALUES (?,?,?,?,?)",
                        (request_id, route, answer, json.dumps(meta or {}, ensure_ascii=False), datetime.utcnow().isoformat()+"Z"))

    # ---- embeddings (lazy) -------------------------------------------------
    def _ensure_embedder(self):
        if self._embedder is not None:
            return
        try:
            from sentence_transformers import SentenceTransformer
            self._embedder = SentenceTransformer(self.embed_model_name)
            self._dim = int(self._embedder.get_sentence_embedding_dimension())
        except Exception:
            self._embedder = None
            self._dim = 384

    def _embed(self, texts: List[str]) -> np.ndarray:
        self._ensure_embedder()
        if self._embedder is None:
            raise RuntimeError("embedder_unavailable")
        embs = self._embedder.encode(texts, show_progress_bar=False, convert_to_numpy=True, normalize_embeddings=True)
        if embs.ndim == 1:
            embs = np.expand_dims(embs, 0)
        return embs.astype("float32")

    # ---- FAISS -------------------------------------------------------------
    def _load_faiss(self):
        if not os.path.exists(self.faiss_index_path): return None, []
        index = faiss.read_index(self.faiss_index_path)
        meta = {}
        if os.path.exists(self.faiss_meta_path):
            with open(self.faiss_meta_path,"r",encoding="utf-8") as f: meta = json.load(f)
        ids = meta.get("ids", [])
        return index, ids

    def reindex_faiss(self):
        with self._sqlite() as con:
            rows = con.execute("SELECT id, text FROM entries ORDER BY ts ASC").fetchall()
        rows = [(i,t) for (i,t) in rows if (t or "").strip()]
        try:
            if rows:
                ids, texts = zip(*rows)
                embs = self._embed(list(texts))
                index = faiss.IndexFlatIP(embs.shape[1])
                index.add(embs)
                faiss.write_index(index, self.faiss_index_path)
                meta = {"model":self.embed_model_name,"count":len(ids),"ids":list(ids),"built_at":datetime.utcnow().isoformat()+"Z"}
                with open(self.faiss_meta_path,"w",encoding="utf-8") as f: json.dump(meta,f,ensure_ascii=False,indent=2)
                return {"ok": True, "count": len(ids), "dim": int(embs.shape[1])}
        except Exception:
            pass
        self._ensure_embedder()
        dim = int(self._dim or 384)
        index = faiss.IndexFlatIP(dim)
        faiss.write_index(index, self.faiss_index_path)
        meta = {"model":self.embed_model_name, "count":0, "ids":[], "built_at":datetime.utcnow().isoformat()+"Z", "note":"empty index (no embedder or no rows)"}
        with open(self.faiss_meta_path,"w",encoding="utf-8") as f: json.dump(meta,f,ensure_ascii=False,indent=2)
        return {"ok": True, "count": 0, "dim": dim}

    def reindex_faiss_empty(self):
        os.makedirs(os.path.dirname(self.faiss_index_path), exist_ok=True)
        self._ensure_embedder()
        dim = int(self._dim or 384)
        index = faiss.IndexFlatIP(dim)
        faiss.write_index(index, self.faiss_index_path)
        meta = {"model": self.embed_model_name, "count": 0, "ids": [], "built_at": datetime.utcnow().isoformat()+"Z", "note": "empty index fallback"}
        os.makedirs(os.path.dirname(self.faiss_meta_path), exist_ok=True)
        with open(self.faiss_meta_path,"w",encoding="utf-8") as f: json.dump(meta,f,ensure_ascii=False)
        return {"ok": True, "count": 0, "dim": dim, "fallback": "empty-index"}

    # ---- search (hybrid, sid-aware) ---------------------------------------
    def search(self, q: str, top_k: int=5, sid: Optional[str]=None):
        q = (q or "").strip()
        if not q: return {"engine":"none","hits":[]}

        # FAISS (глобально)
        faiss_hits=[]
        try:
            index, ids = self._load_faiss()
            if index and ids:
                try:
                    qv = self._embed([q])
                    D,I = index.search(qv, min(max(top_k,5), len(ids)))
                    for score, idx in zip(D[0].tolist(), I[0].tolist()):
                        if idx < 0: continue
                        eid = ids[idx]; faiss_hits.append((eid, float(score)))
                except Exception:
                    pass
        except Exception:
            pass

        # FTS5
        fts_hits=[]
        with self._sqlite() as con:
            try:
                rows = con.execute(
                    "SELECT id, bm25(entries_fts, 1.2, 0.75) AS s FROM entries_fts WHERE entries_fts MATCH ? ORDER BY s LIMIT ?",
                    (q, max(top_k,5))
                ).fetchall()
                for eid, s in rows: fts_hits.append((eid, 1.0/(1.0+float(s))))
            except sqlite3.Error:
                pass

        scores={}
        for eid, s in faiss_hits: scores[eid] = max(scores.get(eid, 0.0), s)
        for eid, s in fts_hits:   scores[eid] = max(scores.get(eid, 0.0), s)

        if not scores: return {"engine":"hybrid","hits":[]}
        eids = list(scores.keys())
        ph = ",".join(["?"]*len(eids))
        with self._sqlite() as con:
            rows = con.execute(f"SELECT id, ts, role, text, meta, COALESCE(session_id, ) FROM entries WHERE id IN ({ph})", eids).fetchall()

        by_id = {}
        for rid, ts, role, text, meta, row_sid in rows:
            try: meta_obj = json.loads(meta or "{}")
            except Exception: meta_obj = {}
            by_id[rid] = {"ts":ts,"role":role,"text":text,"meta":meta_obj,"session_id": row_sid}

        hits = []
        for eid in scores.keys():
            obj = by_id.get(eid)
            if not obj: continue
            if sid and obj.get("session_id") != sid:
                continue
            hits.append({"id":eid, "score":scores[eid], **{k:v for k,v in obj.items() if k != "session_id"}})

        hits = sorted(hits, key=lambda x: x["score"], reverse=True)[:top_k]
        return {"engine":"hybrid","hits":hits}

    def embeddings_status(self):
        try:
            self._ensure_embedder()
            return {"available": self._embedder is not None, "model": self.embed_model_name if self._embedder else None, "dim": self._dim or 384}
        except Exception:
            return {"available": False, "model": None, "dim": 384}

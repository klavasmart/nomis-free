# core/memory_maintainer.py
# -*- coding: utf-8 -*-

import os, json, sqlite3, hashlib, time
from datetime import datetime
from typing import Optional, Dict, Any, List, Tuple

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

# NB: базовая схема без session_id — ниже мы гарантированно добавим колонку ALTER-ом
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
  text, role, meta, id UNINDEXED, ts UNINDEXED, tokenize='porter'
);
"""

class MemoryMaintainer:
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
        self._embedder = None   # лениво
        self._dim = None        # узнаем при первой загрузке
        os.makedirs(os.path.dirname(entries_jsonl_path), exist_ok=True)
        os.makedirs(os.path.dirname(sqlite_path), exist_ok=True)
        os.makedirs(os.path.dirname(faiss_index_path), exist_ok=True)
        with self._sqlite() as con:
            con.executescript(ENTRIES_SCHEMA)
            con.executescript(FTS_SCHEMA)
            con.executescript(IDEMPOTENCY_SCHEMA)
            self._ensure_session_columns(con)

    # ------------- low-level -------------
    def _sqlite(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.sqlite_path, check_same_thread=False)
        con.execute("PRAGMA journal_mode=WAL;")
        con.execute("PRAGMA synchronous=NORMAL;")
        return con

    def _ensure_session_columns(self, con: sqlite3.Connection) -> None:
        """Добавить entries.session_id и индекс, если их нет."""
        try:
            cols = {r[1] for r in con.execute("PRAGMA table_info(entries)")}
            if "session_id" not in cols:
                con.execute("ALTER TABLE entries ADD COLUMN session_id TEXT")
            # индекс для быстрых выборок по сессии
            con.execute("CREATE INDEX IF NOT EXISTS idx_entries_session_ts ON entries(session_id, ts)")
        except sqlite3.Error:
            # максимально мягко: если что-то не так, просто идём дальше
            pass

    # ------------- entries IO -------------
    def add_entry(self, role: str, text: str, meta: Optional[Dict[str,Any]]=None) -> str:
        """Добавляет запись и, если meta содержит session_id, пишет его в отдельную колонку."""
        _id = f"msg_{int(time.time()*1000)}_{abs(hash((role,text)))%1_000_000}"
        ts = datetime.utcnow().isoformat()+"Z"
        meta = meta or {}
        session_id = meta.get("session_id")
        meta_json = json.dumps(meta, ensure_ascii=False)

        # JSONL — как источник истины с полным meta
        with open(self.entries_jsonl_path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"id":_id,"ts":ts,"role":role,"text":text,"meta":meta}, ensure_ascii=False)+"\n")

        # SQLite + FTS (session_id — в отдельную колонку)
        with self._sqlite() as con:
            self._ensure_session_columns(con)
            try:
                con.execute(
                    "INSERT OR REPLACE INTO entries (id,ts,role,text,meta,session_id) VALUES (?,?,?,?,?,?)",
                    (_id, ts, role, text, meta_json, session_id)
                )
            except sqlite3.OperationalError:
                # на непредвиденной схеме откатываемся на старый формат (без session_id)
                con.execute(
                    "INSERT OR REPLACE INTO entries (id,ts,role,text,meta) VALUES (?,?,?,?,?)",
                    (_id, ts, role, text, meta_json)
                )
            con.execute(
                "INSERT INTO entries_fts (text,role,meta,id,ts) VALUES (?,?,?,?,?)",
                (text, role, meta_json, _id, ts)
            )
        return _id

    def recent(self, n:int=20) -> List[Dict[str, Any]]:
        with self._sqlite() as con:
            rows = con.execute("SELECT id,ts,role,text,meta FROM entries ORDER BY ts DESC LIMIT ?", (n,)).fetchall()
        return [{"id":i,"ts":ts,"role":r,"text":t,"meta":json.loads(m or "{}")} for i,ts,r,t,m in rows]

    # ------------- idempotency -------------
    def ensure_aux_tables(self):
        with self._sqlite() as con:
            con.executescript(IDEMPOTENCY_SCHEMA)
            self._ensure_session_columns(con)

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

    # ------------- embeddings (lazy) -------------
    def _ensure_embedder(self):
        if self._embedder is not None:
            return
        try:
            from sentence_transformers import SentenceTransformer
            self._embedder = SentenceTransformer(self.embed_model_name)
            self._dim = int(self._embedder.get_sentence_embedding_dimension())
        except Exception:
            self._embedder = None
            self._dim = 384  # дефолт на всякий случай

    def _embed(self, texts: List[str]) -> np.ndarray:
        self._ensure_embedder()
        if self._embedder is None:
            raise RuntimeError("embedder_unavailable")
        embs = self._embedder.encode(texts, show_progress_bar=False, convert_to_numpy=True, normalize_embeddings=True)
        if embs.ndim == 1:
            embs = np.expand_dims(embs, 0)
        return embs.astype("float32")

    # ------------- FAISS -------------
    def _load_faiss(self):
        if not os.path.exists(self.faiss_index_path): return None, []
        index = faiss.read_index(self.faiss_index_path)
        meta = {}
        if os.path.exists(self.faiss_meta_path):
            with open(self.faiss_meta_path,"r",encoding="utf-8") as f: meta = json.load(f)
        ids = meta.get("ids", [])
        return index, ids

    def reindex_faiss(self):
        # пытаемся нормальный reindex; если эмбеддер недоступен — создаём пустой индекс
        with self._sqlite() as con:
            rows = con.execute("SELECT id, text FROM entries ORDER BY ts ASC").fetchall()
        rows = [(i,t) for (i,t) in rows if (t or '').strip()]

        try:
            embs = None
            if rows:
                ids, texts = zip(*rows)
                embs = self._embed(list(texts))   # может бросить если нет эмбеддера
                index = faiss.IndexFlatIP(embs.shape[1])
                index.add(embs)
                faiss.write_index(index, self.faiss_index_path)
                meta = {"model":self.embed_model_name,"count":len(ids),"ids":list(ids),"built_at":datetime.utcnow().isoformat()+"Z"}
                with open(self.faiss_meta_path,"w",encoding="utf-8") as f: json.dump(meta,f,ensure_ascii=False,indent=2)
                return {"ok": True, "count": len(ids), "dim": int(embs.shape[1])}
        except Exception:
            pass

        # empty index
        self._ensure_embedder()
        dim = int(self._dim or 384)
        index = faiss.IndexFlatIP(dim)
        faiss.write_index(index, self.faiss_index_path)
        meta = {"model":self.embed_model_name, "count":0, "ids":[], "built_at":datetime.utcnow().isoformat()+"Z", "note":"empty index (no embedder or no rows)"}
        with open(self.faiss_meta_path,"w",encoding="utf-8") as f: json.dump(meta,f,ensure_ascii=False,indent=2)
        return {"ok": True, "count": 0, "dim": dim}

    # ------------- search (hybrid + sid) -------------
    def search(self, q: str, top_k: int=5, sid: Optional[str]=None):
        q = (q or "").strip()
        if not q: return {"engine":"none","hits":[]}

        # FAISS (без фильтра; отфильтруем на этапе выборки деталей)
        faiss_hits: List[Tuple[str, float]] = []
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

        # FTS5 c фильтром по session_id (через join на entries)
        fts_hits: List[Tuple[str, float]] = []
        with self._sqlite() as con:
            try:
                sql = (
                    "SELECT e.id, bm25(entries_fts, 1.2, 0.75) AS s "
                    "FROM entries_fts "
                    "JOIN entries e ON e.id = entries_fts.id "
                    "WHERE entries_fts MATCH ? "
                )
                params = [q]
                if sid:
                    sql += "AND e.session_id = ? "
                    params.append(sid)
                sql += "ORDER BY s LIMIT ?"
                params.append(max(top_k,5))
                rows = con.execute(sql, params).fetchall()
                for eid, s in rows:
                    # у bm25 меньше — лучше; нормализуем в (0..1]
                    score = 1.0/(1.0+float(s)) if s is not None else 0.0
                    fts_hits.append((eid, score))
            except sqlite3.Error:
                pass

        # Слияние
        scores: Dict[str, float] = {}
        for eid, s in faiss_hits: scores[eid] = max(scores.get(eid, 0.0), s)
        for eid, s in fts_hits:   scores[eid] = max(scores.get(eid, 0.0), s)
        if not scores:
            return {"engine":"hybrid","hits":[]}

        # Детали: применим фильтр sid здесь тоже (для FAISS-хитов извне сессии)
        eids = list(scores.keys())
        ph = ",".join(["?"]*len(eids))
        with self._sqlite() as con:
            if sid:
                rows = con.execute(
                    f"SELECT id, ts, role, text, meta FROM entries WHERE id IN ({ph}) AND session_id = ?",
                    eids+[sid]
                ).fetchall()
            else:
                rows = con.execute(
                    f"SELECT id, ts, role, text, meta FROM entries WHERE id IN ({ph})",
                    eids
                ).fetchall()
        m = {rid: {"ts":ts,"role":role,"text":text,"meta":json.loads(meta or "{}")} for (rid,ts,role,text,meta) in rows}
        hits = sorted(
            [{"id":eid, "score":scores[eid], **m.get(eid, {})} for eid in scores.keys() if eid in m],
            key=lambda x: x["score"], reverse=True
        )[:top_k]
        return {"engine":"hybrid","hits":hits}

    # ------------- embeddings status / fallbacks -------------
    def embeddings_status(self):
        try:
            self._ensure_embedder()
            return {"available": self._embedder is not None, "model": self.embed_model_name if self._embedder else None, "dim": self._dim or 384}
        except Exception:
            return {"available": False, "model": None, "dim": 384}

    def reindex_faiss_empty(self):
        os.makedirs(os.path.dirname(self.faiss_index_path), exist_ok=True)
        self._ensure_embedder()
        dim = int(self._dim or 384)
        index = faiss.IndexFlatIP(dim)
        faiss.write_index(index, self.faiss_index_path)
        meta = {"model": self.embed_model_name, "count": 0, "ids": [], "built_at": datetime.utcnow().isoformat()+"Z", "note": "empty index fallback"}
        os.makedirs(os.path.dirname(self.faiss_meta_path), exist_ok=True)
        with open(self.faiss_meta_path,"w",encoding="utf-8") as f: json.dump(meta,f,ensure_ascii=False,indent=2)
        return {"ok": True, "count": 0, "dim": dim, "fallback": "empty-index"}

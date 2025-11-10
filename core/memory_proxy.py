import json
import os
import time
import traceback
from pathlib import Path
from typing import Any

from core.memory_maintainer import MemoryMaintainer

BASE = Path(__file__).resolve().parent.parent
MEM_DIR = BASE / "memory"
CONT_DIR = MEM_DIR / "continuum"
SHORT_TERM_FILE = MEM_DIR / "short_term.json"
MACRO_FILE = MEM_DIR / "macro_summaries.json"
RETRIEVAL_INDEX = MEM_DIR / "retrieval_index.faiss"
RETRIEVAL_META = MEM_DIR / "retrieval_meta.json"

# Try optional deps
try:
    import faiss
    import numpy as np

    HAS_EMBED = True
except Exception:
    np = None
    faiss = None
    HAS_EMBED = False

try:
    from sentence_transformers import SentenceTransformer
except Exception:
    SentenceTransformer = None
    HAS_EMBED = False

if os.environ.get("NOMIS_DISABLE_EMBEDDINGS") == "1":  # honour offline settings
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
            items.append(
                {"path": str(f), "text": f.read_text(encoding="utf-8")})
        except Exception:
            pass
    return items


def add_svitok(title: str, body: str, *, register: bool = True):
    ensure_memory_files()
    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    fname = CONT_DIR / f"{ts}__{title.replace(' ', '_')}.svt.txt"
    content = f"{title}\n\n{body}\n"
    fname.write_text(content, encoding="utf-8")
    if register:
        metadata = {"title": title, "path": str(fname), "source": "svitok"}
        try:
            maintainer = MemoryMaintainer()
            maintainer.add_entry(role="svitok", text=body, meta=metadata)
        except Exception:
            pass
    return str(fname)


def load_short_term():
    ensure_memory_files()
    try:
        with open(SHORT_TERM_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def save_short_term(buf):
    ensure_memory_files()
    with open(SHORT_TERM_FILE, "w", encoding="utf-8") as f:
        json.dump(buf[:SHORT_TERM_LIMIT], f, ensure_ascii=False, indent=2)


def append_short_term(user_msg, reply):
    buf = load_short_term()
    entry = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "user": user_msg,
        "reply": reply,
    }
    buf.insert(0, entry)
    save_short_term(buf)
    if len(buf) > SHORT_TERM_LIMIT:
        compress_short_term(buf)


def compress_short_term(buf=None):
    ensure_memory_files()
    if buf is None:
        buf = load_short_term()
    texts = [
        (e.get("user", "") + " " + e.get("reply", "")).strip()
        for e in buf
        if (e.get("user") or e.get("reply"))
    ]
    if not texts:
        return None
    try:
        if HAS_EMBED and SentenceTransformer is not None:
            model = SentenceTransformer(EMBED_MODEL)
            emb = model.encode(texts, convert_to_numpy=True)
            emb = emb / (np.linalg.norm(emb, axis=1, keepdims=True) + 1e-9)
            k = min(3, len(texts))
            mean = emb.mean(axis=0, keepdims=True)
            sims = emb.dot(mean.T).squeeze()
            idx = sims.argsort()[::-1][:k]
            reps = [texts[i] for i in idx]
            summary = " || ".join([r[:300].replace("\n", " ") for r in reps])
        else:
            reps = texts[:3]
            summary = " || ".join([r[:300].replace("\n", " ") for r in reps])
    except Exception:
        reps = texts[:3]
        summary = " || ".join([r[:300].replace("\n", " ") for r in reps])
    try:
        macros = []
        if MACRO_FILE.exists():
            macros = json.loads(MACRO_FILE.read_text(encoding="utf-8") or "[]")
        ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        macros.insert(0, {"ts": ts, "summary": summary})
        MACRO_FILE.write_text(json.dumps(
            macros, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    return summary


def build_faiss_index(embedding_model_name=EMBED_MODEL, force_rebuild=False):
    ensure_memory_files()
    try:
        if not HAS_EMBED:
            return {"status": "no_embeddings"}
        maintainer = MemoryMaintainer()
        records = maintainer.all_entries()
        texts: list[str] = []
        meta_rows: list[dict[str, Any]] = []
        for rec in records:
            text = (rec.get("text") or "").strip()
            if not text:
                continue
            index_id = len(texts)
            texts.append(text)
            meta_dict = rec.get("metadata") or rec.get("meta") or {}
            path_hint = meta_dict.get("path") or meta_dict.get("source")
            title = (meta_dict or {}).get("title")
            snippet_seed = f"{title or ''} {text}".strip()
            snippet = (
                snippet_seed[:400].replace("\n", " ")
                if snippet_seed
                else text[:400].replace("\n", " ")
            )
            meta_rows.append(
                {
                    "id": index_id,
                    "snippet": snippet,
                    "metadata": meta_dict,
                    "path": path_hint,
                    "created_at": rec.get("created_at"),
                    "origin": rec.get("origin"),
                    "sqlite_id": rec.get("sqlite_id"),
                }
            )

        if not texts:
            return {"status": "no_items"}

        embs = maintainer._embed(texts)
        embs = embs.astype("float32")
        norms = np.linalg.norm(embs, axis=1, keepdims=True)
        embs = embs / np.clip(norms, 1e-9, None)
        dim = embs.shape[1]
        import faiss

        index = faiss.IndexFlatIP(dim)
        index.add(embs)
        faiss.write_index(index, str(RETRIEVAL_INDEX))

        meta_payload = {
            "dim": dim,
            "count": len(texts),
            "items": meta_rows,
        }
        RETRIEVAL_META.write_text(
            json.dumps(meta_payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return {"status": "ok", "count": len(texts)}
    except Exception as e:
        traceback.print_exc()
        return {"status": "error", "error": str(e)}


def search_faiss(query, topk=3, embedding_model_name=EMBED_MODEL):
    ensure_memory_files()
    try:
        if not HAS_EMBED:
            return {"status": "no_embeddings"}
        import faiss
        import numpy as np

        if not RETRIEVAL_INDEX.exists():
            return {"status": "no_index"}
        index = faiss.read_index(str(RETRIEVAL_INDEX))
        maintainer = MemoryMaintainer()
        qv = maintainer._embed([query])
        qv = qv / (np.linalg.norm(qv, axis=1, keepdims=True) + 1e-9)
        distances, indices = index.search(qv.astype("float32"), topk)
        meta = json.loads(RETRIEVAL_META.read_text(encoding="utf-8") or "{}")
        results = []
        for score, idx in zip(distances[0], indices[0]):
            if idx < 0:
                continue
            item = meta.get("items", [])[int(idx)] if meta else None
            if not item:
                continue
            results.append(
                {
                    "score": float(score),
                    "path": item.get("path"),
                    "snippet": item.get("snippet"),
                    "metadata": item.get("metadata") or {},
                }
            )
        if meta:
            query_norm = (query or "").strip().lower()
            if query_norm:
                for item in meta.get("items", []):
                    snippet = (item.get("snippet") or "").lower()
                    if query_norm in snippet:
                        already = any(
                            (entry.get("snippet") or "").lower() == snippet for entry in results
                        )
                        if not already:
                            results.insert(
                                0,
                                {
                                    "score": 1.0,
                                    "path": item.get("path"),
                                    "snippet": item.get("snippet"),
                                    "metadata": item.get("metadata") or {},
                                },
                            )
                        break
        return {"status": "ok", "results": results}
    except Exception as e:
        traceback.print_exc()
        return {"status": "error", "error": str(e)}


# -------------------------------
# Memory facade used across services/tests
# -------------------------------
class MemoryProxy:
    def __init__(self) -> None:
        ensure_memory_files()
        self.short_term_path = SHORT_TERM_FILE
        self.macro_path = MACRO_FILE
        self.retrieval_index_path = RETRIEVAL_INDEX
        self.retrieval_meta_path = RETRIEVAL_META
        self._memory = MemoryMaintainer()

    # ---- compatibility statics -----------------------------------
    @staticmethod
    def has_embeddings() -> bool:
        return HAS_EMBED

    @staticmethod
    def list_recent_svitki(limit: int = 5) -> list[dict[str, Any]]:
        return list_svitki()[-limit:]

    @staticmethod
    def add_entry_short_term(user_msg: str, reply: str) -> None:
        append_short_term(user_msg, reply)

    @staticmethod
    def build_index(force_rebuild: bool = False):
        return build_faiss_index(force_rebuild=force_rebuild)

    @staticmethod
    def search_index(query: str, topk: int = 3):
        return search_faiss(query, topk)

    # ---- JSON helpers used by auxiliary services -----------------
    def load_json(self, path: Path) -> list[dict[str, Any]]:
        try:
            text = path.read_text(encoding="utf-8")
            data = json.loads(text or "[]")
            if isinstance(data, list):
                return data
        except Exception:
            pass
        return []

    def save_json(self, path: Path, data: Any) -> None:
        try:
            path.write_text(json.dumps(
                data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    # ---- High-level operations -----------------------------------
    def add_svitok(self, title: str, body: str, *, embed: bool = True) -> str:
        path = add_svitok(title, body, register=False)
        metadata = {"title": title, "path": path, "source": "svitok"}
        self._memory.add_entry(role="svitok", text=body, meta=metadata)
        if embed and HAS_EMBED:
            build_faiss_index()
        return path

    def simple_retrieval(self, query: str, topk: int = 5) -> list[dict[str, Any]]:
        raw = self._memory.search(query, top_k=max(1, topk))
        if isinstance(raw, dict):
            hits = raw.get("hits")
        else:
            hits = raw

        if hits is None:
            return []

        if isinstance(hits, dict):
            hits = hits.get("hits")

        if not isinstance(hits, list):
            hits = [hits]

        results: list[dict[str, Any]] = []
        for hit in hits:
            if isinstance(hit, dict):
                snippet = (hit.get("text") or hit.get("snippet") or "").strip()
                metadata = hit.get("meta") or hit.get("metadata") or {}
            else:
                snippet = str(hit).strip()
                metadata = {}
            if not snippet:
                continue
            results.append({"snippet": snippet, "metadata": metadata})
            if len(results) >= topk:
                break
        return results

    def retrieval_by_vector(self, query: str, topk: int = 3) -> list[dict[str, Any]]:
        res = search_faiss(query, topk)
        if isinstance(res, dict) and res.get("status") == "ok":
            return res.get("results", [])
        return []

    def get_short_context(self, limit: int = SHORT_TERM_LIMIT) -> list[str]:
        entries = self.load_json(self.short_term_path)[: max(0, limit)]
        context: list[str] = []
        for item in entries:
            parts = []
            if item.get("user"):
                parts.append(str(item["user"]))
            reply = item.get("reply") or item.get("text")
            if reply:
                parts.append(str(reply))
            text = " → ".join(p.strip() for p in parts if p)
            if text:
                context.append(text[:400])
        return context

    def try_direct_answer(self, query: str) -> str | None:
        needle = (query or "").strip().lower()
        if not needle:
            return None
        for entry in self.load_json(self.short_term_path):
            candidate = str(entry.get("reply")
                            or entry.get("text") or "").strip()
            if candidate and needle in candidate.lower():
                return candidate
        for entry in self.load_json(self.macro_path):
            candidate = str(entry.get("summary") or "").strip()
            if candidate and needle in candidate.lower():
                return candidate
        return None

    def retrieve_topk(self, query: str, k: int = 3) -> list[str]:
        vector_hits = self.retrieval_by_vector(query, topk=k)
        snippets = [h.get("snippet", "")
                          for h in vector_hits if h.get("snippet")]
        if len(snippets) >= k:
            return snippets[:k]
        text_hits = self.simple_retrieval(query, topk=k)
        for hit in text_hits:
            snippet = hit.get("snippet") or ""
            if snippet and snippet not in snippets:
                snippets.append(snippet)
            if len(snippets) >= k:
                break
        return snippets[:k]

    def assemble_prompt(self, user_text: str, extra_context: list[str] | None = None) -> str:
        try:
            from core.config import load_persona

            persona = load_persona()
        except Exception:
            persona = {}
        persona_name = persona.get("name") or persona.get("title") or "Nomis"
        persona_rules = (
            persona.get("style", {}).get("guardrails")
            or "Работай аккуратно и уточняй детали при необходимости."
        )

        short = self.load_json(self.short_term_path)[-SHORT_TERM_LIMIT:]
        short_lines = []
        for item in short:
            user = (item.get("user") or "").strip()
            reply = (item.get("reply") or item.get("text") or "").strip()
            if user or reply:
                short_lines.append(f"{user or 'user'} → {reply}".strip())

        macro = self.load_json(self.macro_path)
        macro_lines = [str(it.get("summary", "")).strip()
                           for it in macro[:5] if it.get("summary")]

        retrieval_lines = self.retrieve_topk(user_text, k=3)
        extra_lines = [ctx.strip() for ctx in extra_context or [] if ctx]

        sections: list[str] = []
        sections.append(f"Ты — {persona_name}. {persona_rules}")
        if macro_lines:
            sections.append("[MACRO]" + "\n" + "\n".join(macro_lines))
        if short_lines:
            sections.append("[SHORT_TERM]" + "\n" + "\n".join(short_lines))
        if retrieval_lines:
            sections.append("[RETRIEVAL]" + "\n" + "\n".join(retrieval_lines))
        if extra_lines:
            sections.append("[EXTRA]" + "\n" + "\n".join(extra_lines))

        sections.append(f"[USER]\n{user_text.strip()}")
        sections.append("Nomis:")
        return "\n\n".join(section for section in sections if section.strip())

    # Legacy helper used in older flows
    def add_short(self, role: str, text: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        if role == "user":
            append_short_term(text, "")
        else:
            append_short_term("", text)

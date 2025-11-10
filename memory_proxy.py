# core/memory_proxy.py
import json
from pathlib import Path
from typing import List, Optional
import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parents[1]
SHORT_TERM_PATH = ROOT / "memory" / "short_term.json"
MACRO_PATH = ROOT / "memory" / "macro_summaries.json"
RETRIEVAL_INDEX_PATH = ROOT / "memory" / "retrieval_index.faiss"
RETRIEVAL_DATA_PATH = ROOT / "memory" / "continuum.json"


class MemoryProxy:
    def __init__(self):
        self.short_term_path = SHORT_TERM_PATH
        self.macro_path = MACRO_PATH
        self.retrieval_index_path = RETRIEVAL_INDEX_PATH
        self.retrieval_data_path = RETRIEVAL_DATA_PATH
        self.encoder = SentenceTransformer("all-MiniLM-L6-v2")
        self.retrieval_index = None
        self.retrieval_texts = []
        self.load_index()

    def load_json(self, path: Path):
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        return []

    def save_json(self, path: Path, data):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def try_direct_answer(self, query: str) -> Optional[str]:
        """
        Если в short-term или macro есть прямой ответ, возвращаем его.
        """
        short = self.load_json(self.short_term_path)
        for entry in reversed(short):
            if query.lower() in entry.get("text", "").lower():
                return entry["text"]
        return None

    def assemble_prompt(self, user_text: str, extra_context: Optional[List[str]] = None) -> str:
        # Short-term
        short = self.load_json(self.short_term_path)[-12:]
        short_text = "\n".join(
            [f"{e['user']}: {e['text']}" for e in short if "text" in e])

        # Macro
        macro = self.load_json(self.macro_path)
        macro_text = "\n".join([m["summary"]
                               for m in macro[-5:]])  # последние 5 свитков

        # Retrieval top-3
        retrieval_text = "\n".join(self.retrieve_topk(user_text, k=3))

        # Extra context
        extra_text = "\n".join(extra_context) if extra_context else ""

        # Persona
        persona_path = ROOT / "core" / "persona.txt"
        persona_text = persona_path.read_text(
            encoding="utf-8") if persona_path.exists() else ""

        prompt = (
            f"{persona_text}\n"
            f"Context (Macro):\n{macro_text}\n"
            f"Context (Short-term):\n{short_text}\n"
            f"Context (Retrieval):\n{retrieval_text}\n"
            f"Extra Context:\n{extra_text}\n"
            f"User: {user_text}\nNomis:"
        )
        return prompt

    def build_index(self):
        """Создаём FAISS индекс из continuum.json"""
        data = self.load_json(self.retrieval_data_path)
        texts = [d.get("text", "") for d in data]
        embeddings = self.encoder.encode(texts, convert_to_numpy=True)
        dim = embeddings.shape[1]
        index = faiss.IndexFlatL2(dim)
        index.add(embeddings)
        self.retrieval_index = index
        self.retrieval_texts = texts
        # Сохраняем индекс
        faiss.write_index(index, str(self.retrieval_index_path))

    def load_index(self):
        """Загружаем FAISS индекс, если есть"""
        if self.retrieval_index_path.exists():
            self.retrieval_index = faiss.read_index(
                str(self.retrieval_index_path))
            data = self.load_json(self.retrieval_data_path)
            self.retrieval_texts = [d.get("text", "") for d in data]
        else:
            self.retrieval_index = None
            self.retrieval_texts = []

    def retrieve_topk(self, query: str, k: int = 3) -> List[str]:
        if not self.retrieval_index:
            return []
        q_vec = self.encoder.encode([query], convert_to_numpy=True)
        distances, idxs = self.retrieval_index.search(q_vec, k)
        return [self.retrieval_texts[i] for i in idxs[0] if i < len(self.retrieval_texts)]

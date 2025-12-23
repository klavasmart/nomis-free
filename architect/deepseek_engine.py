import json
import sqlite3
import time
from pathlib import Path

import requests


class DeepseekEngine:
    def __init__(
        self,
        memory_path: str | Path | None = None,
        memory_dir: str | None = None,
        model_name: str = "deepseek-coder:1.3b-instruct-q4_K_M",
        model_path: str | Path | None = None,
    ):
        base_path = memory_path or memory_dir or Path("memory/architect/")
        self.memory_dir = Path(base_path)
        self.history_file = self.memory_dir / "history.jsonl"
        self.db_file = self.memory_dir / "history.db"
        self.model_name = model_name
        self.model_path = Path(model_path) if model_path else None
        self.architect_log = self.memory_dir / "architect_entries.jsonl"
        self.ollama_url = "http://localhost:11434/api/generate"

        self.memory_dir.mkdir(parents=True, exist_ok=True)

        # инициализация SQLite
        self.conn = sqlite3.connect(self.db_file)
        self._init_db()

    def _init_db(self):
        cur = self.conn.cursor()
        cur.execute("""
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            prompt TEXT,
            response TEXT
        )
        """)
        self.conn.commit()

    def _save_to_jsonl(self, prompt: str, response: str):
        entry = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "prompt": prompt,
            "response": response,
        }
        with open(self.history_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def _save_to_sqlite(self, prompt: str, response: str):
        cur = self.conn.cursor()
        cur.execute(
            "INSERT INTO history (timestamp, prompt, response) VALUES (?, ?, ?)",
            (time.strftime("%Y-%m-%dT%H:%M:%S"), prompt, response),
        )
        self.conn.commit()

    def ask(self, prompt: str) -> str:
        response_text = "[Error] No response"
        try:
            response = requests.post(
                self.ollama_url,
                json={"model": self.model_name,
                    "prompt": prompt, "stream": False},
                timeout=60,
            )
            response.raise_for_status()
            response_text = response.json().get(
                "response", "[No response from model]")
        except Exception as e:
            response_text = f"[Ark] Ошибка при запросе к Ollama: {e}"

        self._save_to_jsonl(prompt, response_text)
        self._save_to_sqlite(prompt, response_text)

        return response_text

    def search_history(self, query: str, limit: int = 5):
        cur = self.conn.cursor()
        cur.execute(
            "SELECT timestamp, prompt, response FROM history "
            "WHERE prompt LIKE ? OR response LIKE ? "
            "ORDER BY id DESC LIMIT ?",
            (f"%{query}%", f"%{query}%", limit),
        )
        return cur.fetchall()

    def architect_ask(self, prompt: str) -> str:
        response = self.ask(prompt)
        entry = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "prompt": prompt,
            "response": response,
            "model": self.model_name,
        }
        self.architect_log.parent.mkdir(parents=True, exist_ok=True)
        with self.architect_log.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return response

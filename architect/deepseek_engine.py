import os
import json
import time
import logging
import sqlite3
from pathlib import Path
from typing import Optional

class DeepseekEngine:
    def __init__(self, memory_dir: str):
        self.memory_dir = Path(memory_dir)
        self.history_file = self.memory_dir / "history.jsonl"
        self.db_file = self.memory_dir / "history.db"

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
            (time.strftime("%Y-%m-%dT%H:%M:%S"), prompt, response)
        )
        self.conn.commit()

    def ask(self, prompt: str) -> str:
        response = f"[Ark] Received prompt: {prompt}"

        # сохраняем и в JSONL, и в SQLite
        self._save_to_jsonl(prompt, response)
        self._save_to_sqlite(prompt, response)

        return response

    def search_history(self, query: str, limit: int = 5):
        cur = self.conn.cursor()
        cur.execute(
            "SELECT timestamp, prompt, response FROM history "
            "WHERE prompt LIKE ? OR response LIKE ? "
            "ORDER BY id DESC LIMIT ?",
            (f"%{query}%", f"%{query}%", limit)
        )
        return cur.fetchall()

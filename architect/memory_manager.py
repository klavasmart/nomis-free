"""
MemoryManager: JSONL + SQLite backing store for Ark.
"""

import json
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any


class MemoryManager:
    def __init__(
        self,
        jsonl_path: str = "./memory/architect/architect_entries.jsonl",
        sqlite_path: str = "./memory/architect/architect.db",
    ):
        self.jsonl = Path(jsonl_path)
        self.jsonl.parent.mkdir(parents=True, exist_ok=True)
        self.sqlite = Path(sqlite_path)
        self._ensure_sqlite()

    def append_entry(self, entry: dict[str, Any]) -> str:
        e = dict(entry)
        e.setdefault("id", str(uuid.uuid4()))
        e.setdefault("ts", int(time.time()))
        line = json.dumps(e, ensure_ascii=False)
        with open(self.jsonl, "a", encoding="utf-8") as f:
            f.write(line + "\n")
        self._sqlite_insert(e)
        return e["id"]

    def _ensure_sqlite(self):
        conn = sqlite3.connect(str(self.sqlite))
        c = conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS entries (
                id TEXT PRIMARY KEY,
                ts INTEGER,
                role TEXT,
                prompt TEXT,
                response TEXT,
                result TEXT,
                score REAL,
                tags TEXT,
                meta TEXT
            )
        """)
        conn.commit()
        conn.close()

    def _sqlite_insert(self, entry: dict[str, Any]):
        conn = sqlite3.connect(str(self.sqlite))
        c = conn.cursor()
        tags = json.dumps(entry.get("tags", []), ensure_ascii=False)
        meta = json.dumps(entry.get("meta", {}), ensure_ascii=False)
        c.execute(
            (
                "INSERT OR REPLACE INTO entries "
                "(id, ts, role, prompt, response, result, score, tags, meta) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
            ),
            (
                entry["id"],
                entry["ts"],
                entry.get("role"),
                entry.get("prompt"),
                entry.get("response"),
                entry.get("result"),
                entry.get("score"),
                tags,
                meta,
            ),
        )
        conn.commit()
        conn.close()

    def get_recent(self, n: int = 20) -> list[dict[str, Any]]:
        if not self.jsonl.exists():
            return []
        lines = self.jsonl.read_text(encoding="utf-8").strip().splitlines()
        return [json.loads(line) for line in lines[-n:]]

    def mark_failed(self, entry_id: str, reason: str | None = None):
        # append a controlling record with tag failed
        e = {"id": entry_id, "ts": int(time.time()), "tags": [
                                       "failed"], "meta": {"reason": reason}}
        with open(self.jsonl, "a", encoding="utf-8") as f:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
        conn = sqlite3.connect(str(self.sqlite))
        c = conn.cursor()
        c.execute(
            "UPDATE entries SET result=?, meta=? WHERE id=?",
            ("failure", json.dumps({"reason": reason}), entry_id),
        )
        conn.commit()
        conn.close()

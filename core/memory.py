"""Lightweight cognitive memory storage for the autonomous Nomis stack."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import threading
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

try:  # Best-effort reuse of shared memory root
    from memory import store as memory_store
except Exception:  # pragma: no cover - allow running without store module
    memory_store = None  # type: ignore


def _default_memory_root() -> Path:
    env_dir = os.getenv("NOMIC_MEMORY_DIR")
    if env_dir:
        root = Path(env_dir).expanduser().resolve()
        return root if root.name == "memory" else root / "memory"
    if memory_store is not None:
        try:
            return Path(memory_store.MEMORY_ROOT)
        except Exception:
            pass
    return Path("memory")


def _default_storage_root(mem_root: Path) -> Path:
    parent = mem_root.parent if mem_root.name == "memory" else mem_root
    return parent / "storage"


_MEMORY_ROOT = _default_memory_root()
_STORAGE_ROOT = _default_storage_root(_MEMORY_ROOT)
_DEFAULT_DB = _MEMORY_ROOT / "retrieval.sqlite"
_DEFAULT_JSONL = _STORAGE_ROOT / "entries.jsonl"


def _utc_iso() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


@dataclass
class MemoryItem:
    id: int
    role: str
    text: str
    created_at: str
    meta: dict[str, Any]


class Memory:
    """Persistent conversation and knowledge log backed by SQLite."""

    def __init__(
        self,
        db_path: str | Path = _DEFAULT_DB,
        *,
        jsonl_path: str | Path | None = _DEFAULT_JSONL,
        ensure_schema: bool = True,
    ) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self.jsonl_path = Path(jsonl_path) if jsonl_path else None
        if self.jsonl_path is not None:
            self.jsonl_path.parent.mkdir(parents=True, exist_ok=True)
            if not self.jsonl_path.exists():
                self.jsonl_path.write_text("", encoding="utf-8")

        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None
        self._fts_enabled = False
        self._read_only = False
        self._columns: set[str] = set()
        self._created_column: str | None = None
        self._ts_column: str | None = None
        self._id_requires_value = False

        self._open_connection(read_only=False)

        if ensure_schema:
            try:
                self._ensure_schema()
            except sqlite3.OperationalError as exc:
                if "readonly" in str(exc).lower():
                    self._open_connection(read_only=True)
                else:
                    raise

        self._introspect_schema()
        if self._read_only:
            self._fts_enabled = self._detect_fts()

    # ------------------------------------------------------------------
    def _open_connection(self, read_only: bool) -> None:
        if getattr(self, "_conn", None) is not None:
            try:
                self._conn.close()  # type: ignore[union-attr]
            except Exception:
                pass

        if read_only:
            abs_path = self.db_path.resolve()
            uri = f"file:{abs_path}?mode=ro&immutable=1"
            self._conn = sqlite3.connect(
                uri, uri=True, check_same_thread=False)
            self._read_only = True
        else:
            self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self._read_only = False

        self._conn.row_factory = sqlite3.Row  # type: ignore[union-attr]

    def _detect_fts(self) -> bool:
        with self._lock, self._conn:  # type: ignore[arg-type]
            row = self._conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='entries_fts'"
            ).fetchone()
        return row is not None

    def _introspect_schema(self) -> None:
        with self._lock, self._conn:  # type: ignore[arg-type]
            rows = self._conn.execute("PRAGMA table_info(entries)").fetchall()
        columns = {str(row[1]) for row in rows}
        self._created_column = "created_at" if "created_at" in columns else None
        self._ts_column = "ts" if "ts" in columns else None
        self._columns = set(columns)
        self._id_requires_value = False
        for row in rows:
            name = str(row[1])
            if name == "id":
                col_type = (row[2] or "").upper()
                pk = int(row[5] or 0)
                if pk == 1 and col_type != "INTEGER":
                    self._id_requires_value = True

        if self._created_column is None and not self._read_only and self._conn is not None:
            try:
                with self._lock, self._conn:  # type: ignore[arg-type]
                    self._conn.execute(
                        "ALTER TABLE entries ADD COLUMN created_at TEXT")
            except sqlite3.OperationalError as exc:
                if "readonly" in str(exc).lower():
                    self._open_connection(read_only=True)
                    return self._introspect_schema()
                raise

            columns.add("created_at")
            self._created_column = "created_at"
            self._columns = set(columns)

            fallback_expr = "datetime('now')"
            if self._ts_column:
                fallback_expr = f"COALESCE({self._ts_column}, {fallback_expr})"
            with self._lock, self._conn:  # type: ignore[arg-type]
                self._conn.execute(
                    f"UPDATE entries SET created_at = {fallback_expr} WHERE created_at IS NULL"
                )

        if self._id_requires_value:
            if not self._read_only:
                self._migrate_legacy_id_schema()
                # Re-run introspection on the fresh schema
                self._introspect_schema()
                return
            self._fts_enabled = False
        elif self._read_only:
            self._fts_enabled = self._detect_fts()

    def _migrate_legacy_id_schema(self) -> None:
        assert not self._read_only, "Cannot migrate legacy schema in read-only mode"

        with self._lock, self._conn:  # type: ignore[arg-type]
            query = (
                "SELECT id, ts, role, text, meta, session_id, created_at "
                "FROM entries ORDER BY rowid"
            )
            rows = self._conn.execute(query).fetchall()

            for trigger in ("entries_ai", "entries_ad", "entries_au"):
                self._conn.execute(f"DROP TRIGGER IF EXISTS {trigger}")
            self._conn.execute("DROP TABLE IF EXISTS entries_fts")
            self._conn.execute("ALTER TABLE entries RENAME TO entries_legacy")
            self._conn.execute(
                """
                CREATE TABLE entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    role TEXT NOT NULL,
                    text TEXT NOT NULL,
                    meta TEXT,
                    created_at TEXT NOT NULL,
                    ts TEXT,
                    session_id TEXT
                )
                """
            )

            for row in rows:
                legacy_id, ts_val, role, text_value, meta_value, session_id, created = row
                created_at = created or ts_val or _utc_iso()

                if meta_value is None or meta_value == "":
                    meta_obj: dict[str, Any] = {"legacy_id": legacy_id}
                else:
                    try:
                        parsed = json.loads(meta_value)
                        if isinstance(parsed, dict):
                            meta_obj = parsed
                        else:
                            meta_obj = {"legacy_payload": parsed}
                    except Exception:
                        meta_obj = {"legacy_meta": meta_value}
                    meta_obj.setdefault("legacy_id", legacy_id)

                meta_str = json.dumps(meta_obj, ensure_ascii=False)

                insert_sql = (
                    "INSERT INTO entries(role, text, meta, created_at, ts, session_id) "
                    "VALUES (?, ?, ?, ?, ?, ?)"
                )
                self._conn.execute(
                    insert_sql,
                    (role, text_value, meta_str, created_at, ts_val, session_id),
                )

            self._conn.execute("DROP TABLE entries_legacy")

        self._fts_enabled = False
        self._ensure_schema()

    def _timestamp_expr(self, prefix: str = "") -> str:
        def qualified(column: str | None) -> str | None:
            if column is None:
                return None
            return f"{prefix}.{column}" if prefix else column

        created = qualified(self._created_column)
        ts = qualified(self._ts_column)

        if created and ts:
            return f"COALESCE({created}, {ts})"
        if created:
            return created
        if ts:
            return ts
        return "datetime('now')"

    def _ensure_schema(self) -> None:
        with self._lock, self._conn:  # type: ignore[arg-type]
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    role TEXT NOT NULL,
                    text TEXT NOT NULL,
                    meta TEXT,
                    created_at TEXT NOT NULL,
                    ts TEXT,
                    session_id TEXT
                )
                """
            )

            try:
                self._conn.execute(
                    """
                    CREATE VIRTUAL TABLE IF NOT EXISTS entries_fts
                    USING fts5(text, content='entries', content_rowid='id')
                    """
                )
                self._conn.execute(
                    """
                    CREATE TRIGGER IF NOT EXISTS entries_ai AFTER INSERT ON entries
                    BEGIN
                        INSERT INTO entries_fts(rowid, text) VALUES (new.id, new.text);
                    END;
                    """
                )
                self._conn.execute(
                    """
                    CREATE TRIGGER IF NOT EXISTS entries_ad AFTER DELETE ON entries
                    BEGIN
                        INSERT INTO entries_fts(entries_fts, rowid, text)
                        VALUES('delete', old.id, old.text);
                    END;
                    """
                )
                self._conn.execute(
                    """
                    CREATE TRIGGER IF NOT EXISTS entries_au AFTER UPDATE ON entries
                    BEGIN
                        INSERT INTO entries_fts(entries_fts, rowid, text)
                        VALUES('delete', old.id, old.text);
                        INSERT INTO entries_fts(rowid, text) VALUES (new.id, new.text);
                    END;
                    """
                )
                self._fts_enabled = True
            except sqlite3.OperationalError:
                self._fts_enabled = False

    # ------------------------------------------------------------------
    def add(self, role: str, text: str, meta: dict[str, Any] | None = None) -> int:
        if self._read_only:
            raise RuntimeError(
                "Memory database is read-only; cannot append entries")

        payload = json.dumps(
            meta, ensure_ascii=False) if meta is not None else None
        created_at = _utc_iso()

        if payload is None and "meta" in self._columns:
            payload = "{}"

        columns = []
        placeholders = []
        values = []

        def add_column(name: str, value) -> None:
            columns.append(name)
            placeholders.append("?")
            values.append(value)

        if self._id_requires_value:
            add_column("id", uuid4().hex)

        add_column("role", role)
        add_column("text", text)

        if "meta" in self._columns:
            add_column("meta", payload)

        timestamp_column = self._created_column or self._ts_column
        if timestamp_column:
            add_column(timestamp_column, created_at)

        sql = f"INSERT INTO entries({', '.join(columns)}) VALUES ({', '.join(placeholders)})"

        with self._lock, self._conn:  # type: ignore[arg-type]
            cur = self._conn.execute(sql, tuple(values))
            row_id = int(cur.lastrowid)

        if self.jsonl_path is not None:
            event = {
                "id": row_id,
                "role": role,
                "text": text,
                "meta": meta or {},
                "created_at": created_at,
            }
            with self._lock:
                with self.jsonl_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(event, ensure_ascii=False) + "\n")

        return row_id

    def recent(self, limit: int = 10) -> list[MemoryItem]:
        ts_expr = self._timestamp_expr()
        with self._lock, self._conn:  # type: ignore[arg-type]
            query = (
                f"SELECT rowid AS rid, role, text, meta, {ts_expr} AS ts_value "
                "FROM entries ORDER BY rowid DESC LIMIT ?"
            )
            rows = self._conn.execute(query, (limit,)).fetchall()
        return [self._row_to_item(row) for row in rows]

    def search(self, query: str, top_k: int = 5) -> list[MemoryItem]:
        if not query:
            return self.recent(top_k)

        with self._lock, self._conn:  # type: ignore[arg-type]
            if self._fts_enabled:
                try:
                    ts_expr = self._timestamp_expr(prefix="e")
                    rows = self._conn.execute(
                        f"""
                        SELECT e.rowid AS rid, e.role, e.text, e.meta, {ts_expr} AS ts_value,
                               bm25(entries_fts) as score
                        FROM entries_fts
                        JOIN entries e ON e.rowid = entries_fts.rowid
                        WHERE entries_fts MATCH ?
                        ORDER BY score
                        LIMIT ?
                        """,
                        (query, top_k),
                    ).fetchall()
                except sqlite3.OperationalError:
                    rows = self._fallback_like(query, top_k)
            else:
                rows = self._fallback_like(query, top_k)

        return [self._row_to_item(row) for row in rows]

    def count(self) -> int:
        with self._lock, self._conn:  # type: ignore[arg-type]
            (total,) = self._conn.execute(
                "SELECT COUNT(1) FROM entries").fetchone()
        return int(total)

    def reindex(self) -> int:
        if self._read_only or not self._fts_enabled:
            return self.count()

        with self._lock, self._conn:  # type: ignore[arg-type]
            self._conn.execute(
                "INSERT INTO entries_fts(entries_fts) VALUES('rebuild')")
        return self.count()

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()

    # ------------------------------------------------------------------
    def _fallback_like(self, query: str, limit: int) -> Iterable[sqlite3.Row]:
        pattern = f"%{query}%"
        ts_expr = self._timestamp_expr()
        query = (
            f"SELECT rowid AS rid, role, text, meta, {ts_expr} AS ts_value "
            "FROM entries WHERE text LIKE ? ORDER BY rowid DESC LIMIT ?"
        )
        return self._conn.execute(  # type: ignore[union-attr]
            query,
            (pattern, limit),
        ).fetchall()

    def _row_to_item(self, row: sqlite3.Row) -> MemoryItem:
        meta = row["meta"]
        if isinstance(meta, str) and meta:
            try:
                meta_obj = json.loads(meta)
            except json.JSONDecodeError:
                meta_obj = {"raw": meta}
        else:
            meta_obj = {}
        keys = row.keys()
        if "rid" in keys:
            row_id = int(row["rid"])
        elif "id" in keys:
            try:
                row_id = int(row["id"])
            except (TypeError, ValueError):
                row_id = 0
        else:
            row_id = 0

        ts_value = None
        for candidate in ("ts_value", "created_at", "ts"):
            if candidate in keys:
                ts_value = row[candidate]
                break
        created = str(ts_value) if ts_value else _utc_iso()

        return MemoryItem(
            id=row_id,
            role=str(row["role"]),
            text=str(row["text"]),
            created_at=created,
            meta=meta_obj,
        )

    def __enter__(self) -> Memory:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def __del__(self) -> None:  # pragma: no cover
        try:
            self.close()
        except Exception:
            pass


def _cli() -> None:
    parser = argparse.ArgumentParser(
        description="Nomis memory maintenance helper")
    parser.add_argument("--db", default=str(_DEFAULT_DB),
                        help="Path to retrieval SQLite file")
    parser.add_argument("--jsonl", default=str(_DEFAULT_JSONL),
                        help="Path to JSONL log (optional)")
    parser.add_argument("--reindex", action="store_true",
                        help="Rebuild the FTS index")
    parser.add_argument("--stats", action="store_true",
                        help="Print basic statistics")
    parser.add_argument("--search", metavar="QUERY",
                        help="Preview hits for a query")
    parser.add_argument("--limit", type=int, default=5,
                        help="Limit for search/preview output")
    args = parser.parse_args()

    jsonl_path = args.jsonl if args.jsonl.lower() != "none" else None

    try:
        memory = Memory(args.db, jsonl_path=jsonl_path)
    except sqlite3.OperationalError as exc:
        raise SystemExit(f"failed to open memory database: {exc}")

    with memory:
        if args.reindex:
            try:
                total = memory.reindex()
                print(f"Rebuilt FTS index for {total} entries")
            except RuntimeError as exc:
                print(f"Reindex skipped: {exc}")

        if args.stats:
            print(f"Total entries: {memory.count()}")
            for item in memory.recent(min(args.limit, 10)):
                print(f"[{item.created_at}] {item.role}: {item.text[:80]}")

        if args.search:
            hits = memory.search(args.search, top_k=args.limit)
            if not hits:
                print("No hits")
            for item in hits:
                print(f"#{item.id} {item.role}: {item.text[:120]}")


if __name__ == "__main__":  # pragma: no cover
    _cli()


__all__ = ["Memory", "MemoryItem"]

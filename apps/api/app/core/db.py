"""Lightweight SQLite helpers (no external ORM dependency)."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .config import settings

_DB_PATH = settings.database_url.replace("sqlite:///", "")
_DB_FILE = Path(_DB_PATH)
_DB_FILE.parent.mkdir(parents=True, exist_ok=True)
_SQLITE_TIMEOUT = float(os.getenv("SQLITE_TIMEOUT", "2.0"))


def _open_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(
        _DB_FILE,
        timeout=_SQLITE_TIMEOUT,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn


def init_db() -> None:
    with _open_connection() as conn:
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS chats (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                archived INTEGER NOT NULL DEFAULT 0,
                meta TEXT,
                system_prompt TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
                parent_id TEXT,
                role TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'ok',
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                attachments TEXT,
                tool_calls TEXT,
                token_usage TEXT,
                metadata TEXT,
                supersedes_id TEXT,
                superseded_by_id TEXT,
                request_id TEXT,
                params TEXT
            );
            CREATE TABLE IF NOT EXISTS files (
                id TEXT PRIMARY KEY,
                chat_id TEXT REFERENCES chats(id) ON DELETE SET NULL,
                filename TEXT NOT NULL,
                mimetype TEXT NOT NULL,
                size INTEGER NOT NULL,
                sha256 TEXT NOT NULL,
                path TEXT NOT NULL,
                created_at TEXT NOT NULL,
                meta TEXT
            );
            CREATE UNIQUE INDEX IF NOT EXISTS idx_files_sha ON files(sha256);
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT,
                updated_at TEXT NOT NULL
            );
            CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
                chat_id UNINDEXED,
                message_id UNINDEXED,
                content,
                tokenize = 'unicode61 remove_diacritics 2'
            );
            CREATE TRIGGER IF NOT EXISTS trg_messages_ai_fts AFTER INSERT ON messages BEGIN
                INSERT INTO messages_fts (chat_id, message_id, content)
                SELECT NEW.chat_id, NEW.id, NEW.content
                WHERE NEW.role IN ('user','assistant') AND COALESCE(NEW.content,'') <> '';
            END;
            CREATE TRIGGER IF NOT EXISTS trg_messages_au_fts AFTER UPDATE ON messages BEGIN
                DELETE FROM messages_fts WHERE message_id = OLD.id;
                INSERT INTO messages_fts (chat_id, message_id, content)
                SELECT NEW.chat_id, NEW.id, NEW.content
                WHERE NEW.role IN ('user','assistant') AND COALESCE(NEW.content,'') <> '';
            END;
            CREATE TRIGGER IF NOT EXISTS trg_messages_ad_fts AFTER DELETE ON messages BEGIN
                DELETE FROM messages_fts WHERE message_id = OLD.id;
            END;
            CREATE TABLE IF NOT EXISTS file_chunks (
                id TEXT PRIMARY KEY,
                file_id TEXT NOT NULL,
                chat_id TEXT,
                start INTEGER NOT NULL,
                end INTEGER NOT NULL,
                text TEXT NOT NULL,
                created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
            );
            CREATE TABLE IF NOT EXISTS prompts (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                text TEXT NOT NULL,
                tags JSON,
                hotkey TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE VIRTUAL TABLE IF NOT EXISTS file_chunks_fts USING fts5(
                file_id UNINDEXED,
                chat_id UNINDEXED,
                chunk_id UNINDEXED,
                text,
                tokenize = 'unicode61 remove_diacritics 2'
            );
            DROP TRIGGER IF EXISTS trg_chunks_ai_fts;
            CREATE TRIGGER trg_chunks_ai_fts AFTER INSERT ON file_chunks BEGIN
              INSERT INTO file_chunks_fts (file_id, chat_id, chunk_id, text)
              VALUES (NEW.file_id, NEW.chat_id, NEW.id, NEW.text);
            END;
            DROP TRIGGER IF EXISTS trg_chunks_au_fts;
            CREATE TRIGGER trg_chunks_au_fts AFTER UPDATE ON file_chunks BEGIN
              DELETE FROM file_chunks_fts WHERE chunk_id = OLD.id;
              INSERT INTO file_chunks_fts (file_id, chat_id, chunk_id, text)
              VALUES (NEW.file_id, NEW.chat_id, NEW.id, NEW.text);
            END;
            DROP TRIGGER IF EXISTS trg_chunks_ad_fts;
            CREATE TRIGGER trg_chunks_ad_fts AFTER DELETE ON file_chunks BEGIN
              DELETE FROM file_chunks_fts WHERE chunk_id = OLD.id;
            END;
            """
        )
        _ensure_column(conn, "chats", "system_prompt", "TEXT")
        _ensure_column(conn, "messages", "parent_id", "TEXT")
        _ensure_column(conn, "messages", "status", "TEXT NOT NULL DEFAULT 'ok'")
        _ensure_column(conn, "messages", "metadata", "TEXT")
        _ensure_column(conn, "messages", "supersedes_id", "TEXT")
        _ensure_column(conn, "messages", "superseded_by_id", "TEXT")
        _ensure_column(conn, "messages", "request_id", "TEXT")
        _ensure_column(conn, "messages", "params", "TEXT")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_messages_chat_parent ON messages(chat_id, parent_id)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_messages_chat_supersedes ON messages(chat_id, supersedes_id)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS ix_prompts_title ON prompts(title)"
        )
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_messages_chat_request
            ON messages(chat_id, request_id)
            WHERE request_id IS NOT NULL
            """
        )
        conn.execute(
            """
            INSERT INTO messages_fts (chat_id, message_id, content)
            SELECT m.chat_id, m.id, m.content
            FROM messages m
            WHERE m.role IN ('user','assistant')
              AND COALESCE(m.content,'') <> ''
              AND NOT EXISTS (
                  SELECT 1 FROM messages_fts f WHERE f.message_id = m.id
              );
            """
        )


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
    columns = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
    if column not in columns:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    conn = _open_connection()
    try:
        yield conn
    finally:
        conn.close()


def get_db() -> Iterator[sqlite3.Connection]:
    with get_connection() as conn:
        yield conn

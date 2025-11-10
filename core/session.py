"""
core/session.py — полноценный менеджер сессий + CLI для Nomis

Возможности:
- Инициализация схемы: создаёт таблицу sessions и индексы; добавляет колонку
  session_id в entries при отсутствии; НЕ ломает FTS5/триггеры.
- Бэктилинг (backfill): присваивает session_id существующим записям entries
  по эвристике «разрыв по времени > GAP_MINUTES» (по умолчанию 30 минут).
  Сохраняет строки в sessions с полями id, started_at, title, meta.
- CRUD/утилиты: открыть/закрыть сессию, переименовать, показать последние
  сессии, посчитать статистику.

Схема (SQLite):
  CREATE TABLE IF NOT EXISTS sessions(
      id TEXT PRIMARY KEY,
      started_at TEXT NOT NULL,
      title TEXT,
      meta   TEXT,   -- JSON (строка), совместимо с JSON1
      closed_at TEXT
  );
  ALTER TABLE entries ADD COLUMN session_id TEXT;   -- если нет
  CREATE INDEX IF NOT EXISTS idx_entries_session_ts ON entries(session_id, ts);

Примеры:
  python3 -m core.session init
  python3 -m core.session backfill --gap 45
  python3 -m core.session recent --n 10
  python3 -m core.session set-title --id <sid> --title "Сеанс №42"
  python3 -m core.session close --id <sid>
  python3 -m core.session stats

По умолчанию БД = memory/retrieval.sqlite, entries.jsonl = storage/entries.jsonl
(не обязателен для работы backfill — он читает из SQLite).
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from core.db import open_sqlite

ISO_FMT = "%Y-%m-%dT%H:%M:%S"
DEFAULT_DB = Path("memory/retrieval.sqlite")
DEFAULT_JSONL = Path("storage/entries.jsonl")

# ------------------------------- Модель ------------------------------------ #


@dataclass
class Session:
    id: str
    started_at: str
    title: str | None = None
    meta: dict[str, Any] | None = None
    closed_at: str | None = None


# ------------------------------ Утилиты ------------------------------------ #


def _now_iso() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat()


def _parse_ts(ts: str | None) -> datetime:
    if not ts:
        return datetime.utcnow()
    # пробуем iso без/с миллисекундами
    try:
        return datetime.fromisoformat(ts.replace("Z", ""))
    except Exception:
        # запасной вариант: усечённый формат
        try:
            return datetime.strptime(ts[:19], ISO_FMT)
        except Exception:
            return datetime.utcnow()


def _table_has_column(con: sqlite3.Connection, table: str, column: str) -> bool:
    cur = con.execute(f"PRAGMA table_info({table})")
    return any(row[1] == column for row in cur.fetchall())


def _table_exists(con: sqlite3.Connection, table: str) -> bool:
    cur = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,))
    return cur.fetchone() is not None


# ------------------------------ Хранилище ---------------------------------- #


class SessionStore:
    def __init__(self, db_path: Path = DEFAULT_DB):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        con = open_sqlite(str(self.db_path))
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA journal_mode=WAL")
        return con

    # ---- схема ---- #
    def ensure_schema(self) -> None:
        with self.connect() as con:
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions(
                  id TEXT PRIMARY KEY,
                  started_at TEXT NOT NULL,
                  title TEXT,
                  meta   TEXT,
                  closed_at TEXT
                )
                """
            )
            if not _table_has_column(con, "entries", "session_id"):
                con.execute("ALTER TABLE entries ADD COLUMN session_id TEXT")
            con.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_entries_session_ts
                ON entries(session_id, ts)
                """
            )

    # ---- CRUD ---- #
    def open(
        self, title: str | None = None, meta: dict[str, Any] | None = None, sid: str | None = None
    ) -> Session:
        sid = sid or str(uuid.uuid4())
        s = Session(id=sid, started_at=_now_iso(), title=title, meta=meta)
        with self.connect() as con:
            con.execute(
                "INSERT OR IGNORE INTO sessions(id, started_at, title, meta) VALUES(?,?,?,?)",
                (s.id, s.started_at, s.title, json.dumps(
                    s.meta or {}, ensure_ascii=False)),
            )
        return s

    def close(self, sid: str) -> None:
        with self.connect() as con:
            con.execute(
                "UPDATE sessions SET closed_at=? WHERE id=? AND closed_at IS NULL",
                (_now_iso(), sid),
            )

    def set_title(self, sid: str, title: str) -> None:
        with self.connect() as con:
            con.execute("UPDATE sessions SET title=? WHERE id=?", (title, sid))

    def get(self, sid: str) -> Session | None:
        with self.connect() as con:
            cur = con.execute(
                "SELECT id, started_at, title, meta, closed_at FROM sessions WHERE id=?", (
                    sid,)
            )
            row = cur.fetchone()
            if not row:
                return None
            meta = None
            try:
                meta = json.loads(row["meta"]) if row["meta"] else None
            except Exception:
                meta = None
            return Session(
                id=row["id"],
                started_at=row["started_at"],
                title=row["title"],
                meta=meta,
                closed_at=row["closed_at"],
            )

    def recent(self, n: int = 20) -> list[Session]:
        with self.connect() as con:
            cur = con.execute(
                "SELECT id, started_at, title, meta, closed_at FROM sessions ORDER BY started_at DESC LIMIT ?",
                (n,),
            )
            out: list[Session] = []
            for row in cur.fetchall():
                try:
                    meta = json.loads(row["meta"]) if row["meta"] else None
                except Exception:
                    meta = None
                out.append(
                    Session(
                        id=row["id"],
                        started_at=row["started_at"],
                        title=row["title"],
                        meta=meta,
                        closed_at=row["closed_at"],
                    )
                )
            return out

    # ---- привязка записей ---- #
    def attach_entry(self, entry_id: int, sid: str) -> None:
        with self.connect() as con:
            con.execute(
                "UPDATE entries SET session_id=? WHERE id=?", (sid, entry_id))

    def backfill(self, gap_minutes: int = 30, dry_run: bool = False) -> tuple[int, int]:
        """Назначает session_id для entries без него.
        Стратегия: идём по entries.id ASC; новая сессия, если разрыв времени > gap.
        Возвращает (создано_сессий, обновлено_entries).
        """
        created_sessions = 0
        updated_entries = 0
        gap = timedelta(minutes=gap_minutes)
        with self.connect() as con:
            con.isolation_level = None  # ручные транзакции
            cur = con.cursor()
            cur.execute("BEGIN IMMEDIATE")
            try:
                # Выборка всех записей без session_id
                rows = list(
                    cur.execute(
                        "SELECT id, ts, role, meta, session_id FROM entries ORDER BY COALESCE(ts, '' ) ASC, rowid ASC"
                    )
                )
                current_sid: str | None = None
                last_ts: datetime | None = None
                for row in rows:
                    e_id = row["id"]  # допускаем TEXT/INTEGER id без кастов
                    session_id = row["session_id"]
                    ts = _parse_ts(
                        row["ts"]) if row["ts"] else datetime.utcnow()
                    # если уже есть session_id — обновляем контекст и идём дальше
                    if session_id:
                        current_sid = session_id
                        last_ts = ts
                        continue
                    # Решение о новой сессии
                    need_new = (current_sid is None) or (
                        last_ts is None) or (ts - last_ts > gap)
                    if need_new:
                        current_sid = str(uuid.uuid4())
                        started_at = ts.replace(microsecond=0).isoformat()
                        # можно потом переименовать
                        title = f"auto {started_at}"
                        meta = json.dumps(
                            {"source": "backfill", "gap_min": gap_minutes}, ensure_ascii=False
                        )
                        if not dry_run:
                            cur.execute(
                                "INSERT OR IGNORE INTO sessions(id, started_at, title, meta) VALUES(?,?,?,?)",
                                (current_sid, started_at, title, meta),
                            )
                        created_sessions += 1
                    # Присваиваем session_id записи без него
                    if not dry_run:
                        cur.execute(
                            "UPDATE entries SET session_id=? WHERE id=? AND session_id IS NULL",
                            (current_sid, e_id),
                        )
                    updated_entries += 1
                    last_ts = ts
                cur.execute("COMMIT")
            except Exception:
                cur.execute("ROLLBACK")
                raise
        return created_sessions, updated_entries

    # ---- выборки ---- #
    def entries_by_session(self, sid: str, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as con:
            cur = con.execute(
                "SELECT id, ts, role, text, meta FROM entries WHERE session_id=? ORDER BY id ASC LIMIT ?",
                (sid, limit),
            )
            out: list[dict[str, Any]] = []
            for r in cur.fetchall():
                m = None
                try:
                    m = json.loads(r["meta"]) if r["meta"] else None
                except Exception:
                    m = None
                out.append(
                    {"id": r["id"], "ts": r["ts"], "role": r["role"],
                        "text": r["text"], "meta": m}
                )
            return out

    # ---- статистика ---- #
    def stats(self) -> dict[str, Any]:
        with self.connect() as con:
            counts = {"sessions": 0, "entries_total": 0,
                "entries_with_session": 0}
            try:
                counts["sessions"] = con.execute(
                    "SELECT COUNT(*) FROM sessions").fetchone()[0]  # type: ignore
            except Exception:
                pass
            try:
                counts["entries_total"] = con.execute(
                    "SELECT COUNT(*) FROM entries").fetchone()[0]  # type: ignore
                counts["entries_with_session"] = con.execute(
                    "SELECT COUNT(*) FROM entries WHERE session_id IS NOT NULL"
                ).fetchone()[0]  # type: ignore
            except Exception:
                pass
            return counts


# ------------------------------ CLI ---------------------------------------- #


def _print_json(obj: Any) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def cli(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Session manager for Nomis (SQLite)")
    ap.add_argument(
        "--db", default=str(DEFAULT_DB), help="путь к SQLite (default: memory/retrieval.sqlite)"
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser(
        "init", help="создать таблицы/индексы и колонку session_id в entries при отсутствии"
    )

    p_back = sub.add_parser(
        "backfill", help="назначить session_id существующим записям по разрывам времени"
    )
    p_back.add_argument(
        "--gap", type=int, default=30, help="разрыв между сообщениями (мин) для начала новой сессии"
    )
    p_back.add_argument("--dry-run", action="store_true",
                        help="ничего не писать, только посчитать")

    p_recent = sub.add_parser("recent", help="последние сессии")
    p_recent.add_argument("--n", type=int, default=20)

    p_open = sub.add_parser("open", help="открыть новую сессию")
    p_open.add_argument("--title", default=None)
    p_open.add_argument("--meta", default=None, help="JSON-объект как строка")
    p_open.add_argument("--id", dest="sid", default=None,
                        help="необязательно: явный session_id")

    p_close = sub.add_parser("close", help="закрыть сессию")
    p_close.add_argument("--id", required=True, dest="sid")

    p_title = sub.add_parser("set-title", help="переименовать сессию")
    p_title.add_argument("--id", required=True, dest="sid")
    p_title.add_argument("--title", required=True)

    sub.add_parser("stats", help="сводная статистика")

    p_dump = sub.add_parser(
        "dump", help="выгрузить первые N записей конкретной сессии")
    p_dump.add_argument("--id", required=True, dest="sid")
    p_dump.add_argument("--limit", type=int, default=100)

    args = ap.parse_args(argv)
    store = SessionStore(Path(args.db))

    if args.cmd == "init":
        store.ensure_schema()
        print("OK: schema ensured")
        return 0

    if args.cmd == "backfill":
        store.ensure_schema()
        created, updated = store.backfill(
            gap_minutes=args.gap, dry_run=args.dry_run)
        print(
            f"backfill: sessions_created={created} entries_updated={updated} dry_run={args.dry_run}"
        )
        return 0

    if args.cmd == "recent":
        store.ensure_schema()
        _print_json([asdict(s) for s in store.recent(args.n)])
        return 0

    if args.cmd == "open":
        store.ensure_schema()
        meta = None
        if args.meta:
            try:
                meta = json.loads(args.meta)
            except Exception as e:
                print(f"WARN: meta is not valid JSON: {e}")
        s = store.open(title=args.title, meta=meta, sid=args.sid)
        _print_json(asdict(s))
        return 0

    if args.cmd == "close":
        store.ensure_schema()
        store.close(args.sid)
        print("OK: session closed")
        return 0

    if args.cmd == "set-title":
        store.ensure_schema()
        store.set_title(args.sid, args.title)
        print("OK: title updated")
        return 0

    if args.cmd == "stats":
        store.ensure_schema()
        _print_json(store.stats())
        return 0

    if args.cmd == "dump":
        store.ensure_schema()
        _print_json(store.entries_by_session(args.sid, limit=args.limit))
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(cli())

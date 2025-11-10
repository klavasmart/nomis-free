#!/usr/bin/env python3
import re
from pathlib import Path

P = Path("core/memory_maintainer.py")
s = P.read_text(encoding="utf-8")


def replace_add_entry(src: str) -> str:
    pat = re.compile(
        r"(?ms)^(\s*)def\s+add_entry\s*\([^)]*\):\s*.*?(?=^\s*def\s+\w+\s*\()", re.DOTALL
    )
    repl = r"""\1def add_entry(self, role: str, text: str, meta=None):
\1    \"\"\"Сохраняет запись в entries и (если доступно) в колонку session_id.
\1    meta может содержать 'session_id' — тогда кладём его в отдельную колонку.
\1    \"\"\"
\1    import json, sqlite3
\1    from datetime import datetime
\1    ts = datetime.utcnow().replace(microsecond=0).isoformat()
\1    meta = meta or {}
\1    session_id = meta.get("session_id")
\1    payload_meta = json.dumps(meta, ensure_ascii=False)
\1    with self.connect() as con:
\1        # колонка session_id может отсутствовать в старых схемах — аккуратно добавим
\1        try:
\1            cols = {r[1] for r in con.execute("PRAGMA table_info(entries)")}
\1            if "session_id" not in cols:
\1                con.execute("ALTER TABLE entries ADD COLUMN session_id TEXT")
\1        except Exception:
\1            pass
\1        # пробуем инсерт с session_id; если не взлетит — откатываемся на старый формат
\1        try:
\1            con.execute(
\1                "INSERT INTO entries(ts, role, text, meta, session_id) VALUES (?,?,?,?,?)",
\1                (ts, role, text, payload_meta, session_id),
\1            )
\1        except sqlite3.OperationalError:
\1            con.execute(
\1                "INSERT INTO entries(ts, role, text, meta) VALUES (?,?,?,?)",
\1                (ts, role, text, payload_meta),
\1            )
\1    return {"ok": True}
"""
    if not pat.search(src):
        raise SystemExit(
            "Не найдено тело функции add_entry — проверь core/memory_maintainer.py")
    return pat.sub(repl, src)


def replace_search(src: str) -> str:
    # заменяем всю функцию search на версию с опциональным фильтром sid (session_id)
    pat = re.compile(
        r"(?ms)^(\s*)def\s+search\s*\([^)]*\):\s*.*?(?=^\s*def\s+\w+\s*\()", re.DOTALL)
    repl = r"""\1def search(self, q: str, top_k: int = 5, sid: str = None):
\1    \"\"\"FTS5 + bm25 поиск; если sid задан — фильтруем в пределах session_id.\"\"\"
\1    import json
\1    with self.connect() as con:
\1        # базовый запрос FTS5 с ранжированием
\1        sql = (
\1            "SELECT e.id, e.ts, e.role, e.text, e.meta, "
\1            "bm25(entries_fts, 1.2, 0.75) AS score "
\1            "FROM entries_fts "
\1            "JOIN entries e ON e.id = entries_fts.rowid "
\1            "WHERE entries_fts MATCH ? "
\1        )
\1        params = [q]
\1        if sid:
\1            sql += "AND e.session_id = ? "
\1            params.append(sid)
\1        sql += "ORDER BY score LIMIT ?"
\1        params.append(int(top_k))
\1        rows = list(con.execute(sql, params))
\1    hits = []
\1    for r in rows:
\1        try:
\1            m = json.loads(r[4]) if r[4] else None
\1        except Exception:
\1            m = None
\1        hits.append({
\1            "id": r[0], "ts": r[1], "role": r[2], "text": r[3],
\1            "meta": m, "score": r[5],
\1        })
\1    return {"ok": True, "engine": "fts5+bm25", "hits": hits}
"""
    if not pat.search(src):
        raise SystemExit(
            "Не найдено тело функции search — проверь core/memory_maintainer.py")
    return pat.sub(repl, src)


s = replace_add_entry(s)
s = replace_search(s)
P.write_text(s, encoding="utf-8")
print("[OK] Patched core/memory_maintainer.py: add_entry + search(sid)")

# Persistence Quickstart

## Bootstrapping the DB
1. Sync env + virtualenv so `/etc/nomis.env` and `.venv` exist:
   ```bash
   make deps
   ```
2. Initialize/upgrade the SQLite schema (creates `apps/storage/nomis_web.db`; legacy archives may still live under `storage/`) and apply Alembic revisions:
   ```bash
   source .venv/bin/activate
   alembic -c apps/api/alembic.ini upgrade head
   ```
   > The API also auto-initializes on first start (`python -m apps.api.main`), but running Alembic keeps track of 0001–0016 revisions.
3. For the continuum sidecar DB ensure the directory exists, then seed tables:
   ```bash
   python - <<'PY'
   from memory import continuum_db
   continuum_db.init_db(force=True)
   PY
   ```

## Useful Diagnostics
All commands assume SQLite files live under `apps/storage/` (legacy copies can remain in `storage/`).

```bash
# Inspect latest chats & their last update
sqlite3 apps/storage/nomis_web.db <<'SQL'
.headers on
.mode box
SELECT id, title, archived, updated_at FROM chats ORDER BY datetime(updated_at) DESC LIMIT 5;
SQL

# Pending vs ok messages per chat
sqlite3 apps/storage/nomis_web.db <<'SQL'
SELECT chat_id, status, COUNT(*) AS rows
FROM messages
GROUP BY chat_id, status
ORDER BY datetime(MAX(created_at)) DESC;
SQL

# Last dialogue events (continuum)
sqlite3 apps/storage/nomis_web.db <<'SQL'
SELECT conversation_id, speaker, occurred_at
FROM dialogue_event
ORDER BY datetime(occurred_at) DESC
LIMIT 10;
SQL

# Continuum runtime tail (JSONL-compatible DB)
sqlite3 memory/continuum.db "SELECT ts, event, session_id FROM events ORDER BY datetime(ts) DESC LIMIT 10;"

# Facet registry
sqlite3 apps/storage/nomis_web.db "SELECT facet_id, name, function_role FROM facet ORDER BY facet_id;"

# Backfill dialogue events for legacy rows (dry run)
python -m apps.api.app.cli.backfill_dialogue_events --dry-run

# Export scrolls to storage/scrolls
python -m apps.api.app.cli.export_scrolls --out-dir storage/scrolls

# Messages without matching dialogue_event rows (sanity)
sqlite3 apps/storage/nomis_web.db <<'SQL'
WITH de AS (
  SELECT conversation_id, COUNT(*) AS ev
  FROM dialogue_event
  GROUP BY conversation_id
)
SELECT m.chat_id AS conversation_id, COUNT(*) AS msg,
       COALESCE(de.ev, 0) AS events
FROM messages m
LEFT JOIN de ON de.conversation_id = m.chat_id
GROUP BY m.chat_id
HAVING msg > events;
SQL

# Assistants stuck in pending >5 minutes
sqlite3 apps/storage/nomis_web.db <<'SQL'
SELECT id, chat_id, datetime(created_at) AS created
FROM messages
WHERE role='assistant' AND status='pending'
  AND datetime(created_at) < datetime('now', '-5 minutes');
SQL

# Event count per conversation (top 5)
sqlite3 apps/storage/nomis_web.db "SELECT conversation_id, COUNT(*) AS events FROM dialogue_event GROUP BY conversation_id ORDER BY events DESC LIMIT 5;"

# Latest stream metrics stored in metadata
sqlite3 apps/storage/nomis_web.db <<'SQL'
SELECT id,
       json_extract(metadata, '$.stream.ttfb_ms') AS ttfb_ms,
       json_extract(metadata, '$.stream.chunks') AS chunks
FROM messages
WHERE role='assistant'
ORDER BY datetime(created_at) DESC
LIMIT 10;
SQL
```

## Notes
- `DATABASE_URL` / `SQLITE_DB` (or `NOMIS_WEB_DATABASE_URL`) controls the primary file; default is `apps/storage/nomis_web.db` (if you see `storage/nomis_web.db`, treat it as a legacy/archived path).
- Run `alembic history --verbose` to confirm migrations; SQLite-safe guards make repeated runs idempotent.
- Postgres bring-up follows the same steps once `NOMIS_WEB_DATABASE_URL` points at the new DSN—run `alembic upgrade head`, then backfill data as described in `docs/APPENDIX_PERSISTENCE.md`.
- CI smoke to keep migrations healthy: init a fresh SQLite file, run `alembic upgrade head`, assert `SELECT COUNT(*)=4 FROM facet`, then insert a synthetic message and verify a paired `dialogue_event` appears.
- State snapshots are persisted automatically by `service/memory_daemon.py` every 20 processed dialogue events or 5 minutes (whichever comes first); no manual action is required between restarts.

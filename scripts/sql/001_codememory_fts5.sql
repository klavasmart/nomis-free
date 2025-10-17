PRAGMA journal_mode=WAL;
BEGIN;

CREATE TABLE IF NOT EXISTS code_entries(
  id    INTEGER PRIMARY KEY,
  ts    INTEGER,
  scope TEXT,
  role  TEXT,
  text  TEXT NOT NULL,
  meta  TEXT
);

DROP TRIGGER IF EXISTS code_entries_ai;
DROP TRIGGER IF EXISTS code_entries_ad;
DROP TRIGGER IF EXISTS code_entries_au;
DROP TABLE   IF EXISTS code_entries_fts;

CREATE VIRTUAL TABLE code_entries_fts
USING fts5(ts UNINDEXED, role UNINDEXED, text, scope, meta,
           content='code_entries', content_rowid='id');

CREATE TRIGGER code_entries_ai AFTER INSERT ON code_entries BEGIN
  INSERT INTO code_entries_fts(rowid, ts, role, text, scope, meta)
  VALUES (new.id, new.ts, new.role, new.text, new.scope, new.meta);
END;

CREATE TRIGGER code_entries_ad AFTER DELETE ON code_entries BEGIN
  INSERT INTO code_entries_fts(code_entries_fts, rowid, text)
  VALUES ('delete', old.id, old.text);
END;

CREATE TRIGGER code_entries_au AFTER UPDATE ON code_entries BEGIN
  INSERT INTO code_entries_fts(code_entries_fts, rowid, text)
  VALUES ('delete', old.id, old.text);
  INSERT INTO code_entries_fts(rowid, ts, role, text, scope, meta)
  VALUES (new.id, new.ts, new.role, new.text, new.scope, new.meta);
END;

COMMIT;

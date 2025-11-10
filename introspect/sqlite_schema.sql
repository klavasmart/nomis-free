CREATE TABLE sqlite_sequence(name,seq);

CREATE TABLE idempotency_cache (
  request_id TEXT PRIMARY KEY,
  route TEXT NOT NULL,
  answer TEXT NOT NULL,
  meta   TEXT,
  ts     TEXT NOT NULL
);

CREATE TABLE "entries"(
        id   TEXT PRIMARY KEY,
        ts   TEXT,
        role TEXT NOT NULL,
        text TEXT NOT NULL,
        meta TEXT
    );

CREATE VIRTUAL TABLE entries_fts USING fts5(text, role, meta, id UNINDEXED, ts UNINDEXED, tokenize='porter');

CREATE TABLE 'entries_fts_data'(id INTEGER PRIMARY KEY, block BLOB);

CREATE TABLE 'entries_fts_idx'(segid, term, pgno, PRIMARY KEY(segid, term)) WITHOUT ROWID;

CREATE TABLE 'entries_fts_content'(id INTEGER PRIMARY KEY, c0, c1, c2, c3, c4);

CREATE TABLE 'entries_fts_docsize'(id INTEGER PRIMARY KEY, sz BLOB);

CREATE TABLE 'entries_fts_config'(k PRIMARY KEY, v) WITHOUT ROWID;


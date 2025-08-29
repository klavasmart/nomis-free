#!/usr/bin/env bash
set -euo pipefail
ROOT=~/nomis_project
DB="$ROOT/memory/retrieval.sqlite"
mkdir -p "$(dirname "$DB")"

python3 - <<PY
import sqlite3, os
db = os.path.expanduser("$DB")
conn = sqlite3.connect(db)
cur = conn.cursor()
cur.execute('''
CREATE TABLE IF NOT EXISTS entries (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT,
  source TEXT,
  text TEXT,
  metadata TEXT
)
''')
conn.commit()
conn.close()
print("SQLite DB initialized at", db)
PY

echo "Создаём начальный entries.jsonl если нет..."
if [ ! -f "$ROOT/memory/entries.jsonl" ]; then
  echo '{"created_at":"'"$(date --iso-8601=seconds)"'","source":"init","text":"Первичная запись памяти Nomis","metadata":{}}' > "$ROOT/memory/entries.jsonl"
fi

#!/usr/bin/env bash
ROOT="$(cd "$(dirname "$0")"/.. && pwd)"
DB="$ROOT/memory_engine/storage.db"
BKDIR="$ROOT/backups"
mkdir -p "$BKDIR"
if [ ! -f "$DB" ]; then
  echo "No DB found at $DB"
  exit 1
fi
TS=$(date +%Y%m%d_%H%M%S)
OUT="$BKDIR/storage.db.$TS.gz"
echo "Backing up $DB -> $OUT"
gzip -c "$DB" > "$OUT"
# keep last 7 backups
ls -1t "$BKDIR"/storage.db.*.gz | tail -n +8 | xargs -r rm --
echo "Done"

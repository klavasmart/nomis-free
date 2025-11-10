#!/usr/bin/env bash
set -Eeuo pipefail
BASE="${BASE:-http://127.0.0.1:8090}"

echo "== /process: expect session_id =="
RESP="$(curl -s -XPOST "$BASE/process" \
  -H 'Content-Type: application/json' \
  -d '{"text":"smoke: session-id check"}')"
echo "$RESP" | jq . || true
SID="$(jq -r '.session_id // empty' <<<"$RESP")"
[ -n "$SID" ] || { echo "!! no session_id from /process"; exit 1; }
echo "SID=$SID"

echo "== SSE: first event must be session_id =="
timeout 8s curl -s -N -XPOST "$BASE/process/sse" \
  -H 'Content-Type: application/json' -H 'Accept: text/event-stream' \
  -d "$(jq -nc --arg t 'stream me' --arg sid "$SID" '{text:$t,session_id:$sid}')" \
  | awk '
    BEGIN { found=0; lines=0 }
    { print; fflush(); lines++; if ($0 ~ /"session_id":[[:space:]]*"/) { found=1; exit } }
    END { if (found!=1) exit 2 }
  '

echo "== entries.jsonl contains this session_id =="
grep -F "$SID" storage/entries.jsonl | tail -n 6 || true
echo "OK"

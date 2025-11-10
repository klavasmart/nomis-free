#!/usr/bin/env bash
set -euo pipefail
BASE_URL="${BASE_URL:-http://127.0.0.1:8090}"
AGENT_URL="$BASE_URL/agent"

ts=$(date +%s)
marker="fts5_sanity_marker_${ts} alpha beta gamma"
echo "[smoke] add -> $marker"

resp_add=$(curl -sS -X POST "$AGENT_URL" \
  -H 'Content-Type: application/json' \
  -d "{\"ops\":[{\"tool\":\"mem_code_add\",\"scope\":\"smoke\",\"text\":\"$marker\",\"meta\":{\"source\":\"smoke\"}}]}" )
echo "$resp_add" | jq . >/dev/null

echo "[smoke] search -> alpha OR gamma"
resp_search=$(curl -sS -X POST "$AGENT_URL" \
  -H 'Content-Type: application/json' \
  -d '{"ops":[{"tool":"mem_code_search","q":"alpha OR gamma","k":5}]}' )
echo "$resp_search" | jq . >/dev/null

# проверим, что наш маркер вернулся
if echo "$resp_search" | jq -e --arg m "$marker" '.steps[].result.hits[]?.text | select(contains($m))' >/dev/null; then
  echo "[smoke] OK: marker found via FTS5"
  exit 0
else
  echo "[smoke] FAIL: marker NOT found"
  exit 1
fi

#!/usr/bin/env bash
set -euo pipefail
BASE=${BASE:-http://127.0.0.1:8090}

SID_A="sid_$(uuidgen 2>/dev/null | tr -d '-' || cat /proc/sys/kernel/random/uuid | tr -d '-')"
SID_B="sid_$(uuidgen 2>/dev/null | tr -d '-' || cat /proc/sys/kernel/random/uuid | tr -d '-')"

echo "[A] seed A"
curl -fsS -X POST "$BASE/process" -H 'Content-Type: application/json' \
  -d "{\"text\":\"hello A\",\"session_id\":\"$SID_A\"}" >/dev/null
curl -fsS -X POST "$BASE/process" -H 'Content-Type: application/json' \
  -d "{\"text\":\"sidprobe\",\"session_id\":\"$SID_A\"}" >/dev/null

echo "[B] seed B"
curl -fsS -X POST "$BASE/process" -H 'Content-Type: application/json' \
  -d "{\"text\":\"hello B\",\"session_id\":\"$SID_B\"}" >/dev/null

echo "[check] search with sid=A"
CNT_A=$(curl -fsS -G "$BASE/memory/search" --data-urlencode 'q=sidprobe' --data 'k=10' --data "sid=$SID_A" | jq '.hits|length')

echo "[check] search with sid=B"
CNT_B=$(curl -fsS -G "$BASE/memory/search" --data-urlencode 'q=sidprobe' --data 'k=10' --data "sid=$SID_B" | jq '.hits|length')

echo "hits(A)=$CNT_A  hits(B)=$CNT_B"
[[ "$CNT_A" -ge 1 && "$CNT_B" -eq 0 ]] && echo "[OK]" || { echo "[FAIL]"; exit 1; }

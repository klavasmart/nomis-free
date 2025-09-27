#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")/.."

T="sidprobe-$(date +%s)"

post() {
  curl -s -XPOST http://127.0.0.1:8090/process \
    -H 'Content-Type: application/json' \
    -d "$1"
}

gethits() {
  # $1 = SID (или пусто), $2 = k
  curl -s -G http://127.0.0.1:8090/memory/search \
    --data-urlencode "q=$T" \
    --data "k=${2:-50}" \
    ${1:+--data "sid=$1"}
}

# A
SID_A=$(post "{\"text\":\"$T hello from A\"}" | jq -r '.session_id')
post "{\"text\":\"$T second A\",\"session_id\":\"$SID_A\"}" >/dev/null
# B
SID_B=$(post "{\"text\":\"$T hello from B\"}" | jq -r '.session_id')
post "{\"text\":\"$T second B\",\"session_id\":\"$SID_B\"}" >/dev/null

echo "SIDA=$SID_A"
echo "SIDB=$SID_B"

fmt='[.ts, .role, (.meta.session_id // "-"), .text] | @tsv'

echo "-- unfiltered --"
gethits "" 50 | jq -r '.hits.hits // .hits | .[] | '"$fmt"

echo "-- filtered A --"
gethits "$SID_A" 50 | tee /tmp/hitsA.json | jq -r '.hits.hits // .hits | .[] | '"$fmt"
jq -e --arg sid "$SID_A" '([.hits.hits // .hits | .[] | select((.meta.session_id // "") != $sid)] | length) == 0' /tmp/hitsA.json >/dev/null \
  && echo "[OK] all hits A have sid=$SID_A"

echo "-- filtered B --"
gethits "$SID_B" 50 | tee /tmp/hitsB.json | jq -r '.hits.hits // .hits | .[] | '"$fmt"
jq -e --arg sid "$SID_B" '([.hits.hits // .hits | .[] | select((.meta.session_id // "") != $sid)] | length) == 0' /tmp/hitsB.json >/dev/null \
  && echo "[OK] all hits B have sid=$SID_B"

# Показать последние записи в raw-журнале на всякий
echo "-- tail entries.jsonl --"
tail -n 8 storage/entries.jsonl | jq -r '"\(.ts)\t\(.role)\t\(.meta.session_id // "-")\t\(.text)"'

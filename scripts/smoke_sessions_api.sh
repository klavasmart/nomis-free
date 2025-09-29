#!/usr/bin/env bash
set -Eeuo pipefail
BASE="${BASE:-http://127.0.0.1:8090}"

have_sessions(){
  curl -sf "$BASE/openapi.json" | jq -e '.paths | keys[] | select(startswith("/sessions"))' >/dev/null
}

if ! have_sessions; then
  cat <<'MSG'
⚠ /sessions/* отсутствуют в OpenAPI (похоже, активен fallback).
Чтобы включить внешний роутер сессий:
  export NOMIS_SESSIONS_BACKEND=external
  ./bin/nomisctl stop; pkill -f "uvicorn.*interfaces.nomis_real_service" || true
  ./bin/nomisctl start
После этого запустите снова: scripts/smoke_sessions_api.sh
MSG
  exit 0
fi

# 1) stats/recent
echo "== stats/recent =="
curl -s "$BASE/sessions/stats" | jq .
curl -s "$BASE/sessions/recent" | jq . | sed -n '1,40p'

# 2) open -> sid
echo "== open =="
SID="$(curl -s -XPOST "$BASE/sessions/open" -H 'Content-Type: application/json' \
  -d '{"title":"smoke ext api","meta":{"who":"smoke"}}' | jq -r '.id // empty')"
[ -n "$SID" ] || { echo "!! /sessions/open не вернул id"; exit 2; }
echo "SID=$SID"

# 3) title
curl -s -XPOST "$BASE/sessions/title" -H 'Content-Type: application/json' \
  -d "$(jq -nc --arg sid "$SID" --arg t 'smoke renamed' '{id:$sid,title:$t}')" | jq .

# 4) post messages via /process with that sid
curl -s -XPOST "$BASE/process" -H 'Content-Type: application/json' \
  -d "$(jq -nc --arg sid "$SID" '{text:"hello from sessions api",session_id:$sid}')" | jq .

# 5) list entries
echo "== entries =="
curl -s "$BASE/sessions/$SID/entries?limit=10" | jq .

# 6) close
echo "== close =="
curl -s -XPOST "$BASE/sessions/close" -H 'Content-Type: application/json' \
  -d "$(jq -nc --arg sid "$SID" '{id:$sid}')" | jq .
echo "OK"

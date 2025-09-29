#!/usr/bin/env bash
set -Eeuo pipefail
SID=$(curl -s -XPOST http://127.0.0.1:8090/process -H 'Content-Type: application/json' -d '{"text":"sse check"}' | jq -r .session_id)
test -n "$SID"
timeout 6s curl -s -N -XPOST http://127.0.0.1:8090/process/sse \
  -H 'Content-Type: application/json' -H 'Accept: text/event-stream' \
  -d "$(jq -nc --arg t 'stream me' --arg sid "$SID" '{text:$t,session_id:$sid}')" \
  | sed -n '1,4p'

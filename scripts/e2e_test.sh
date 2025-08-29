#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")"/.. && pwd)"
MEM_API="http://127.0.0.1:8001"
AGENT_API="http://127.0.0.1:8002"

echo "1) Checking health: memory_engine and agent endpoints"
if ! curl -s "${MEM_API}/memory?q=test" >/dev/null ; then
  echo "memory_engine not responding at ${MEM_API}"
  exit 2
fi
if ! curl -s "${AGENT_API}/ask" -X POST -H 'Content-Type: application/json' -d '{"text":"healthcheck"}' >/dev/null ; then
  echo "agent may not be ready (POST /ask returned non-200)"
fi

echo "2) Post test memory"
curl -s -X POST "${MEM_API}/memory" -H "Content-Type: application/json" \
  -d '{"title":"e2e-test","text":"This is an e2e test record","tags":["e2e"]}' \
  | jq . || true

echo "3) Ask agent a test question"
RESP=$(curl -s -X POST "${AGENT_API}/ask" -H "Content-Type: application/json" -d '{"text":"Пожалуйста, кратко ответь: сколько будет 2+2?" }')
echo "Agent response: ${RESP}"

echo "4) Run summarizer"
python3 "$ROOT/scripts/summarize_continuum.py" || true

echo "E2E script finished."

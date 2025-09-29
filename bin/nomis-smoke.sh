#!/usr/bin/env bash
set -euo pipefail
BASE=${BASE:-http://127.0.0.1:8090}
echo "[health]";   curl -s "$BASE/models/health" | jq .
echo "[emb]   ";   curl -s "$BASE/memory/embeddings/status" | jq .
echo "[reindex]";  curl -s -XPOST "$BASE/memory/reindex" | jq .
echo "[search]";   curl -s "$BASE/memory/search?q=hello%20nomis&k=3" | jq .
echo "[SSE demo] Ctrl+C to stop"
curl -N -X POST "$BASE/process/sse" -H 'Content-Type: application/json' -d '{"text":"расскажи шутку"}'

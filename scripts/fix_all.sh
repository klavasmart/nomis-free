#!/usr/bin/env bash
set -euo pipefail
BASE=${BASE:-http://127.0.0.1:8090}

echo "[1/4] stop legacy webhook (if any)"
pkill -f 'uvicorn .*interfaces\.adapter_webhook:app' 2>/dev/null || true

echo "[2/4] free port 8090"
fuser -k 8090/tcp 2>/dev/null || true

echo "[3/4] restart web"
systemctl restart nomis

echo "[4/4] wait health"
for i in {1..40}; do
  code=$(curl -s -o /dev/null -w "%{http_code}" "$BASE/models/health" || true)
  [[ "$code" == "200" ]] && break
  sleep 0.3
done
curl -fsS "$BASE/models/health" | jq .
echo "- openapi size: $(curl -fsS "$BASE/openapi.json" | wc -c 2>/dev/null || echo 0) bytes"

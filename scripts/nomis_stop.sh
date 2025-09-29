#!/usr/bin/env bash
set -euo pipefail
echo "stopping :8010 and :8090"
kill -9 $(lsof -t -i :8010) 2>/dev/null || true
kill -9 $(lsof -t -i :8090) 2>/dev/null || true
pkill -9 -f "llama_cpp\.server" 2>/dev/null || true
pkill -9 -f "uvicorn .*interfaces\.adapter_webhook:app" 2>/dev/null || true
for p in 8010 8090; do
  for i in {1..50}; do
    ss -lptn | grep -q ":$p " || break
    sleep 0.2
  done
done
echo "done."

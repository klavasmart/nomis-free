#!/usr/bin/env bash
set -Eeuo pipefail
for P in 8010 8011 8090 8091; do
  ss -ltnp | grep -q ":$P\\b" || continue
  echo ">> Чищу порт $P"
  lsof -nP -iTCP:$P -sTCP:LISTEN -t | xargs -r kill -TERM || true
  sleep 1
  fuser -k ${P}/tcp 2>/dev/null || true
done
echo "Остатки uvicorn/llama:"
ps -ef | egrep 'uvicorn|llama_cpp\.server|llama-server' | grep -v egrep || true

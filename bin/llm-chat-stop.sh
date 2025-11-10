#!/usr/bin/env bash
set -euo pipefail
PORT="${LLM_CHAT_PORT:-8012}"
PIDS="$(ss -lptn "sport = :$PORT" 2>/dev/null | sed -n 's/.*pid=\([0-9]\+\).*/\1/p' | sort -u)"
if [ -n "$PIDS" ]; then
  echo "→ Останавливаю чат-сервер на :$PORT (pids: $PIDS)"
  kill -TERM $PIDS || true
else
  echo "ℹ Нет процессов на :$PORT"
fi

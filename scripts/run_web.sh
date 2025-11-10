#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
. venv/bin/activate
export LLM_URL="${LLM_URL:-http://127.0.0.1:8010/v1}"
export NO_PROXY="127.0.0.1,localhost,::1"
export no_proxy="$NO_PROXY"
PORT="${NOMIS_PORT:-8091}"
mkdir -p logs
exec python -m uvicorn interfaces.bridge_app:app --host 127.0.0.1 --port "$PORT" --workers 1 --log-level debug

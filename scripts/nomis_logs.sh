#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
echo "---- llama_cpp.server.log (tail -n 120) ----"
tail -n 120 "$ROOT/logs/llama_cpp.server.log" || true
echo
echo "---- nomis-web.log (tail -n 120) ----"
tail -n 120 "$ROOT/logs/nomis-web.log" || true

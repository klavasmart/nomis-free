#!/usr/bin/env bash
set -Eeuo pipefail
if [ -z "${1:-}" ]; then
  echo "usage: $(basename "$0") \"your question\" [K]"; exit 1
fi
export TOPK="${2:-5}"
python3 memory/search_memory.py "$1"

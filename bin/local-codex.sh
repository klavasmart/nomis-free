#!/usr/bin/env bash
set -Eeuo pipefail
goal="${1:-}"; repo="${2:-.}"
if [[ -z "$goal" ]]; then
  echo "usage: $(basename "$0") \"цель\" [путь_к_репо]"; exit 2
fi
python3 agents/local_codex.py --goal "$goal" --repo "$repo"

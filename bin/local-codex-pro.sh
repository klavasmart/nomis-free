#!/usr/bin/env bash
set -Eeuo pipefail
# Максимальные права (как у Codex): все команды и удаление файлов разрешены.
export ALLOW_ALL_CMDS=1
export ALLOW_DELETE=1
python3 agents/local_codex.py --goal "${1:-}" --repo "${2:-.}"

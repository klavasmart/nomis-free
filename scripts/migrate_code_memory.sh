#!/usr/bin/env bash
set -euo pipefail

DB="${CODE_MEMORY_SQLITE:-memory/code_retrieval.sqlite}"
echo "[i] migrating CodeMemory at $DB"
python3 tools/migrate_codememory.py "$DB"
echo "[✓] CodeMemory migration complete"

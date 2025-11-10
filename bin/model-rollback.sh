#!/usr/bin/env bash
set -euo pipefail
ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
. "$ROOT/bin/nomis-env.sh" >/dev/null
ACTIVE_CUR="$NOMIS_DIR/models/active/current.gguf"
if [ -f "$NOMIS_DIR/logs/active_model_backup.env" ]; then
  . "$NOMIS_DIR/logs/active_model_backup.env"
  if [ -n "${prev_target:-}" ] && [ -f "$prev_target" ]; then
    ln -sfn "$prev_target" "$ACTIVE_CUR"
    ln -sfn "$ACTIVE_CUR" "$NOMIS_DIR/models/active/text.gguf"
    echo "↩ Откат: current/text → $prev_target"
    exit 0
  fi
fi
echo "Нет валидного бэкапа для отката"

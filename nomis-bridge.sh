#!/usr/bin/env bash
set -euo pipefail

CMD_FILE="nomis.cmd.json"
RESP_FILE="nomis.resp.json"

while true; do
  if [ -f "$CMD_FILE" ]; then
    jq -r '.cmd' "$CMD_FILE" > .nomis.tmp.sh
    chmod +x .nomis.tmp.sh
    echo "→ running $(jq -r '.cmd' "$CMD_FILE")"
    { OUT=$(. .nomis.tmp.sh 2>&1); RET=$?; } || true
    jq -n --arg out "$OUT" --argjson code "$RET" '{"ok":true,"code":$code,"out":$out}' > "$RESP_FILE"
    mv "$CMD_FILE" "$CMD_FILE.processed.$(date +%s)"
    rm -f .nomis.tmp.sh
  fi
  sleep 1
done

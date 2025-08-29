#!/usr/bin/env bash
# respond — прокси: вызывает talk.py с аргументами
BASE_DIR="$(dirname "$0")/.."
PY="$BASE_DIR/venv/bin/python3"
TALK="$BASE_DIR/cli/commands/talk.py"

if [ "$#" -gt 0 ]; then
    exec "$PY" "$TALK" "$@"
else
    exec "$PY" "$TALK"
fi

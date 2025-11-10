#!/usr/bin/env bash
# Lightweight entry point for local/CI checks.
# Ensures architecture guard runs before the test suite.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "$ROOT"

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 not found in PATH" >&2
  exit 1
fi

python3 -m tools.architecture_guard

if command -v pytest >/dev/null 2>&1; then
  python3 -m pytest -q "$@"
else
  echo "pytest not found; skipping test phase" >&2
fi

#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LLAMA_DIR="$ROOT/llama.cpp"
mkdir -p "$LLAMA_DIR/build"
cd "$LLAMA_DIR/build"
# by default try to build without CURL if not present
cmake .. -DLLAMA_CURL=OFF
cmake --build . --config Release
echo "Built llama.cpp. Binary should be at $LLAMA_DIR/build/main or $LLAMA_DIR/main depending on project version"

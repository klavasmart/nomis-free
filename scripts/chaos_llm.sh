#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "Usage: $0 {pause|resume}" >&2
  exit 1
}

[ $# -eq 1 ] || usage

case "$1" in
  pause)
    pkill -STOP -f "llama_cpp.server.*:8010" || echo "llama_cpp.server on :8010 not found"
    ;;
  resume)
    pkill -CONT -f "llama_cpp.server.*:8010" || echo "llama_cpp.server on :8010 not found"
    ;;
  *)
    usage
    ;;
esac

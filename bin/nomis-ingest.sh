#!/usr/bin/env bash
set -Eeuo pipefail
if [ -z "${1:-}" ]; then
  echo "usage: $(basename "$0") /path/to/course_dir [COURSE_NAME]"; exit 1
fi
export COURSE_NAME="${2:-Course}"
python3 memory/ingest_course.py "$1"

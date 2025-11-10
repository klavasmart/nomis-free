#!/usr/bin/env bash
set -euo pipefail
ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
export NOMIS_DIR="${NOMIS_DIR:-$ROOT}"
# Нормализуем синонимы путей:
export PROJECT_DIR="${PROJECT_DIR:-$NOMIS_DIR}"
export ROOT_DIR="${ROOT_DIR:-$NOMIS_DIR}"
# Подтягиваем overrides из config/paths.env (если есть):
[ -f "$NOMIS_DIR/config/paths.env" ] && set +u && . "$NOMIS_DIR/config/paths.env" && set -u
# Гарантируем, что ключевые переменные определены:
: "${NOMIS_DIR:?NOMIS_DIR is required}"
: "${PROJECT_DIR:?PROJECT_DIR is required}"
: "${ROOT_DIR:?ROOT_DIR is required}"
printf "NOMIS_DIR=%s\nPROJECT_DIR=%s\nROOT_DIR=%s\n" "$NOMIS_DIR" "$PROJECT_DIR" "$ROOT_DIR"

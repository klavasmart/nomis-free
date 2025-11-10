#!/usr/bin/env bash
# Installs system packages and bootstraps the Nomis Python environment.
# Usage: ./scripts/install_nomis_deps.sh [PATH_TO_REPO]

set -euo pipefail

ROOT_ARG="${1:-}"
if [[ -n "$ROOT_ARG" ]]; then
  ROOT="$(cd "$ROOT_ARG" && pwd)"
else
  ROOT="$(cd "$(dirname "$0")/.." && pwd)"
fi

if [[ ! -d "$ROOT" ]]; then
  echo "Repository root not found: $ROOT" >&2
  exit 1
fi

VENV_DIR="${VENV_DIR:-$ROOT/venv}"
REQUIREMENTS_FILE="${REQUIREMENTS_FILE:-$ROOT/requirements.txt}"

printf '==> Nomis dependency installer\nRoot: %s\nVenv: %s\n\n' "$ROOT" "$VENV_DIR"

if command -v sudo >/dev/null 2>&1 && command -v apt >/dev/null 2>&1; then
  echo "==> Installing system packages via apt"
  sudo apt update
  sudo apt install -y \
    build-essential cmake git pkg-config curl wget \
    python3 python3-venv python3-dev python3-pip python3-setuptools \
    libffi-dev libssl-dev libopenblas-dev liblapack-dev libomp-dev \
    libsndfile1-dev libasound2-dev libpulse-dev portaudio19-dev \
    libcurl4-openssl-dev
else
  echo "[warn] Skipping apt install (sudo/apt unavailable)"
fi

echo "==> Preparing virtual environment"
mkdir -p "$ROOT"
if [[ ! -d "$VENV_DIR" ]]; then
  python3 -m venv "$VENV_DIR"
  echo "created $VENV_DIR"
else
  echo "venv already exists"
fi
# shellcheck source=/dev/null
source "$VENV_DIR/bin/activate"

pip install --upgrade pip setuptools wheel >/dev/null

if [[ -f "$REQUIREMENTS_FILE" ]]; then
  echo "==> Installing Python requirements from $(basename "$REQUIREMENTS_FILE")"
  pip install -r "$REQUIREMENTS_FILE"
else
  echo "==> Installing baseline Python packages"
  pip install fastapi "uvicorn[standard]" httpx pydantic python-multipart \
    sentence-transformers faiss-cpu llama-cpp-python >/dev/null
fi

echo "==> Running bootstrap script"
if [[ -x "$ROOT/bootstrap.sh" ]]; then
  "$ROOT/bootstrap.sh"
else
  echo "[warn] bootstrap.sh not executable or missing; skipped"
fi

echo "==> Done"

#!/usr/bin/env bash
set -euo pipefail

# Путь проекта
ROOT="$HOME/nomis_project"
VENV="$ROOT/venv"
SCRIPTS_DIR="$ROOT/scripts"

echo "=== Nomis deps installer ==="
echo "Project root: $ROOT"
echo

# 0) проверка наличия sudo (WSL/Ubuntu)
if ! command -v sudo >/dev/null 2>&1; then
  echo "Warning: sudo not found; running as current user. If permissions error occurs, re-run with sudo."
fi

echo "1) apt: update && install build deps (may ask password)..."
sudo apt update
sudo apt install -y build-essential cmake git wget curl pkg-config \
    python3-venv python3-pip python3-dev python3-setuptools \
    libffi-dev libssl-dev libopenblas-dev liblapack-dev libomp-dev \
    libsndfile1-dev libasound2-dev libpulse-dev portaudio19-dev \
    libcurl4-openssl-dev

echo
echo "2) create venv if missing: $VENV"
mkdir -p "$ROOT"
if [ ! -d "$VENV" ]; then
  python3 -m venv "$VENV"
  echo "Virtualenv created at $VENV"
else
  echo "Virtualenv already exists: $VENV"
fi

# Activate venv (for script)
# shellcheck source=/dev/null
source "$VENV/bin/activate"

echo
echo "3) upgrade pip / setuptools / wheel"
pip install --upgrade pip setuptools wheel

echo
echo "4) install core Python packages"
# Core: fastapi / uvicorn / requests / pydantic etc.
pip install fastapi "uvicorn[standard]" requests pydantic python-multipart jinja2

echo
echo "5) NLP / model helpers (transformers, safetensors, huggingface-hub, sentence-transformers)"
pip install transformers safetensors huggingface-hub "sentence-transformers"

echo
echo "6) embeddings / DB / vector search (optional but recommended)"
read -r -p "Install faiss-cpu and chromadb (recommended for RAG)? [y/N] " INSTALL_VECT
if [[ "${INSTALL_VECT:-N}" =~ ^[Yy]$ ]]; then
  pip install faiss-cpu chromadb
else
  echo "Skipping faiss-cpu & chromadb"
fi

echo
echo "7) audio: vosk, sounddevice, pyttsx3 (TTS), soundfile"
pip install vosk sounddevice pyttsx3 soundfile

echo
echo "8) optional: llama-cpp-python (python bindings to llama.cpp) — needs cmake + build tools"
read -r -p "Install llama-cpp-python (may compile locally)? [y/N] " INSTALL_LCPP
if [[ "${INSTALL_LCPP:-N}" =~ ^[Yy]$ ]]; then
  pip install "llama-cpp-python"
else
  echo "Skipping llama-cpp-python"
fi

echo
echo "9) PyTorch (CPU wheels) — optional but often required for transformers' backend"
read -r -p "Install PyTorch CPU wheels via official index (recommended if you need PyTorch)? [y/N] " INSTALL_TORCH
if [[ "${INSTALL_TORCH:-N}" =~ ^[Yy]$ ]]; then
  echo "Installing PyTorch (CPU) — this can take time and disk space..."
  pip install --index-url https://download.pytorch.org/whl/cpu torch torchvision torchaudio
else
  echo "Skipping PyTorch installation"
fi

echo
echo "10) handy CLI tools"
pip install black isort pre-commit

echo
echo "11) post-install: create convenient activate script"
ACTIVATE_HELPER="$ROOT/activate_nomis.sh"
cat > "$ACTIVATE_HELPER" <<'SH'
#!/usr/bin/env bash
# quick helper: cd to project + activate venv
cd "$HOME/nomis_project" || exit 1
# shellcheck disable=SC1090
source "$HOME/nomis_project/venv/bin/activate"
PS1="\[\e[1;36m\](nomis) \[\e[1;33m\]\u@\h\[\e[0;32m\]:\w\[\e[0m\]\$ "
export PS1
echo "Activated Nomis venv and changed to $(pwd)"
SH
chmod +x "$ACTIVATE_HELPER"

echo
echo "All done. To start working:"
echo "  source $ACTIVATE_HELPER"
echo "or"
echo "  source $VENV/bin/activate && cd $ROOT"
echo
echo "Notes:"
echo " - If you plan to build llama.cpp, cmake and libcurl4-openssl-dev are already installed."
echo " - Installing PyTorch/faiss may consume a lot of disk space. Cancel if you have constraints."
echo " - You can create separate venvs for jan / memory_engine / agent / voice if you want isolation."

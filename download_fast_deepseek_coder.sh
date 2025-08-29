#!/usr/bin/env bash
set -euo pipefail
REPO="TheBloke/deepseek-coder-1.3b-instruct-GGUF"
DST_DIR="$HOME/nomis_project/models/fast_model"
mkdir -p "$DST_DIR"
cd "$DST_DIR"
echo "Destination: $DST_DIR"

# 1) huggingface-cli if available and logged in
if command -v huggingface-cli >/dev/null 2>&1; then
  if huggingface-cli whoami >/dev/null 2>&1; then
    echo "[1/4] huggingface-cli logged in — attempting shallow clone..."
    tmp="$(mktemp -d)"
    if git clone --depth 1 "https://huggingface.co/${REPO}" "$tmp" >/dev/null 2>&1; then
      echo "Copying files from HF repo..."
      cp -av "$tmp/"* .
      rm -rf "$tmp"
    else
      echo "huggingface clone failed or no large files in repo — continuing..."
      rm -rf "$tmp"
    fi
  else
    echo "[1/4] huggingface-cli present but not logged in — run: huggingface-cli login"
  fi
else
  echo "[1/4] huggingface-cli not installed — skipping"
fi

# 2) git + git-lfs clone
if [ "$(ls -1 *.gguf 2>/dev/null | wc -l)" -eq 0 ]; then
  if command -v git >/dev/null 2>&1 && command -v git-lfs >/dev/null 2>&1; then
    echo "[2/4] git+git-lfs available — attempting clone (may fetch large files)..."
    TMPDIR="$(mktemp -d)"
    if git clone "https://huggingface.co/${REPO}" "$TMPDIR" --depth 1 >/dev/null 2>&1; then
      cp -av "$TMPDIR/"* .
      rm -rf "$TMPDIR"
    else
      echo "git-lfs clone failed or didn't provide model file — continuing..."
      rm -rf "$TMPDIR"
    fi
  else
    echo "[2/4] git/git-lfs not fully available — skipping"
  fi
fi

# 3) direct curl attempts using HF_TOKEN if set
if [ "$(ls -1 *.gguf 2>/dev/null | wc -l)" -eq 0 ]; then
  if [ -n "${HF_TOKEN-}" ]; then
    echo "[3/4] HF_TOKEN present — trying direct download variants..."
    FILES=("deepseek-coder-1.3b-instruct-GGUF.gguf" "deepseek-coder-1.3b-Q4_K_M.gguf" "deepseek-coder-1.3b-instruct-Q4_K_M.gguf" "deepseek-coder-1.3b.gguf")
    for f in "${FILES[@]}"; do
      url="https://huggingface.co/${REPO}/resolve/main/${f}"
      echo "Trying: $f"
      if curl -fSL -H "Authorization: Bearer ${HF_TOKEN}" -o "$f" "$url"; then
        echo "Downloaded $f"
        break
      else
        rm -f "$f" 2>/dev/null || true
      fi
    done
  else
    echo "[3/4] No HF_TOKEN — skipping direct download step."
  fi
fi

# 4) If still not found, try TheBloke's direct release URL patterns (best-effort, no auth)
if [ "$(ls -1 *.gguf 2>/dev/null | wc -l)" -eq 0 ]; then
  echo "[4/4] Attempting unauthenticated direct fetch (best-effort)..."
  # these URLs might not work if HF requires auth; kept as fallback only
  FILES_PUBLIC=("deepseek-coder-1.3b-instruct-GGUF.gguf" "deepseek-coder-1.3b-Q4_K_M.gguf")
  for f in "${FILES_PUBLIC[@]}"; do
    url="https://huggingface.co/${REPO}/resolve/main/${f}"
    echo "Trying (public): $url"
    if curl -fSL -o "$f" "$url"; then
      echo "Downloaded $f"
      break
    else
      rm -f "$f" 2>/dev/null || true
    fi
  done
fi

# Final: list results
echo; echo "Resulting .gguf files in $DST_DIR:"
ls -lh *.gguf 2>/dev/null || echo "No .gguf files found."

# Create registry.json pointing to first found model
MODEL="$(ls -1 *.gguf 2>/dev/null | head -n1 || true)"
if [ -n "$MODEL" ]; then
  cat > registry.json <<JSON
{
  "model": "$MODEL",
  "path": "$DST_DIR/$MODEL",
  "type": "fast_deepseek_coder",
  "installed_at": "$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
}
JSON
  echo "Created registry.json -> $DST_DIR/registry.json"
else
  echo
  echo "Модель не найдена автоматически."
  echo "Если скрипт не скачал файл, зайди на страницу:"
  echo "https://huggingface.co/${REPO}"
  echo "и скачай вручную в $DST_DIR, затем запусти: ls -lh $DST_DIR/*.gguf"
fi

echo "Done."

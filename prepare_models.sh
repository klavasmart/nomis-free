#!/usr/bin/env bash
set -euo pipefail
ROOT=~/nomis_project
mkdir -p "$ROOT/models/fast_model" "$ROOT/models/heavy_model"
# создать реестр
cat > "$ROOT/models/fast_model/registry.json" <<JSON
{
  "models": [
    {"name": "deepseek-coder-1.3b-instruct.Q4_K_S", "path": "deepseek-coder-1.3b-instruct.Q4_K_S.gguf", "notes": "placeholder"}
  ],
  "active": "deepseek-coder-1.3b-instruct.Q4_K_S"
}
JSON

# placeholder файлов (не реальные модели)
touch "$ROOT/models/fast_model/deepseek-coder-1.3b-instruct.Q4_K_S.gguf"
ln -sf "$ROOT/models/fast_model/deepseek-coder-1.3b-instruct.Q4_K_S.gguf" "$ROOT/models/fast_model/active_fast_model.gguf" || true

# heavy model placeholder
touch "$ROOT/models/heavy_model/model.gguf"
ln -sf "$ROOT/models/heavy_model/model.gguf" "$ROOT/models/heavy_model/active_heavy_model.gguf" || true

echo "Models placeholders created. Если у тебя реальные модели — положи их в models/* и обнови registry.json"

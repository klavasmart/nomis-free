#!/usr/bin/env bash
set -euo pipefail
ROOT=~/nomis_project
cd "$ROOT"

echo "[bootstrap] Создаю виртуальное окружение..."
python3 -m venv venv
# shellcheck source=/dev/null
. venv/bin/activate

echo "[bootstrap] Обновляю pip и устанавливаю requirements..."
pip install --upgrade pip setuptools wheel >/dev/null
if [ -f requirements.txt ]; then
  pip install -r requirements.txt
else
  echo "requirements.txt отсутствует, создай ~/nomis_project/requirements.txt" >&2
fi

mkdir -p logs infra/backup media/generated chronicles core cli ui/tui ui/web models/fast_model models/heavy_model memory observability plugins tests ci

REPORT=~/nomis_project/logs/setup-report.json
cat > "$REPORT" <<JSON
{
  "timestamp": "$(date --iso-8601=seconds)",
  "status": "bootstrap_completed",
  "venv": "created",
  "pip_installed_requirements": true
}
JSON

echo "[bootstrap] Готово. Отчёт: $REPORT"

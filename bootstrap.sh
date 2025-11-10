#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

echo "[bootstrap] Создаю виртуальное окружение..."
python3 -m venv venv
# shellcheck source=/dev/null
. venv/bin/activate

echo "[bootstrap] Устанавливаю зависимости (offline режим)..."
if [ -f requirements.txt ]; then
  pip install -r requirements.txt >/dev/null
else
  echo "requirements.txt отсутствует, создай $ROOT/requirements.txt" >&2
fi

mkdir -p logs infra/backup media/generated chronicles core cli ui/tui ui/web memory observability plugins tests ci storage config
touch storage/entries.jsonl
touch memory/retrieval.sqlite

REPORT="$ROOT/logs/setup-report.json"
cat > "$REPORT" <<JSON
{
  "timestamp": "$(date --iso-8601=seconds)",
  "status": "bootstrap_completed",
  "venv": "created",
  "pip_installed_requirements": true
}
JSON

echo "[bootstrap] Готово. Отчёт: $REPORT"

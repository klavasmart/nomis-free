#!/usr/bin/env bash
set -euo pipefail
if [[ $# -lt 1 ]]; then
  echo "usage: $0 <MODEL_ID> [BASE_URL]"
  echo "ex:   $0 deepseek-v3 http://127.0.0.1:8010/v1"
  exit 1
fi

MODEL_ID="$1"
BASE_URL="${2:-}"

# 1) Обновим config/service_config.yaml (service.model_name и, если дан, service.llm_url)
python3 - <<PY
import os, yaml, pathlib
cfg = pathlib.Path("config/service_config.yaml")
data = yaml.safe_load(cfg.read_text(encoding="utf-8")) or {}
svc  = dict(data.get("service") or {})
svc["model_name"] = os.environ["MODEL_ID"]
base = os.environ.get("BASE_URL") or ""
if base:
    base = base.rstrip("/")
    if not base.endswith("/v1"):
        base += "/v1"
    svc["llm_url"] = base
data["service"] = svc
cfg.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
print("[ok] service_config.yaml ->", {"llm_url": svc.get("llm_url"), "model_name": svc.get("model_name")})
PY
# 2) Переключим дефолтную модель во всех ask_*.sh (ENV NOMIS_MODEL по-прежнему имеет приоритет)
shopt -s nullglob
for f in ./ask_nomis*.sh; do
  if grep -q 'NOMIS_MODEL:-' "$f"; then
    sed -i -E "s/(NOMIS_MODEL:-)[^}]+/\\1${MODEL_ID}/g" "$f"
    echo "[ok] $f -> default model ${MODEL_ID}"
  fi
done
shopt -u nullglob

# 3) Перезапуск веб-сервиса Nomis
if systemctl is-enabled --quiet nomis-web 2>/dev/null; then
  systemctl restart nomis-web
  echo "[ok] nomis-web restarted"
else
  echo "[i] nomis-web не под systemd или выключен — перезапусти свой процесс вручную, если нужно."
fi

# 4) Короткие проверки
echo "---- /core/status (llm)"
curl -fsS http://127.0.0.1:8090/core/status | jq .llm || true
echo "---- /v1/models (список на LLM-сервере)"
curl -fsS "${BASE_URL:-http://127.0.0.1:8010/v1}"/models | jq '.data[].id' || true

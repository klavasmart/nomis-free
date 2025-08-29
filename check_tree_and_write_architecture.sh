#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="/root/nomis_project"
OUTPUT_MD="$BASE_DIR/ARCHITECTURE_REAL_DETAILED.md"
OUTPUT_CSV="$BASE_DIR/required_files_check.csv"

# список ожидаемых путей (без псевдографики)
EXPECTED_PATHS=(
  "README.md"
  "Makefile"
  "setup.sh"
  "env-check.sh"
  "bootstrap.sh"
  "prepare_models.sh"
  "post_install.sh"
  "config/bootstrap.yaml"
  "config/service_config.yaml"
  "config/thresholds.yaml"
  "logs/env_check.json"
  "logs/setup-report.json"
  "core/persona.yaml"
  "core/persona.schema.json"
  "core/persona_meta.json"
  "core/integrity_check.py"
  "core/reflection.py"
  "core/response_scheduler.py"
  "core/deepecho.py"
  "core/emotion_classifier.py"
  "core/self_training.py"
  "core/self_audit.py"
  "core/memory_maintainer.py"
  "memory/entries.jsonl"
  "memory/retrieval.sqlite"
  "memory/retrieval_index.faiss"
  "memory/macro_summaries.json"
  "models/fast_model"
  "models/heavy_model"
  "models/lora"
  "cli/nomisctl"
  "ui/tui_dashboard.py"
  "interfaces/adapter_telegram.py"
  "interfaces/adapter_webhook.py"
  "interfaces/adapter_voice.py"
  "infra/watchdog.py"
  "infra/supervisord.conf"
  "infra/health_aggregator.py"
  "media/manifest.json"
  "media/generator/media_generator.py"
  "tests/unit"
  "ci/local_runner.sh"
  "tools/lora_ab_test.py"
  "tools/load_test.py"
  "tools/reindex_embeddings.py"
  "chronicles/audit_log.md"
  "observability/metrics_exporter.py"
  "observability/structured_logging.py"
  "governance/roles.yaml"
  "governance/approvals_api.py"
  "governance/audit_review_ui.py"
  "security/backups_keys.json"
  "security/threat_model.md"
  "plugins/plugin_spec.yaml"
  "plugins/sample_plugin.py"
  "docs/ARCHITECTURE.md"
  "docs/ROADMAP.md"
  "docs/OPERATIONS.md"
  "docs/API.md"
  "translation_engine/config.json"
  "translation_engine/requirements.txt"
  "translation_engine/db/nomis_translation.sqlite"
  "translation_engine/src/asr.py"
  "translation_engine/src/embeddings.py"
  "translation_engine/src/faiss_index.py"
  "translation_engine/src/translate.py"
  "translation_engine/src/postedit_llm.py"
  "translation_engine/src/semantic_check.py"
  "translation_engine/src/tts.py"
  "translation_engine/src/api.py"
  "translation_engine/src/telegram_bot.py"
  "translation_engine/src/self_train_loop.py"
  "translation_engine/src/train_lora.py"
  "translation_engine/src/utils.py"
)

echo "path,status" > "$OUTPUT_CSV"

for item in "${EXPECTED_PATHS[@]}"; do
  if [ -e "$BASE_DIR/$item" ]; then
    echo "$item,OK" >> "$OUTPUT_CSV"
  else
    echo "$item,MISSING" >> "$OUTPUT_CSV"
  fi
done

# перезаписываем Markdown-документ
{
  echo "# Real Architecture (Detailed Check)"
  echo
  echo "Сгенерировано: $(date)"
  echo
  echo '```'
  tree "$BASE_DIR" -a -I ".git|__pycache__"
  echo '```'
  echo
  echo "CSV отчёт: $OUTPUT_CSV"
} > "$OUTPUT_MD"

echo "✅ Проверка завершена."
echo "📄 Markdown: $OUTPUT_MD"
echo "📊 CSV: $OUTPUT_CSV"

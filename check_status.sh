#!/bin/bash

OUTPUT="/root/nomis_project/current_status_real.csv"
echo "имя,путь,статус" > "$OUTPUT"

FILES=(
"README.md"
"bootstrap.sh"
"env-check.sh"
"setup.sh"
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
"cli/nomisctl"
"cli/commands/.gitkeep"
"ui/tui_dashboard.py"
"ui/web/.gitkeep"
"interfaces/adapter_telegram.py"
"interfaces/adapter_webhook.py"
"interfaces/adapter_voice.py"
"infra/watchdog.py"
"infra/supervisord.conf"
"infra/backup/.gitkeep"
"infra/health_aggregator.py"
"media/generated/.gitkeep"
"media/manifest.json"
"media/generator/media_generator.py"
"tests/unit/.gitkeep"
"tests/integration/.gitkeep"
"tests/e2e/.gitkeep"
"tests/fixtures/.gitkeep"
"ci/github_actions_templates/.gitkeep"
"ci/local_runner.sh"
"tools/lora_ab_test.py"
"tools/load_test.py"
"tools/reindex_embeddings.py"
"chronicles/audit_log.md"
"chronicles/persona_history/.gitkeep"
"chronicles/self_training_reports/.gitkeep"
"observability/metrics_exporter.py"
"observability/structured_logging.py"
"observability/grafana/.gitkeep"
"governance/roles.yaml"
"governance/approvals_api.py"
"governance/audit_review_ui.py"
"security/backups_keys.json"
"security/keyring/.gitkeep"
"security/threat_model.md"
"plugins/plugin_spec.yaml"
"plugins/sample_plugin.py"
"docs/ARCHITECTURE.md"
"docs/ROADMAP.md"
"docs/OPERATIONS.md"
"docs/API.md"
"trading/data_ingest.py"
"trading/feature_engine.py"
"trading/ml_models.py"
"trading/backtesting.py"
"trading/execution.py"
"trading/portfolio_manager.py"
"memory/trading_entries.jsonl"
"memory/trading_index.faiss"
"models/trading_ml/.gitkeep"
"models/trading_dl/.gitkeep"
"translation_engine/config.json"
"translation_engine/db/nomis_translation.sqlite"
"translation_engine/requirements.txt"
"translation_engine/models_cache/.gitkeep"
"translation_engine/uploads/.gitkeep"
"translation_engine/audio/.gitkeep"
"translation_engine/training_pool/.gitkeep"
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

check_yaml() {
    python3 -c "import yaml, sys; yaml.safe_load(open('$1'))" >/dev/null 2>&1
    return $?
}

check_json() {
    python3 -c "import json; json.load(open('$1'))" >/dev/null 2>&1
    return $?
}

for FILE in "${FILES[@]}"; do
    FULL_PATH="/root/nomis_project/$FILE"
    STATUS="не найден"

    if [ -e "$FULL_PATH" ]; then
        case "$FULL_PATH" in
            *.py)
                python3 -m py_compile "$FULL_PATH" >/dev/null 2>&1
                STATUS=$([ $? -eq 0 ] && echo "рабочий" || echo "нерабочий")
                ;;
            *.sh)
                bash -n "$FULL_PATH" >/dev/null 2>&1
                STATUS=$([ $? -eq 0 ] && echo "рабочий" || echo "нерабочий")
                ;;
            *.yaml|*.yml)
                check_yaml "$FULL_PATH"
                STATUS=$([ $? -eq 0 ] && echo "рабочий" || echo "нерабочий")
                ;;
            *.json)
                check_json "$FULL_PATH"
                STATUS=$([ $? -eq 0 ] && echo "рабочий" || echo "нерабочий")
                ;;
            *.faiss|*.sqlite)
                STATUS="рабочий"
                ;;
            *)
                STATUS="рабочий"
                ;;
        esac
    fi

    echo "$(basename "$FILE"),$FULL_PATH,$STATUS" >> "$OUTPUT"
done

echo "Глубокая проверка завершена. CSV обновлён: $OUTPUT"

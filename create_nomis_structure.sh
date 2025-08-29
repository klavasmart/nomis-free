#!/bin/bash

BASE_DIR=~/nomis_project

echo "Создаём полную структуру Nomis / Naura в $BASE_DIR ..."

# --------------------------
# Создаём каталоги
# --------------------------
mkdir -p $BASE_DIR/{config,logs,core,memory/migrations,models/fast_model,models/heavy_model,models/lora,cli/commands,ui,interfaces,infra/backup,media/generated,tests/unit,tests/integration,tests/e2e,tests/fixtures,ci/github_actions_templates,tools,chronicles/persona_history,chronicles/self_training_reports,observability/grafana,governance,security/keyring,plugins,docs,translation_engine/{models_cache,uploads,audio,training_pool,src,db}}

# --------------------------
# Создаём файлы-заглушки
# --------------------------
touch $BASE_DIR/README.md
touch $BASE_DIR/Makefile
touch $BASE_DIR/setup.sh
touch $BASE_DIR/env-check.sh
touch $BASE_DIR/bootstrap.sh
touch $BASE_DIR/prepare_models.sh
touch $BASE_DIR/post_install.sh

touch $BASE_DIR/config/bootstrap.yaml
touch $BASE_DIR/config/service_config.yaml
touch $BASE_DIR/config/thresholds.yaml

touch $BASE_DIR/logs/env_check.json
touch $BASE_DIR/logs/setup-report.json

# core
for file in persona.yaml persona.schema.json persona_meta.json integrity_check.py reflection.py response_scheduler.py deepecho.py emotion_classifier.py self_training.py self_audit.py memory_maintainer.py
do
    touch $BASE_DIR/core/$file
done

# memory
touch $BASE_DIR/memory/entries.jsonl
touch $BASE_DIR/memory/retrieval.sqlite
touch $BASE_DIR/memory/retrieval_index.faiss
touch $BASE_DIR/memory/macro_summaries.json

# models/lora
mkdir -p $BASE_DIR/models/lora/candidate_YYYYMMDD_x
touch $BASE_DIR/models/lora/candidate_YYYYMMDD_x/metadata.json
touch $BASE_DIR/models/lora/candidate_YYYYMMDD_x/weights.pt
touch $BASE_DIR/models/lora/registry.json

# ui
touch $BASE_DIR/ui/tui_dashboard.py

# interfaces
touch $BASE_DIR/interfaces/adapter_telegram.py
touch $BASE_DIR/interfaces/adapter_webhook.py
touch $BASE_DIR/interfaces/adapter_voice.py

# infra
touch $BASE_DIR/infra/watchdog.py
touch $BASE_DIR/infra/supervisord.conf
touch $BASE_DIR/infra/health_aggregator.py

# media
touch $BASE_DIR/media/manifest.json
touch $BASE_DIR/media/generator/media_generator.py

# tests
touch $BASE_DIR/tests/unit/.gitkeep
touch $BASE_DIR/tests/integration/.gitkeep
touch $BASE_DIR/tests/e2e/.gitkeep
touch $BASE_DIR/tests/fixtures/.gitkeep

# ci
touch $BASE_DIR/ci/local_runner.sh

# tools
touch $BASE_DIR/tools/lora_ab_test.py
touch $BASE_DIR/tools/load_test.py
touch $BASE_DIR/tools/reindex_embeddings.py

# chronicles
touch $BASE_DIR/chronicles/audit_log.md

# observability
touch $BASE_DIR/observability/metrics_exporter.py
touch $BASE_DIR/observability/structured_logging.py

# governance
touch $BASE_DIR/governance/roles.yaml
touch $BASE_DIR/governance/approvals_api.py
touch $BASE_DIR/governance/audit_review_ui.py

# security
touch $BASE_DIR/security/backups_keys.json
touch $BASE_DIR/security/threat_model.md

# plugins
touch $BASE_DIR/plugins/sample_plugin.py
touch $BASE_DIR/plugins/plugin_spec.yaml

# docs
touch $BASE_DIR/docs/ARCHITECTURE.md
touch $BASE_DIR/docs/ROADMAP.md
touch $BASE_DIR/docs/OPERATIONS.md
touch $BASE_DIR/docs/API.md

# translation_engine
touch $BASE_DIR/translation_engine/db/nomis_translation.sqlite
touch $BASE_DIR/translation_engine/config.json
touch $BASE_DIR/translation_engine/requirements.txt

# translation_engine/src
for file in asr.py embeddings.py faiss_index.py translate.py postedit_llm.py semantic_check.py tts.py api.py telegram_bot.py self_train_loop.py train_lora.py utils.py
do
    touch $BASE_DIR/translation_engine/src/$file
done

echo "Структура Nomis / Naura создана успешно!"

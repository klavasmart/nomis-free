#!/bin/bash
# bootstrap_check_and_create.sh
# Usage: ./bootstrap_check_and_create.sh /path/to/nomis_project

set -e

PROJECT_ROOT="$1"

if [ -z "$PROJECT_ROOT" ]; then
  echo "Usage: $0 /path/to/nomis_project"
  exit 1
fi

echo "Project root: $PROJECT_ROOT"

# List of directories
DIRS=(
  "config"
  "logs"
  "core"
  "memory"
  "memory/migrations"
  "models/fast_model"
  "models/heavy_model"
  "models/lora"
  "models/lora/sample_candidate_YYYYMMDD"
  "cli"
  "cli/commands"
  "ui"
  "ui/web"
  "interfaces"
  "infra"
  "infra/backup"
  "media"
  "media/generated"
  "media/generator"
  "tests/e2e"
  "tests/fixtures"
  "ci/github_actions_templates"
  "chronicles"
  "chronicles/persona_history"
  "chronicles/self_training_reports"
  "observability"
  "observability/grafana"
  "governance"
  "security"
  "security/keyring"
  "plugins"
  "docs"
  "translation_engine/models_cache"
  "translation_engine/uploads"
  "translation_engine/audio"
  "translation_engine/training_pool"
  "translation_engine/src"
)

# List of files
FILES=(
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
  "models/lora/sample_candidate_YYYYMMDD/metadata.json"
  "models/lora/registry.json"
  "cli/nomisctl"
  "cli/commands/talk.py"
  "cli/commands/respond.py"
  "cli/commands/think.py"
  "cli/commands/reflect.py"
  "ui/tui_dashboard.py"
  "interfaces/adapter_telegram.py"
  "interfaces/adapter_webhook.py"
  "interfaces/adapter_voice.py"
  "infra/watchdog.py"
  "infra/supervisord.conf"
  "infra/backup/backup.sh"
  "infra/backup/retention_policy.py"
  "infra/health_aggregator.py"
  "media/manifest.json"
  "media/generator/media_generator.py"
  "tests/fixtures/golden_prompts.json"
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
  "plugins/sample_plugin.py"
  "plugins/plugin_spec.yaml"
  "docs/ARCHITECTURE.md"
  "docs/ROADMAP.md"
  "docs/OPERATIONS.md"
  "docs/API.md"
  "translation_engine/db/nomis_translation.sqlite"
  "translation_engine/config.json"
)

echo "==== Checking and creating directories ===="
for dir in "${DIRS[@]}"; do
  TARGET="$PROJECT_ROOT/$dir"
  if [ ! -d "$TARGET" ]; then
    mkdir -p "$TARGET" && echo "created dir: $TARGET" || echo "⚠️ Cannot create dir $TARGET, please download Claudia"
  else
    echo "exists: $TARGET"
  fi
done

echo "==== Checking and creating files ===="
for file in "${FILES[@]}"; do
  TARGET="$PROJECT_ROOT/$file"
  if [ ! -f "$TARGET" ]; then
    touch "$TARGET" && echo "created file: $TARGET" || echo "⚠️ Cannot create file $TARGET, please download Claudia"
  else
    echo "exists: $TARGET"
  fi
done

echo "==== Bootstrap check complete ===="


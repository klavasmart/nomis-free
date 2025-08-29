#!/usr/bin/env bash
# find_project_paths.sh
# Собирает абсолютные пути всех файлов/директорий проекта Nomis / Naura и выводит их

PROJECT_ROOT="$(pwd)"

FILES=(
"./README.md"
"./Makefile"
"./setup.sh"
"./env-check.sh"
"./bootstrap.sh"
"./prepare_models.sh"
"./post_install.sh"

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
"memory/migrations/"

"models/fast_model/"
"models/heavy_model/"
"models/lora/"
"models/lora/sample_candidate_20250828/metadata.json"
"models/lora/registry.json"

"cli/nomisctl"
"cli/commands/talk.py"
"cli/commands/respond.py"
"cli/commands/think.py"
"cli/commands/reflect.py"

"ui/tui_dashboard.py"
"ui/web/"

"interfaces/adapter_telegram.py"
"interfaces/adapter_webhook.py"
"interfaces/adapter_voice.py"

"infra/watchdog.py"
"infra/supervisord.conf"
"infra/systemd/"       # добавлено
"infra/backup/backup.sh"
"infra/backup/retention_policy.py"
"infra/health_aggregator.py"

"media/generated/"
"media/manifest.json"
"media/generator/media_generator.py"

"tests/unit/"
"tests/integration/"
"tests/e2e/"
"tests/fixtures/golden_prompts.json"

"ci/github_actions_templates/"
"ci/local_runner.sh"

"tools/lora_ab_test.py"
"tools/load_test.py"
"tools/reindex_embeddings.py"

"chronicles/persona_history/"
"chronicles/audit_log.md"
"chronicles/self_training_reports/"

"observability/metrics_exporter.py"
"observability/structured_logging.py"
"observability/grafana/"

"governance/roles.yaml"
"governance/approvals_api.py"
"governance/audit_review_ui.py"

"security/keyring/"
"security/backups_keys.json"
"security/threat_model.md"

"plugins/sample_plugin.py"
"plugins/plugin_spec.yaml"

"docs/ARCHITECTURE.md"
"docs/ROADMAP.md"
"docs/OPERATIONS.md"
"docs/API.md"
)

echo "Absolute paths for Nomis / Naura project files:"
for f in "${FILES[@]}"; do
    if [ -e "$PROJECT_ROOT/$f" ]; then
        realpath "$PROJECT_ROOT/$f"
    else
        echo "$PROJECT_ROOT/$f  # NOT FOUND"
    fi
done

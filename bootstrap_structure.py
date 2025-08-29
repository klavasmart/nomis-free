#!/usr/bin/env python3
import os
import json
import sqlite3

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

PROJECT_STRUCTURE = {
    "README.md": "# Nomis Project\n",
    "Makefile": "",
    "setup.sh": "#!/usr/bin/env bash\n",
    "env-check.sh": "#!/usr/bin/env bash\n",
    "bootstrap.sh": "#!/usr/bin/env bash\n",
    "prepare_models.sh": "#!/usr/bin/env bash\n",
    "post_install.sh": "#!/usr/bin/env bash\n",
    "config": {
        "bootstrap.yaml": "profile: full\n",
        "service_config.yaml": "{}\n",
        "thresholds.yaml": "{}\n",
    },
    "logs": {
        "env_check.json": "{}\n",
        "setup-report.json": "{}\n"
    },
    "core": {
        "persona.yaml": "{}\n",
        "persona.schema.json": "{}\n",
        "persona_meta.json": "{}\n",
        "integrity_check.py": "",
        "reflection.py": "",
        "response_scheduler.py": "",
        "deepecho.py": "",
        "emotion_classifier.py": "",
        "self_training.py": "",
        "self_audit.py": "",
        "memory_maintainer.py": ""
    },
    "memory": {
        "entries.jsonl": "",
        "retrieval.sqlite": "",
        "retrieval_index.faiss": "",
        "macro_summaries.json": "[]\n",
        "migrations": {}
    },
    "models": {
        "fast_model": {},
        "heavy_model": {},
        "lora": {
            "candidate_YYYYMMDD_x": {
                "metadata.json": "{}\n",
                "weights.pt": ""
            },
            "registry.json": "{}\n"
        }
    },
    "cli": {
        "nomisctl": "#!/usr/bin/env bash\n",
        "commands": {
            "talk.py": "",
            "respond.py": "",
            "think.py": "",
            "reflect.py": ""
        }
    },
    "ui": {"tui_dashboard.py": ""},
    "interfaces": {
        "adapter_telegram.py": "",
        "adapter_webhook.py": "",
        "adapter_voice.py": ""
    },
    "infra": {
        "watchdog.py": "",
        "supervisord.conf": "",
        "backup": {},
        "health_aggregator.py": ""
    },
    "media": {
        "generated": {},
        "manifest.json": "{}\n",
        "generator": {"media_generator.py": ""}
    },
    "tests": {
        "unit": {},
        "integration": {},
        "e2e": {},
        "fixtures": {}
    },
    "ci": {
        "github_actions_templates": {},
        "local_runner.sh": "#!/usr/bin/env bash\n"
    },
    "tools": {
        "lora_ab_test.py": "",
        "load_test.py": "",
        "reindex_embeddings.py": ""
    },
    "chronicles": {
        "persona_history": {},
        "audit_log.md": "# Audit Log\n",
        "self_training_reports": {}
    },
    "observability": {
        "metrics_exporter.py": "",
        "structured_logging.py": "",
        "grafana": {}
    },
    "governance": {
        "roles.yaml": "{}\n",
        "approvals_api.py": "",
        "audit_review_ui.py": ""
    },
    "security": {
        "keyring": {},
        "backups_keys.json": "{}\n",
        "threat_model.md": "# Threat Model\n"
    },
    "plugins": {
        "sample_plugin.py": "",
        "plugin_spec.yaml": "{}\n"
    },
    "docs": {
        "ARCHITECTURE.md": "# Architecture\n",
        "ROADMAP.md": "# Roadmap\n",
        "OPERATIONS.md": "# Operations\n",
        "API.md": "# API\n"
    },
    "translation_engine": {
        "models_cache": {},
        "uploads": {},
        "audio": {},
        "training_pool": {},
        "db": {"nomis_translation.sqlite": ""},
        "src": {
            "asr.py": "",
            "embeddings.py": "",
            "faiss_index.py": "",
            "translate.py": "",
            "postedit_llm.py": "",
            "semantic_check.py": "",
            "tts.py": "",
            "api.py": "",
            "telegram_bot.py": "",
            "self_train_loop.py": "",
            "train_lora.py": "",
            "utils.py": ""
        },
        "config.json": "{}\n",
        "requirements.txt": ""
    }
}

created_files = []

PYTHON_TEMPLATE = '''"""Module {module_name}"""
def main():
    pass

if __name__ == "__main__":
    main()
'''

def create_structure(base_path, structure):
    for name, content in structure.items():
        path = os.path.join(base_path, name)
        if isinstance(content, dict):
            os.makedirs(path, exist_ok=True)
            create_structure(path, content)
        else:
            if not os.path.exists(path):
                if name.endswith(".sqlite"):
                    conn = sqlite3.connect(path)
                    conn.close()
                elif name.endswith(".faiss"):
                    with open(path, "wb") as f:
                        f.write(b"")
                elif name.endswith(".py") and content == "":
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(PYTHON_TEMPLATE.format(module_name=name))
                else:
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(content)
                created_files.append(path)

if __name__ == "__main__":
    create_structure(BASE_DIR, PROJECT_STRUCTURE)
    print(f"[INFO] Создано {len(created_files)} файлов/директорий:")
    for f in created_files:
        print(f"  {f}")


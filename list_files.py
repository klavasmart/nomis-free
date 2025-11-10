#!/usr/bin/env python3
import json
import os

BASE_DIR = "/root/nomis_project"
REPORT_FILE = os.path.join(BASE_DIR, "file_status_report.json")
OUTPUT_FILE = os.path.join(BASE_DIR, "file_structure_interactions.txt")

with open(REPORT_FILE) as f:
    report = json.load(f)

# Логические блоки экосистемы
LOGICAL_BLOCKS = {
    "Root": [
        "README.md",
        "Makefile",
        "setup.sh",
        "bootstrap.sh",
        "prepare_models.sh",
        "post_install.sh",
        "env-check.sh",
    ],
    "Configuration": [
        "config/",
        "core/persona.yaml",
        "core/persona.schema.json",
        "core/persona_meta.json",
        "translation_engine/config.json",
    ],
    "Core": ["core/"],
    "Memory": ["memory/"],
    "Models": ["models/"],
    "CLI & UI": ["cli/", "ui/"],
    "Interfaces": ["interfaces/"],
    "Infrastructure": ["infra/"],
    "Media": ["media/"],
    "Tests & Tools": ["tests/", "tools/"],
    "Translation Engine": ["translation_engine/"],
    "Logs & Chronicles": ["logs/", "chronicles/"],
}

# Взаимодействия (можно расширять)
INTERACTIONS = {
    "core/reflection.py": ["core/self_training.py", "core/memory_maintainer.py"],
    "core/self_training.py": [
        "core/memory_maintainer.py",
        "translation_engine/src/self_train_loop.py",
    ],
    "core/memory_maintainer.py": ["memory/retrieval.sqlite", "memory/retrieval_index.faiss"],
    "translation_engine/src/api.py": [
        "translation_engine/db/nomis_translation.sqlite",
        "translation_engine/src/translate.py",
    ],
    "interfaces/adapter_telegram.py": ["core/response_scheduler.py"],
    "interfaces/adapter_webhook.py": ["core/response_scheduler.py"],
    "interfaces/adapter_voice.py": ["core/response_scheduler.py"],
    "ui/tui_dashboard.py": ["core/reflection.py", "core/response_scheduler.py"],
}


def get_block(path):
    for block, prefixes in LOGICAL_BLOCKS.items():
        for p in prefixes:
            if path.startswith(os.path.join(BASE_DIR, p)) or path.endswith(p):
                return block
    return "Others"


with open(OUTPUT_FILE, "w") as f:
    f.write("=== Nomis / Naura Ecosystem Structure & Interactions ===\n\n")

    for block in LOGICAL_BLOCKS.keys():
        f.write(f"--- {block.upper()} ---\n")
        for path, info in sorted(report.items()):
            if get_block(path) != block:
                continue
            f.write(f"{path}\n")
            f.write(f"    Comment: {info.get('comment', '')}\n")
            f.write(f"    Status: {info.get('status', '')}\n")
            short_path = os.path.relpath(path, BASE_DIR)
            if short_path in INTERACTIONS:
                f.write("    Interacts with:\n")
                for dep in INTERACTIONS[short_path]:
                    f.write(f"        - {dep}\n")
            f.write("\n")
    f.write("=== End of Ecosystem Report ===\n")

print(f"[INFO] Ecosystem structure and interactions saved to {OUTPUT_FILE}")

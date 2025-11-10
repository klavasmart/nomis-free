#!/usr/bin/env python3
import os
import sqlite3

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Шаблоны для файлов
PYTHON_TEMPLATE = '''# Block: {block_name} | Type: py | Path: {relative_path}
"""Module {module_name}"""
def main():
    pass

if __name__ == "__main__":
    main()
'''

TEXT_TEMPLATE = """# Block: {block_name} | Type: {file_type} | Path: {relative_path}
{content}
"""

# Проектная структура: (содержимое, блок)
PROJECT_STRUCTURE = {
    "README.md": ("# Nomis Project\n", "root"),
    "Makefile": ("", "root"),
    "setup.sh": ("#!/usr/bin/env bash\n", "root"),
    "env-check.sh": ("#!/usr/bin/env bash\n", "root"),
    "bootstrap.sh": ("#!/usr/bin/env bash\n", "root"),
    "prepare_models.sh": ("#!/usr/bin/env bash\n", "root"),
    "post_install.sh": ("#!/usr/bin/env bash\n", "root"),
    "config": (
        {
            "bootstrap.yaml": ("profile: full\n", "config"),
            "service_config.yaml": ("{}\n", "config"),
            "thresholds.yaml": ("{}\n", "config"),
        },
        "config",
    ),
    "logs": ({"env_check.json": ("{}\n", "logs"), "setup-report.json": ("{}\n", "logs")}, "logs"),
    "core": (
        {
            "persona.yaml": ("{}\n", "core"),
            "persona.schema.json": ("{}\n", "core"),
            "persona_meta.json": ("{}\n", "core"),
            "integrity_check.py": ("", "core"),
            "reflection.py": ("", "core"),
            "response_scheduler.py": ("", "core"),
            "deepecho.py": ("", "core"),
            "emotion_classifier.py": ("", "core"),
            "self_training.py": ("", "core"),
            "self_audit.py": ("", "core"),
            "memory_maintainer.py": ("", "core"),
        },
        "core",
    ),
    "tools": (
        {
            "lora_ab_test.py": ("", "tools"),
            "load_test.py": ("", "tools"),
            "reindex_embeddings.py": ("", "tools"),
        },
        "tools",
    ),
    "infra": (
        {
            "watchdog.py": ("", "infra"),
            "supervisord.conf": ("", "infra"),
            "backup": ({}, "infra"),
            "health_aggregator.py": ("", "infra"),
        },
        "infra",
    ),
    "chronicles": (
        {
            "persona_history": {},
            "audit_log.md": ("# Audit Log\n", "chronicles"),
            "self_training_reports": {},
        },
        "chronicles",
    ),
    "media": (
        {
            "generated": {},
            "manifest.json": ("{}\n", "media"),
            "generator": {"media_generator.py": ("", "media/generator")},
        },
        "media",
    ),
    "translation_engine": (
        {
            "models_cache": ({}, "translation_engine/models_cache"),
            "uploads": ({}, "translation_engine/uploads"),
            "audio": ({}, "translation_engine/audio"),
            "training_pool": ({}, "translation_engine/training_pool"),
            "db": (
                {"nomis_translation.sqlite": ("", "translation_engine/db")},
                "translation_engine/db",
            ),
            "src": (
                {
                    "asr.py": ("", "translation_engine/src"),
                    "embeddings.py": ("", "translation_engine/src"),
                    "faiss_index.py": ("", "translation_engine/src"),
                    "translate.py": ("", "translation_engine/src"),
                    "postedit_llm.py": ("", "translation_engine/src"),
                    "semantic_check.py": ("", "translation_engine/src"),
                    "tts.py": ("", "translation_engine/src"),
                    "api.py": ("", "translation_engine/src"),
                    "telegram_bot.py": ("", "translation_engine/src"),
                    "self_train_loop.py": ("", "translation_engine/src"),
                    "train_lora.py": ("", "translation_engine/src"),
                    "utils.py": ("", "translation_engine/src"),
                },
                "translation_engine/src",
            ),
            "config.json": ("{}\n", "translation_engine"),
            "requirements.txt": ("", "translation_engine"),
        },
        "translation_engine",
    ),
}

created_files = []


def create_structure(base_path, structure, parent_block="root", parent_path=""):
    for name, content in structure.items():
        relative_path = os.path.join(parent_path, name)
        path = os.path.join(base_path, name)

        if isinstance(content, tuple) and isinstance(content[0], dict):
            # папка
            os.makedirs(path, exist_ok=True)
            create_structure(
                path, content[0], parent_block=content[1], parent_path=relative_path)
        elif isinstance(content, tuple):
            file_content, block_name = content
            if not os.path.exists(path):
                ext = os.path.splitext(name)[1][1:] or "txt"
                if name.endswith(".sqlite"):
                    sqlite3.connect(path).close()
                elif name.endswith(".faiss"):
                    with open(path, "wb") as f:
                        f.write(b"")
                elif name.endswith(".py") and file_content == "":
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(
                            PYTHON_TEMPLATE.format(
                                module_name=name, block_name=block_name, relative_path=relative_path
                            )
                        )
                else:
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(
                            TEXT_TEMPLATE.format(
                                block_name=block_name,
                                file_type=ext,
                                relative_path=relative_path,
                                content=file_content,
                            )
                        )
                created_files.append(path)
        elif isinstance(content, dict):
            os.makedirs(path, exist_ok=True)
            create_structure(
                path, content, parent_block=parent_block, parent_path=relative_path)
        else:
            ext = os.path.splitext(name)[1][1:] or "txt"
            if not os.path.exists(path):
                with open(path, "w", encoding="utf-8") as f:
                    f.write(
                        TEXT_TEMPLATE.format(
                            block_name=parent_block,
                            file_type=ext,
                            relative_path=relative_path,
                            content=content,
                        )
                    )
                created_files.append(path)


if __name__ == "__main__":
    create_structure(BASE_DIR, PROJECT_STRUCTURE)
    print(f"[INFO] Создано {len(created_files)} файлов/директорий:")
    for f in created_files:
        print(f"  {f}")

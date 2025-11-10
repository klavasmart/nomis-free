#!/usr/bin/env python3
# check_structure.py
# Скрипт проверки структуры проекта Nomis

import os

# Базовая директория проекта
BASE_DIR = os.path.expanduser("~/nomis_project")

# Структура проекта
structure = {
    "core": ["persona.txt", "orchestrator.py", "memory_proxy.py", "reflection.py"],
    "models": ["fast_model", "heavy_model"],
    "memory": ["short_term.json", "macro_summaries.json", "retrieval_index.faiss", "continuum"],
    "lora": ["adapters", "train_lora.py", "config.json"],
    "cli": [
        "nomisctl",
        "commands/talk.py",
        "commands/reflect.py",
        "commands/train.py",
        "commands/recall.py",
    ],
    "config": ["supervisord.conf", "settings.json", "paths.env"],
    "tests": ["test_memory.py", "test_fastpath.py", "test_heavypath.py", "test_integration.py"],
}


def check_path(path):
    return os.path.exists(path)


def main():
    print(f"Проверка структуры проекта Nomis в {BASE_DIR}:\n")
    all_ok = True
    for folder, items in structure.items():
        folder_path = os.path.join(BASE_DIR, folder)
        if not check_path(folder_path):
            print(f"❌ Папка отсутствует: {folder_path}")
            all_ok = False
            continue
        print(f"✅ Папка найдена: {folder_path}")
        for item in items:
            item_path = os.path.join(folder_path, item)
            if not check_path(item_path):
                print(f"  ❌ Отсутствует: {item_path}")
                all_ok = False
            else:
                print(f"  ✅ Найдено: {item_path}")

    if all_ok:
        print("\n🎯 Все ключевые компоненты проекта присутствуют.")
    else:
        print("\n⚠️ Не все компоненты найдены. Проверьте отсутствующие элементы.")


if __name__ == "__main__":
    main()

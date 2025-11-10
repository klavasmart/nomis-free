#!/usr/bin/env python3
import importlib
import os
import subprocess
import sys
from datetime import datetime

# ────────────── Настройки проекта ──────────────
PROJECT_ROOT = "/root/nomis_project"
CORE_PATH = os.path.join(PROJECT_ROOT, "core")
MEMORY_PATH = os.path.join(PROJECT_ROOT, "memory")
ARCHITECT_MEMORY_FILE = os.path.join(MEMORY_PATH, "architect_entries.jsonl")
CHAT_HISTORY_FILE = os.path.join(PROJECT_ROOT, "chat_architect.txt")
DEESEEK_MODEL_PATH = os.path.join(
    PROJECT_ROOT, "models/fast_model/deepseek-coder-1.3b-instruct.Q3_K_S.gguf"
)

os.makedirs(CORE_PATH, exist_ok=True)
os.makedirs(MEMORY_PATH, exist_ok=True)

# ────────────── Заглушка memory_maintainer.py ──────────────
memory_maintainer_file = os.path.join(CORE_PATH, "memory_maintainer.py")
if not os.path.exists(memory_maintainer_file):
    with open(memory_maintainer_file, "w", encoding="utf-8") as f:
        f.write("""
import json, os
from datetime import datetime
def add_entry(title, content, auto_reindex=True):
    file_path = os.path.join(os.path.dirname(__file__), '..', 'memory', 'architect_entries.jsonl')
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    entry = {"title": title, "content": content, "date": datetime.utcnow().isoformat()}
    with open(file_path, "a", encoding="utf-8") as ff:
        ff.write(json.dumps(entry, ensure_ascii=False) + "\\n")
    print(f"[Memory] Добавлена запись: {title}")
""")

# ────────────── Добавляем core в sys.path ──────────────
if CORE_PATH not in sys.path:
    sys.path.insert(0, CORE_PATH)

add_entry = importlib.import_module("memory_maintainer").add_entry


# ────────────── Класс DeepseekEngine ──────────────
class DeepseekArchitect:
    def __init__(self, model_path=DEESEEK_MODEL_PATH, history_file=CHAT_HISTORY_FILE):
        self.model_path = model_path
        self.history_file = history_file
        os.makedirs(os.path.dirname(self.history_file), exist_ok=True)

    def ask(self, user_input):
        with open(self.history_file, "a", encoding="utf-8") as f:
            f.write(f"Вы: {user_input}\n")

        print("[Info] Отправляем запрос модели, ждите...")

        result = subprocess.run(
            [
                "./llama-run",
                f"file://{self.model_path}",
                user_input,
                "-t",
                "4",  # уменьшено количество потоков
                "-c",
                "1024",  # уменьшен контекст
                "--temp",
                "0.5",
            ],  # более детерминированная генерация
            capture_output=True,
            text=True,
        )
        response = result.stdout.strip()

        with open(self.history_file, "a", encoding="utf-8") as f:
            f.write(f"Архитектор: {response}\n")

        add_entry(
            title=f"Запрос Архитектора {datetime.utcnow().isoformat()}",
            content=f"Вопрос: {user_input}\nОтвет: {response}",
        )
        return response


# ────────────── Создаём ядро Архитектора ──────────────
architect = DeepseekArchitect()

# ────────────── CLI ──────────────
if __name__ == "__main__":
    print("=== Nomis Архитектор Активирован ===")
    print("Введите команду или вопрос Архитектору. Для выхода: exit")
    while True:
        user_input = input(">> ")
        if user_input.lower() in ("exit", "quit"):
            print("Выход из Архитектора.")
            break
        output = architect.ask(user_input)
        print(f"Архитектор: {output}")

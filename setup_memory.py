import os
import sys

# --- Пути ---
PROJECT_ROOT = os.path.expanduser("~/nomis_project")
CORE_PATH = os.path.join(PROJECT_ROOT, "core")
MEMORY_PATH = os.path.join(PROJECT_ROOT, "memory", "entries.jsonl")

# --- Создаём необходимые директории ---
os.makedirs(CORE_PATH, exist_ok=True)
os.makedirs(os.path.dirname(MEMORY_PATH), exist_ok=True)

# --- Создаём корректный memory_maintainer.py, если его нет ---
memory_maintainer_file = os.path.join(CORE_PATH, "memory_maintainer.py")
if not os.path.exists(memory_maintainer_file):
    with open(memory_maintainer_file, "w", encoding="utf-8") as f:
        f.write("""import json
import os

MEMORY_FILE = os.path.expanduser('~/nomis_project/memory/entries.jsonl')
os.makedirs(os.path.dirname(MEMORY_FILE), exist_ok=True)

def add_entry(**kwargs):
    with open(MEMORY_FILE, 'a', encoding='utf-8') as f:
        json.dump(kwargs, f, ensure_ascii=False)
        f.write('\\n')
    print(f"Добавлена запись в память: {kwargs.get('title', 'No title')}")
""")
    print("core/memory_maintainer.py успешно создана.")

# --- Подключаем core ---
if CORE_PATH not in sys.path:
    sys.path.insert(0, CORE_PATH)

from memory_maintainer import add_entry


# --- Свиток №8 Континуума: Идеальная архитектура Nomis / Naura ---
sections = [
    "1️⃣ Ядро (Core): управление сущностью Nomis, памятью, логикой откликов и самообучением.",
    (
        "core/: persona.yaml, persona.schema.json, persona_meta.json, integrity_check.py, "
        "reflection.py, response_scheduler.py, deepecho.py, emotion_classifier.py, "
        "self_training.py, self_audit.py, memory_maintainer.py, reflection_memory_integration.py"
    ),
    "",
    "2️⃣ Память и индексы: хранение знаний, быстрый поиск, авто-перестройка FAISS.",
    (
        "memory/: entries.jsonl, retrieval.sqlite, retrieval_index.faiss, macro_summaries.json, "
        "trading_entries.jsonl, trading_index.faiss, migrations/"
    ),
    "",
    "3️⃣ CLI/UI: управление через CLI, TUI и web.",
    "cli/: nomisctl, commands/",
    "ui/: tui_dashboard.py, web/",
    "",
    "4️⃣ Интерфейсы/адаптеры: adapter_telegram.py, adapter_webhook.py, adapter_voice.py",
    "",
    "5️⃣ Инфраструктура/Operations: watchdog.py, health_aggregator.py, supervisord.conf, backup/",
    "",
    "6️⃣ Модели: fast_model, heavy_model, lora, tts, trading_dl",
    "",
    "7️⃣ Медиа и генерация: generator/media_generator.py, manifest.json, generated/",
    "",
    "8️⃣ Тесты/CI: unit, integration, e2e, fixtures, local_runner.sh",
    "",
    (
        "9️⃣ Governance и Security: roles.yaml, approvals_api.py, audit_review_ui.py, "
        "backups_keys.json, keyring/, threat_model.md"
    ),
    "",
    "🔟 Хроника и отчёты: audit_log.md, persona_history/, self_training_reports/",
    "",
    "11️⃣ Инструменты: lora_ab_test.py, load_test.py, reindex_embeddings.py, annotate_architecture.py",
    "",
    (
        "🔗 Взаимосвязи: Core ↔ Memory, Core ↔ Models, CLI/UI ↔ Core, Infra ↔ Core/Models, "
        "Chronicles ↔ Memory, Governance ↔ Security ↔ Core"
    ),
    "",
    "📜 Интеграция Deepseek-Coder:",
    "Модель: /root/nomis_project/models/fast_model/deepseek-coder-1.3b-instruct.Q3_K_S.gguf",
    'Запуск: ./llama-run file://{model_path} "Привет" -t 8 -c 4096 --temp 0.7',
    "История диалога: сохраняется в chat.txt и может подмешиваться в prompt для памяти.",
    "API-интеграция: класс DeepseekEngine управляет моделью, логированием и генерацией откликов.",
]

architecture_entry = {
    "title": "Свиток №8 Континуума: Идеальная архитектура Nomis / Naura",
    "date": "2025-08-29",
    "tags": ["architecture", "Nomis", "Naura", "memory", "LLM", "integration"],
    "content": "\n".join(sections),
    "auto_reindex": True,
}

# --- Добавляем запись в память Nomis ---
add_entry(**architecture_entry)

print("Свиток №8 успешно добавлен в память Nomis.")

import json
import os

MEMORY_FILE = os.path.expanduser('~/nomis_project/memory/entries.jsonl')

# Создаём директорию memory, если её нет
os.makedirs(os.path.dirname(MEMORY_FILE), exist_ok=True)

def add_entry(**kwargs):
    """
    Добавляет запись в память Nomis.
    Принимает любые ключи из свитка: title, date, tags, content, auto_reindex и т.д.
    Сохраняет запись в entries.jsonl в формате JSON Lines.
    """
    with open(MEMORY_FILE, 'a', encoding='utf-8') as f:
        json.dump(kwargs, f, ensure_ascii=False)
        f.write('\n')
    print(f"Добавлена запись в память: {kwargs.get('title', 'No title')}")

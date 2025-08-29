#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import json
import requests
from pathlib import Path

# Папка со свитками
SVITOK_DIR = Path.home() / "nomis_project/memory/continuum"

# Найти последний по времени создания свиток
svitok_files = sorted(SVITOK_DIR.glob("*.md"), key=os.path.getmtime, reverse=True)
if not svitok_files:
    raise RuntimeError("Свитков не найдено в ~/nomis_project/memory/continuum")
latest_file = svitok_files[0]

# Читаем содержимое
with open(latest_file, "r", encoding="utf-8") as f:
    content = f.read()

title = latest_file.stem

# --- Отправка в memory ---
memory_api = "http://127.0.0.1:8001/memory"
memory_payload = {
    "title": title,
    "text": content,
    "tags": ["svitok", "architecture", "persona"]
}

r = requests.post(memory_api, json=memory_payload)
print(f"[memory] статус: {r.status_code}, ответ: {r.json()}")

# --- Отправка в agent ---
agent_api = "http://127.0.0.1:8002/ask"
agent_payload = {
    "text": content,
    "context": []
}

r = requests.post(agent_api, json=agent_payload)
print(f"[agent] статус: {r.status_code}, ответ: {r.json()}")

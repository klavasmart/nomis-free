#!/usr/bin/env python3
import time
import sqlite3
from core.memory_maintainer import add_entry, build_faiss_index
import os

DB_PATH = os.path.expanduser("~/nomis_project/memory/memory.db")
WATCH_INTERVAL = 5  # секунд
LAST_ID_FILE = os.path.expanduser("~/nomis_project/memory_watchdog_last_id.txt")
LOG_FILE = os.path.expanduser("~/nomis_project/logs/memory_watchdog.log")

def log(msg):
    print(msg)
    with open(LOG_FILE, "a") as f:
        f.write(msg+"\n")

# Проверяем наличие таблицы
conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()
cur.execute("""
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    text TEXT NOT NULL
)
""")
conn.commit()
conn.close()

# Получаем последний id
if os.path.exists(LAST_ID_FILE):
    with open(LAST_ID_FILE, "r") as f:
        last_id = int(f.read().strip())
else:
    last_id = 0

log(f"[watchdog] Initialized. Starting from last_id={last_id}")

while True:
    try:
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT id, text FROM memories WHERE id > ? ORDER BY id ASC", (last_id,))
        rows = cur.fetchall()
        for r in rows:
            mem_id, text = r
            add_entry(text, source="watchdog")
            last_id = mem_id
            with open(LAST_ID_FILE, "w") as f:
                f.write(str(last_id))
            indexed_count = build_faiss_index()  # полный rebuild для простоты
            log(f"[watchdog] Added memory id={mem_id}, total indexed={indexed_count}")
        conn.close()
        time.sleep(WATCH_INTERVAL)
    except Exception as e:
        log(f"[watchdog] Ошибка: {e}. Продолжаем через {WATCH_INTERVAL}s")
        time.sleep(WATCH_INTERVAL)

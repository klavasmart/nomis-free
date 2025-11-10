#!/usr/bin/env python3
import os
import sqlite3

DB = os.path.expanduser("~/nomis_project/memory_engine/storage.db")


def add_training_data(title: str, text: str):
    if not os.path.exists(DB):
        os.makedirs(os.path.dirname(DB), exist_ok=True)
        conn = sqlite3.connect(DB)
        create_sql = (
            "CREATE TABLE memory ("
            "id INTEGER PRIMARY KEY, title TEXT, text TEXT, tags TEXT, "
            "created_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
        )
        conn.execute(create_sql)
        conn.commit()
        conn.close()
    conn = sqlite3.connect(DB)
    conn.execute("INSERT INTO memory (title, text, tags) VALUES (?,?,?)",
                 (title, text, "training"))
    conn.commit()
    conn.close()

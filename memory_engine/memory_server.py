#!/usr/bin/env python3
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import sqlite3
import os
from typing import List, Optional

app = FastAPI(title="Nomis Memory Engine")
DB = os.path.join(os.path.dirname(__file__), 'storage.db')

class MemoryItem(BaseModel):
    title: str
    text: str
    tags: List[str] = []

def get_conn():
    # allow multithreaded access by uvicorn workers (sqlite)
    return sqlite3.connect(DB, timeout=10, check_same_thread=False)

@app.on_event('startup')
def startup():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS memory (
            id INTEGER PRIMARY KEY,
            title TEXT,
            text TEXT,
            tags TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

@app.post('/memory')
def add_memory(item: MemoryItem):
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute('INSERT INTO memory (title, text, tags) VALUES (?, ?, ?)',
                    (item.title, item.text, ','.join(item.tags)))
        conn.commit()
        conn.close()
        return {'status':'ok'}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get('/memory')
def query_memory(q: Optional[str] = '', limit: int = 20):
    conn = get_conn()
    cur = conn.cursor()
    q_param = f'%{q}%' if q else '%'
    cur.execute("SELECT id, title, text FROM memory WHERE text LIKE ? OR title LIKE ? ORDER BY created_at DESC LIMIT ?",
                (q_param, q_param, limit))
    rows = cur.fetchall()
    conn.close()
    return {'results': [{'id': r[0], 'title': r[1], 'text': r[2][:1000]} for r in rows]}

@app.get("/health")
async def health():
    return {"status": "ok"}

@app.get("/ready")
async def ready():
    return {"ready": os.path.exists(DB)}

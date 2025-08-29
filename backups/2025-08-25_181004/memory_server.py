#!/usr/bin/env python3
# ~/nomis_project/memory_engine/memory_server.py
"""Memory Engine (FastAPI) - simple sqlite-backed memory with health/ready endpoints."""

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import sqlite3
import os
from typing import List, Optional
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "storage.db"

app = FastAPI(title="Nomis Memory Engine")

# Allow local UI to call API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1", "http://localhost"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

class MemoryItem(BaseModel):
    title: str
    text: str
    tags: Optional[List[str]] = []

def get_conn():
    conn = sqlite3.connect(str(DB), check_same_thread=False)
    return conn

@app.on_event("startup")
def startup():
    DB.parent.mkdir(parents=True, exist_ok=True)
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

@app.post("/memory")
def add_memory(item: MemoryItem):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO memory (title, text, tags) VALUES (?, ?, ?)",
        (item.title, item.text, ",".join(item.tags or []))
    )
    conn.commit()
    rowid = cur.lastrowid
    conn.close()
    return {"status": "ok", "id": rowid}

@app.get("/memory")
def query_memory(q: str = Query("", description="search query"), limit: int = 20):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, title, text, tags, created_at FROM memory WHERE text LIKE ? OR title LIKE ? ORDER BY created_at DESC LIMIT ?",
        (f"%{q}%", f"%{q}%", limit)
    )
    rows = cur.fetchall()
    conn.close()
    results = []
    for r in rows:
        results.append({
            "id": r[0],
            "title": r[1],
            "text": r[2],
            "tags": (r[3] or "").split(",") if r[3] else [],
            "created_at": r[4]
        })
    return {"results": results}

@app.get("/memory/{item_id}")
def get_memory(item_id: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT id, title, text, tags, created_at FROM memory WHERE id = ?", (item_id,))
    row = cur.fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Not found")
    return {
        "id": row[0],
        "title": row[1],
        "text": row[2],
        "tags": (row[3] or "").split(",") if row[3] else [],
        "created_at": row[4]
    }

# Health / Ready
@app.get("/health")
async def health():
    return {"status": "ok"}

@app.get("/ready")
async def ready():
    return {"ready": DB.exists()}


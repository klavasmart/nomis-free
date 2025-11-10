#!/usr/bin/env python3
# summarize_continuum.py — генерация сводки/свитков с опцией использования agent

import os
import sqlite3
import time
from pathlib import Path

import requests

ROOT = Path(os.path.expanduser("~/nomis_project"))
DB = ROOT / "memory_engine" / "storage.db"
OUT_DIR = ROOT / "continuum"
OUT_DIR.mkdir(parents=True, exist_ok=True)

N = int(os.environ.get("SVITOK_N", "20"))
USE_AGENT = os.environ.get("USE_AGENT", "") == "1"
AGENT_URL = os.environ.get("AGENT_URL", "http://127.0.0.1:8002/ask")


def fetch_last(n):
    if not DB.exists():
        return []
    con = sqlite3.connect(DB)
    cur = con.cursor()
    cur.execute(
        "SELECT id, title, text, tags, created_at FROM memory ORDER BY created_at DESC LIMIT ?",
        (n,),
    )
    rows = cur.fetchall()
    con.close()
    return rows


def agent_summarize(text):
    try:
        r = requests.post(
            AGENT_URL, json={"text": f"Суммируй коротко (на русском):\\n{text}"}, timeout=180
        )
        r.raise_for_status()
        return r.json().get("answer", "").strip()
    except Exception as e:
        return f"(agent error: {e})"


def main():
    rows = fetch_last(N)
    if not rows:
        print("No records found in DB.")
        return
    ts = time.strftime("%Y%m%d_%H%M%S")
    out_file = OUT_DIR / f"svitok_{ts}.md"
    header = f"# Svitok {ts}\n\nGenerated: {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n"
    body = []
    for r in rows[::-1]:
        _id, title, text, tags, created = r
        body.append(
            f"## {title or 'no-title'}  (id={_id}, {created})\n\n{text or ''}\n\n---\n")
    combined = "\n".join(body)
    if USE_AGENT:
        print("Using agent to summarize...")
        summary = agent_summarize(combined)
    else:
        summary = "\n".join(
            [(t[:500] + ("…" if len(t) > 500 else ""))
              for (_, _, t, _, _) in rows[::-1]]
        )
    with open(out_file, "w", encoding="utf-8") as f:
        f.write(header)
        f.write("## Summary\n\n")
        f.write(summary + "\n\n")
        f.write("## Entries\n\n")
        f.write(combined)
    print("Created:", out_file)


if __name__ == "__main__":
    main()

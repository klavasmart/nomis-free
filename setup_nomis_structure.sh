#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$HOME/nomis_project"
echo "Creating Nomis project skeleton at: $ROOT_DIR"

mkdir -p "$ROOT_DIR"
cd "$ROOT_DIR"

# directories
dirs=(bin models/mistral-7b llama.cpp jan memory_engine agent voice continuum services scripts logs)
for d in "${dirs[@]}"; do
  mkdir -p "$d"
done

# templates

echo "Writing bin/nomisctl (python orchestration wrapper)"
cat > bin/nomisctl <<'PY'
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Simple nomisctl: start / stop / status / restart / logs (dev helper)
"""
import argparse
import subprocess
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = os.environ.copy()

SERVICES = {
    'memory_engine': ROOT / 'memory_engine' / 'venv' / 'bin' / 'uvicorn',
    'agent': ROOT / 'agent' / 'venv' / 'bin' / 'uvicorn',
    'jan': ROOT / 'jan' / 'venv' / 'bin' / 'gunicorn',
}

PIDS = []


def start():
    print('Starting dev services (non-daemon). Use supervisor/systemd for production)')
    # Start memory_engine
    mem = SERVICES['memory_engine']
    if mem.exists():
        subprocess.Popen([str(mem), 'memory_server:app', '--host', '127.0.0.1', '--port', '8001', '--reload'], env=ENV)
    else:
        print('  [!] memory_engine uvicorn not found. Create venv and install requirements first.')
    # Start agent
    ag = SERVICES['agent']
    if ag.exists():
        subprocess.Popen([str(ag), 'agent_server:app', '--host', '127.0.0.1', '--port', '8002', '--reload'], env=ENV)
    else:
        print('  [!] agent uvicorn not found. Create venv and install requirements first.')
    print('Started (check with ps aux | grep uvicorn)')


def stop():
    print('Stopping processes by name... (uvicorn/gunicorn)')
    subprocess.call(['pkill','-f','memory_server:app'], env=ENV)
    subprocess.call(['pkill','-f','agent_server:app'], env=ENV)
    subprocess.call(['pkill','-f','jan.app:app'], env=ENV)


def status():
    subprocess.call(['ps','aux'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('cmd', choices=['start','stop','status','restart','logs'])
    args = parser.parse_args()
    if args.cmd == 'start':
        start()
    elif args.cmd == 'stop':
        stop()
    elif args.cmd == 'status':
        status()
    elif args.cmd == 'restart':
        stop(); start()
    elif args.cmd == 'logs':
        print('Logs are in ./logs')
PY

chmod +x bin/nomisctl

# memory_engine template
cat > memory_engine/memory_server.py <<'PY'
#!/usr/bin/env python3
from fastapi import FastAPI
from pydantic import BaseModel
import sqlite3
import os
from typing import List

app = FastAPI()
DB = os.path.join(os.path.dirname(__file__), 'storage.db')

class MemoryItem(BaseModel):
    title: str
    text: str
    tags: List[str] = []

@app.on_event('startup')
def startup():
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute('''CREATE TABLE IF NOT EXISTS memory (id INTEGER PRIMARY KEY, title TEXT, text TEXT, tags TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP)''')
    conn.commit()
    conn.close()

@app.post('/memory')
def add_memory(item: MemoryItem):
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute('INSERT INTO memory (title, text, tags) VALUES (?, ?, ?)', (item.title, item.text, ','.join(item.tags)))
    conn.commit()
    conn.close()
    return {'status':'ok'}

@app.get('/memory')
def query_memory(q: str = ''):
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("SELECT id, title, text FROM memory WHERE text LIKE ? OR title LIKE ? ORDER BY created_at DESC LIMIT 20", (f'%{q}%', f'%{q}%'))
    rows = cur.fetchall()
    conn.close()
    return {'results': [{'id':r[0], 'title':r[1], 'text':r[2][:1000]} for r in rows]}
PY

# agent template
cat > agent/agent_server.py <<'PY'
#!/usr/bin/env python3
from fastapi import FastAPI
from pydantic import BaseModel
import requests
import subprocess
import shlex
from pathlib import Path

app = FastAPI()
ROOT = Path(__file__).resolve().parents[1]
LLAMA_BIN = str(ROOT / 'llama.cpp' / 'main')
MODEL_PATH = str(ROOT / 'models' / 'mistral-7b' / 'mistral-7b-q4_K_M.gguf')

class Query(BaseModel):
    text: str

@app.post('/ask')
def ask(q: Query):
    # 1) retrieve from memory
    try:
        mem = requests.get('http://127.0.0.1:8001/memory', params={'q': q.text}).json()
        context = '\n'.join([r['text'] for r in mem.get('results', [])[:3]])
    except Exception as e:
        context = ''

    # 2) build prompt
    prompt = f"You are Nomis. Context:\n{context}\nUser: {q.text}\nNomis:"

    # 3) call llama.cpp (simplified)
    if Path(LLAMA_BIN).exists():
        cmd = f"{LLAMA_BIN} -m {MODEL_PATH} --prompt {shlex.quote(prompt)} --threads 4"
        proc = subprocess.run(shlex.split(cmd), capture_output=True, text=True, timeout=60)
        out = proc.stdout or proc.stderr
    else:
        out = "[llama.cpp binary not found. Place built binary at llama.cpp/main]"

    # 4) save to memory (best-effort)
    try:
        requests.post('http://127.0.0.1:8001/memory', json={'title':'dialog', 'text': f'User: {q.text}\nNomis: {out}'})
    except Exception:
        pass

    return {'answer': out}
PY

# voice placeholders
cat > voice/voice_stt.py <<'PY'
#!/usr/bin/env python3
# tiny placeholder for STT integration

def listen_once():
    """Replace this with real STT (Vosk) capture. For now read from stdin."""
    try:
        return input('[STT placeholder] Type text and press Enter: ')
    except EOFError:
        return ''

if __name__ == '__main__':
    print('Test listen_once():', listen_once())
PY

cat > voice/voice_tts.py <<'PY'
#!/usr/bin/env python3
# tiny placeholder for TTS integration

def speak(text):
    try:
        import pyttsx3
        engine = pyttsx3.init()
        engine.say(text)
        engine.runAndWait()
    except Exception:
        print('[TTS placeholder] ', text)

if __name__ == '__main__':
    speak('Привет от Nomis (TTS test)')
PY

cat > voice/proxy.py <<'PY'
#!/usr/bin/env python3
import requests
from voice.voice_stt import listen_once
from voice.voice_tts import speak

AGENT = 'http://127.0.0.1:8002/ask'

if __name__ == '__main__':
    while True:
        text = listen_once()
        if not text:
            continue
        try:
            r = requests.post(AGENT, json={'text': text}, timeout=10).json()
            ans = r.get('answer','')
        except Exception as e:
            ans = f'[agent error] {e}'
        speak(ans)
PY

# build script for llama.cpp
cat > scripts/build_llama.sh <<'SH'
#!/usr/bin/env bash
set -euo pipefail
ROOT="$PWD/.."
LLAMA_DIR="$ROOT/llama.cpp"
mkdir -p "$LLAMA_DIR/build"
cd "$LLAMA_DIR/build"
# by default try to build without CURL if not present
cmake .. -DLLAMA_CURL=OFF
cmake --build . --config Release
echo "Built llama.cpp. Binary should be at $LLAMA_DIR/build/main or $LLAMA_DIR/main depending on project version"
SH
chmod +x scripts/build_llama.sh

# supervisord conf template
cat > services/supervisord_nomis.conf <<'CFG'
[supervisord]

[program:memory_engine]
command=/bin/bash -lc "cd %(here)s/../memory_engine && . venv/bin/activate && uvicorn memory_server:app --host 127.0.0.1 --port 8001"
autostart=true
autorestart=true
stderr_logfile=%(here)s/../logs/memory_engine.log
stdout_logfile=%(here)s/../logs/memory_engine.log

[program:agent]
command=/bin/bash -lc "cd %(here)s/../agent && . venv/bin/activate && uvicorn agent_server:app --host 127.0.0.1 --port 8002"
autostart=true
autorestart=true
stderr_logfile=%(here)s/../logs/agent.log
stdout_logfile=%(here)s/../logs/agent.log
CFG

# jan sample config
cat > jan/config.json <<'JSON'
{
  "model": "../models/mistral-7b/mistral-7b-q4_K_M.gguf",
  "memory_api": "http://127.0.0.1:8001",
  "agent_api": "http://127.0.0.1:8002",
  "max_context": 2048
}
JSON

# README_SETUP
cat > README_SETUP.md <<'MD'
# Nomis - Quick Setup

1. Place quantized model at: models/mistral-7b/mistral-7b-q4_K_M.gguf
2. Build llama.cpp: ./scripts/build_llama.sh
3. Create virtualenvs and install requirements for memory_engine, agent, jan, voice
   python3 -m venv memory_engine/venv && memory_engine/venv/bin/pip install fastapi uvicorn
   python3 -m venv agent/venv && agent/venv/bin/pip install fastapi uvicorn requests
   (voice: pyttsx3, vosk if desired)
4. Start services (dev): python3 bin/nomisctl start

See services/supervisord_nomis.conf for production-style autostart under supervisord.
MD

# ensure scripts executable
chmod +x bin/nomisctl
chmod +x memory_engine/memory_server.py
chmod +x agent/agent_server.py
chmod +x voice/voice_stt.py
chmod +x voice/voice_tts.py
chmod +x voice/proxy.py

# finish
cat <<EOF
Done. Structure created at: $ROOT_DIR
Next steps (suggested):
  - Place your gguf model in models/mistral-7b/
  - Run: ./scripts/build_llama.sh
  - Create virtualenvs and install requirements (see README_SETUP.md)
  - Start dev services: python3 bin/nomisctl start
EOF

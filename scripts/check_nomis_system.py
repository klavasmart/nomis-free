#!/usr/bin/env python3
"""
check_nomis_system.py
Проверяет корректность путей / бинарей / сервисов / http endpoints для проекта ~/nomis_project
Выводит PASS / WARN / FAIL с короткими рекомендациями.
"""

import os
import sys
import shutil
import subprocess
import json
from pathlib import Path
from datetime import datetime

ROOT = Path(os.path.expanduser("~/nomis_project"))
LOGS = ROOT / "logs"

# expected items (adjust if your paths differ)
EXPECT = {
    "project_root": ROOT,
    "llama_run": ROOT / "llama.cpp" / "build" / "bin" / "llama-run",
    "llama_server": ROOT / "llama.cpp" / "build" / "bin" / "llama-server",
    "model": ROOT / "models" / "mistral-7b" / "mistral-7b-instruct-v0.2.Q4_K_M.gguf",
    "memory_server": ROOT / "memory_engine" / "memory_server.py",
    "memory_db": ROOT / "memory_engine" / "storage.db",
    "memory_venv": ROOT / "memory_engine" / "venv",
    "agent_server": ROOT / "agent" / "agent_server.py",
    "agent_venv": ROOT / "agent" / "venv",
    "jan_app": ROOT / "jan" / "mini_app.py",
    "jan_venv": ROOT / "jan" / "venv",
    "summarize": ROOT / "scripts" / "summarize_continuum.py",
    "watchdog": ROOT / "scripts" / "watchdog_systemd.py",
    "supervisor_conf": Path("/etc/supervisor/conf.d/nomis.conf"),
    "supervisor_local_copy": ROOT / "services" / "supervisord_nomis.conf",
    "nomisctl": ROOT / "bin" / "nomisctl",
    "logs_dir": LOGS,
    "continuum_dir": ROOT / "continuum",
}

PORTS = {
    "memory": 8001,
    "agent": 8002,
    "jan": 1337,
    "llama_server": 5000,
}

# helper functions
def ok(msg):
    print(f"[PASS] {msg}")

def warn(msg):
    print(f"[WARN] {msg}")

def fail(msg):
    print(f"[FAIL] {msg}")

def info(msg):
    print(f"[INFO] {msg}")

def run_cmd(cmd, timeout=6):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout)
        return p.returncode, p.stdout.strip(), p.stderr.strip()
    except Exception as e:
        return 2, "", str(e)

# try to import requests
try:
    import requests
    HAVE_REQUESTS = True
except Exception:
    HAVE_REQUESTS = False

def check_path(key, path: Path, must_be_executable=False):
    if path.exists():
        if path.is_dir():
            ok(f"path exists: {path}")
            return True
        else:
            # file exists
            if must_be_executable:
                if os.access(path, os.X_OK):
                    ok(f"executable exists: {path}")
                    return True
                else:
                    warn(f"file exists but not executable: {path}")
                    return False
            else:
                ok(f"file exists: {path}")
                return True
    else:
        fail(f"missing: {path}")
        return False

def check_venv(venv_path: Path):
    python_bin = venv_path / "bin" / "python"
    if venv_path.exists() and python_bin.exists():
        ok(f"venv OK: {venv_path}")
        return True
    else:
        warn(f"venv missing or broken: {venv_path} (expected python at {python_bin})")
        return False

def check_port_listening(port):
    # use ss if present, else lsof
    code, out, err = run_cmd(["ss", "-ltnp"], timeout=3)
    if code == 0 and out:
        if f":{port} " in out or f":{port}\n" in out or f":{port}\t" in out:
            ok(f"port {port} listening (ss)")
            return True
    # fallback to lsof
    code, out, err = run_cmd(["lsof", "-i", f":{port}"], timeout=3)
    if code == 0 and out:
        ok(f"port {port} listening (lsof)")
        return True
    warn(f"port {port} not listening")
    return False

def check_process_contains(name):
    code, out, err = run_cmd(["ps", "aux"])
    if code == 0:
        if name in out:
            ok(f"process contains '{name}'")
            return True
    warn(f"process '{name}' not found in ps output")
    return False

def http_get(url, timeout=4):
    if HAVE_REQUESTS:
        try:
            r = requests.get(url, timeout=timeout)
            return r.status_code, r.text
        except Exception as e:
            return None, str(e)
    else:
        code, out, err = run_cmd(["curl", "-sS", "-m", str(timeout), url])
        if code == 0:
            return 200, out
        else:
            return None, err

def http_post_json(url, payload, timeout=6):
    if HAVE_REQUESTS:
        try:
            r = requests.post(url, json=payload, timeout=timeout)
            return r.status_code, r.text
        except Exception as e:
            return None, str(e)
    else:
        data = json.dumps(payload)
        code, out, err = run_cmd(["curl", "-sS", "-m", str(timeout), "-X", "POST", "-H", "Content-Type: application/json", "-d", data, url])
        if code == 0:
            return 200, out
        else:
            return None, err

def check_cron_for_line(substring):
    code, out, err = run_cmd(["crontab", "-l"])
    if code != 0:
        warn("crontab -l failed or empty")
        return False
    return substring in out

def check_supervisor_programs():
    code, out, err = run_cmd(["supervisorctl", "status", "nomis:*"], timeout=6)
    if code == 0 and out:
        ok("supervisorctl returned status for nomis:*")
        print(out)
        return True
    else:
        warn("supervisorctl status nomis:* failed or no programs registered (you may need sudo)")
        if err:
            info(f"supervisorctl stderr: {err}")
        return False

def main():
    print("\n=== Nomis system quick check — {} ===\n".format(datetime.now().isoformat()))
    all_ok = True

    # 1. root project
    if not check_path("project_root", EXPECT["project_root"]):
        all_ok = False

    # 2. logs dir
    if not check_path("logs_dir", EXPECT["logs_dir"]):
        try:
            EXPECT["logs_dir"].mkdir(parents=True, exist_ok=True)
            ok(f"created logs dir: {EXPECT['logs_dir']}")
        except Exception as e:
            fail(f"cannot create logs dir {EXPECT['logs_dir']}: {e}")
            all_ok = False

    # 3. binaries and model
    if not check_path("llama_run", EXPECT["llama_run"], must_be_executable=True):
        # try which
        wr = shutil.which("llama-run") or shutil.which("llama_run")
        if wr:
            warn(f"llama-run not at expected path but found in PATH: {wr}")
        else:
            all_ok = False

    # optional llama-server
    _ = check_path("llama_server", EXPECT["llama_server"], must_be_executable=False)

    if not check_path("model", EXPECT["model"]):
        all_ok = False

    # 4. memory_engine
    if not check_path("memory_server", EXPECT["memory_server"]):
        all_ok = False
    check_venv(EXPECT["memory_venv"])
    check_path("memory_db", EXPECT["memory_db"])

    # 5. agent
    if not check_path("agent_server", EXPECT["agent_server"]):
        all_ok = False
    check_venv(EXPECT["agent_venv"])

    # 6. jan
    if not check_path("jan_app", EXPECT["jan_app"]):
        all_ok = False
    check_venv(EXPECT["jan_venv"])

    # 7. scripts
    check_path("summarize", EXPECT["summarize"])
    check_path("watchdog", EXPECT["watchdog"])

    # 8. supervisor conf
    if EXPECT["supervisor_conf"].exists():
        ok(f"supervisor conf exists: {EXPECT['supervisor_conf']}")
    else:
        warn(f"supervisor conf not found at {EXPECT['supervisor_conf']}")
        if EXPECT["supervisor_local_copy"].exists():
            warn(f"local copy exists at {EXPECT['supervisor_local_copy']}, consider copying to /etc/supervisor/conf.d/")
        else:
            warn("no supervisor conf copy found anywhere")

    # 9. ports & processes
    for n, p in PORTS.items():
        check_port_listening(p)

    check_process_contains("llama-server")
    check_process_contains("llama-run")
    check_process_contains("uvicorn")

    # 10. health endpoints
    print("\n-- HTTP health checks --")
    mem_url = f"http://127.0.0.1:{PORTS['memory']}/health"
    code, text = http_get(mem_url)
    if code == 200:
        ok(f"memory /health OK ({mem_url})")
    else:
        warn(f"memory /health failed ({mem_url}) -> {text}")

    ag_url = f"http://127.0.0.1:{PORTS['agent']}/ask"
    # agent health is expected at /health
    code, text = http_get(f"http://127.0.0.1:{PORTS['agent']}/health")
    if code == 200:
        ok(f"agent /health OK")
    else:
        warn(f"agent /health failed -> {text}")

    jan_url = f"http://127.0.0.1:{PORTS['jan']}/health"
    code, text = http_get(jan_url)
    if code == 200:
        ok("jan /health OK")
    else:
        warn(f"jan /health failed -> {text}")

    # try a POST to agent /ask (best-effort, small payload)
    print("\n-- agent POST test (best-effort) --")
    try:
        status, resp = http_post_json(ag_url, {"text": "health-check: ping from check_nomis_system.py"}, timeout=8)
        if status and status >= 200 and status < 300:
            try:
                j = json.loads(resp)
                if isinstance(j, dict) and "answer" in j:
                    ok(f"agent /ask responded with JSON and 'answer' field")
                else:
                    warn(f"agent /ask returned JSON but no 'answer' field: {resp[:200]}")
            except Exception:
                warn(f"agent /ask returned non-json: {resp[:200]}")
        else:
            warn(f"agent /ask POST failed or no response (status={status}) -> {resp}")
    except Exception as e:
        warn(f"agent POST raised exception: {e}")

    # 11. crontab for summarize_continuum
    print("\n-- cron checks --")
    cron_ok = check_cron_for_line("summarize_continuum.py") or check_cron_for_line("svitok")
    if cron_ok:
        ok("crontab contains summarize job")
    else:
        warn("crontab does not contain summarize job (search for summarize_continuum.py)")

    # 12. supervisor programs
    print("\n-- supervisor checks --")
    check_supervisor_programs()

    # 13. quick backup / logs check
    print("\n-- logs & backups --")
    if EXPECT["logs_dir"].exists():
        ls = list(EXPECT["logs_dir"].glob("*.log"))
        if ls:
            ok(f"logs present in {EXPECT['logs_dir']} ({len(ls)} files). Latest:")
            # show latest 3
            ls_sorted = sorted(ls, key=lambda p: p.stat().st_mtime, reverse=True)[:3]
            for p in ls_sorted:
                mtime = datetime.fromtimestamp(p.stat().st_mtime).isoformat()
                print(f"   - {p.name} (mtime: {mtime}, size: {p.stat().st_size} bytes)")
        else:
            warn(f"no .log files in {EXPECT['logs_dir']}")
    else:
        warn(f"logs dir not present: {EXPECT['logs_dir']}")

    print("\n=== Done ===")
    return 0

if __name__ == "__main__":
    sys.exit(main())

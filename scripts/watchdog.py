#!/usr/bin/env python3
# ~/nomis_project/scripts/watchdog.py
import os
import subprocess
import time

import requests

CHECKS = {
    "memory_engine": "http://127.0.0.1:8001/health",
    "agent": "http://127.0.0.1:8002/health",
    "jan": "http://127.0.0.1:1337/health",
}
SUPERVISOR_CONF = os.path.expanduser(
    "~/nomis_project/services/supervisord_nomis.conf")
RETRY = 3
INTERVAL = int(os.environ.get("WATCHDOG_INTERVAL", "60"))  # seconds


def is_up(url):
    try:
        r = requests.get(url, timeout=5)
        return r.status_code == 200
    except:
        return False


def restart(service):
    try:
        subprocess.run(["supervisorctl", "-c", SUPERVISOR_CONF,
                       "restart", service], check=True)
        print("Restarted", service)
    except Exception as e:
        print("Failed to restart", service, e)


def main():
    while True:
        for name, url in CHECKS.items():
            up = is_up(url)
            if not up:
                print(
                    f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {name} DOWN -> attempting restart")
                restart(name)
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()

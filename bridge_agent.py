#!/usr/bin/env python3
import json
import subprocess
import sys
import time

BRIDGE_CLIENT = "nomis-bridge-client.py"


def send_cmd(cmd_str: str) -> dict:
    payload = {"cmd": cmd_str}
    proc = subprocess.run(
        ["python3", BRIDGE_CLIENT, json.dumps(payload)], capture_output=True, text=True
    )
    try:
        result = json.loads(proc.stdout)
    except Exception as e:
        result = {"ok": False, "error": f"invalid JSON output: {e}",
            "raw": proc.stdout}
    return result


def agent_run(goal: str):
    print(f"Agent: цель — {goal}")
    steps = [
        "git status",
        "pytest -q --disable-warnings",
        "pip install -r requirements.txt --upgrade",
        "pytest -q --disable-warnings",
    ]
    for i, step in enumerate(steps, start=1):
        print(f"Шаг {i}/{len(steps)}: {step}")
        res = send_cmd(step)
        print("→ Результат:", res)
        if not res.get("ok"):
            print("Ошибка на шаге, останавливаю")
            break
        time.sleep(1)
    print("Agent: завершил план")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print('Usage: bridge_agent.py "<goal>"')
        sys.exit(1)
    goal = sys.argv[1]
    agent_run(goal)

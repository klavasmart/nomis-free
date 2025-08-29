#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Watchdog для Nomis через системный supervisord.
Проверяет uptime сервисов и перезапускает при падении.
"""

import subprocess
import time

# Список программ под системным supervisord
SERVICES = ["nomis:memory_engine", "nomis:agent", "nomis:jan"]

CHECK_INTERVAL = 10  # проверка каждые 10 секунд

def get_status(service):
    """Возвращает состояние сервиса: RUNNING, STOPPED и т.д."""
    try:
        result = subprocess.run(
            ["sudo", "supervisorctl", "status", service],
            capture_output=True, text=True
        )
        return result.stdout.strip()
    except Exception as e:
        return f"ERROR: {e}"

def restart_service(service):
    """Перезапуск сервиса через supervisorctl."""
    try:
        subprocess.run(
            ["sudo", "supervisorctl", "restart", service],
            check=True
        )
        print(f"[INFO] {service} перезапущен")
    except subprocess.CalledProcessError as e:
        print(f"[ERROR] Не удалось перезапустить {service}: {e}")

def main():
    print("[WATCHDOG] Запуск мониторинга Nomis через системный supervisord")
    while True:
        for service in SERVICES:
            status = get_status(service)
            if "RUNNING" not in status:
                print(f"[WARN] {service} DOWN -> пытаемся перезапустить")
                restart_service(service)
        time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    main()

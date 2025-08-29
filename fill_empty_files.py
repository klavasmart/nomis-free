#!/usr/bin/env python3
import os
import json

BASE_DIR = "/root/nomis_project"
REPORT_FILE = os.path.join(BASE_DIR, "file_status_report.json")

# Функция для генерации заглушки по типу файла
def get_placeholder(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".py":
        return "# TODO: Python placeholder\npass\n"
    elif ext == ".sh":
        return "#!/bin/bash\n# TODO: Shell script placeholder\n"
    elif ext in [".json"]:
        return "{}\n"
    elif ext in [".yaml", ".yml"]:
        return "# TODO: YAML placeholder\n"
    elif ext in [".md"]:
        return "# TODO: Markdown placeholder\n"
    else:
        return "# TODO: Generic placeholder\n"

# Загружаем текущий отчет
with open(REPORT_FILE, "r") as f:
    report = json.load(f)

# Обходим все файлы
for path, info in report.items():
    status = info.get("status", "")
    if status == "EMPTY FILE":
        if os.path.isdir(path):
            continue  # пропускаем папки
        try:
            placeholder = get_placeholder(path)
            with open(path, "w") as f:
                f.write(placeholder)
            report[path]["status"] = "FILLED WITH PLACEHOLDER"
            print(f"[INFO] Added placeholder to {path}")
        except Exception as e:
            report[path]["status"] = f"ERROR: {e}"
            print(f"[ERROR] Could not fill {path}: {e}")

# Сохраняем обновленный отчет
with open(REPORT_FILE, "w") as f:
    json.dump(report, f, indent=4)

print(f"[INFO] Updated file status report saved to {REPORT_FILE}")

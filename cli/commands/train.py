#!/usr/bin/env python3
import os
import subprocess

BASE = os.path.expanduser("~/nomis_project")
PYTHON = os.path.join(BASE, "venv", "bin", "python3")
script = os.path.join(BASE, "lora", "train_lora.py")
cmd = f"{PYTHON} {script} --epochs 1"
print("Запуск LoRA train (stub):", cmd)
subprocess.run(cmd, shell=True)

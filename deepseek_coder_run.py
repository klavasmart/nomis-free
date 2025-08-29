#!/usr/bin/env python3
# deepseek_coder_run.py
# Запуск DeepSeek Coder 1.3B локально через Python

import os
from pathlib import Path

# Импортируем API DeepSeek Coder
try:
    from deepseek import DeepSeekCoder
except ImportError:
    raise ImportError("Установите deepseek: pip install deepseek-llm")

# Путь к модели
MODEL_PATH = Path.home() / "nomis_project/models/fast_model/deepseek-coder-1.3b-instruct.Q4_K_M.gguf"

if not MODEL_PATH.exists():
    raise FileNotFoundError(f"Модель не найдена: {MODEL_PATH}")

# Инициализация модели
coder = DeepSeekCoder(model_path=str(MODEL_PATH))

# Пример запроса
prompt = "Напиши функцию на Python, которая считает факториал числа."

# Генерация ответа
response = coder.generate(prompt, max_tokens=200, temperature=0.7)

print("=== PROMPT ===")
print(prompt)
print("\n=== RESPONSE ===")
print(response)

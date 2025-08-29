#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from llama_cpp import Llama

# Путь к выбранной модели (Q4_K_M — средний кванта)
MODEL_PATH = "/root/nomis_project/models/fast_model/deepseek-coder-1.3b-instruct.Q4_K_M.gguf"

try:
    llm = Llama(model_path=MODEL_PATH)
except ValueError as e:
    print(f"Ошибка: {e}")
    exit(1)

# Тестовый запрос
prompt = "Привет, Nomis! Как твои дела?"
resp = llm(prompt)

# Вывод результата
print("Ответ модели:", resp)

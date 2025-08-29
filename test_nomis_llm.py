#!/usr/bin/env python3
# test_nomis_llm.py
# Проверка работы LLaMA модели через llama_cpp

from llama_cpp import Llama

# Путь к модели (тяжёлая или быстрая)
MODEL_PATH = "/root/nomis_project/models/heavy_model/deepseek-llm-7b-base.Q4_K_M.gguf"

try:
    llm = Llama(model_path=MODEL_PATH)
except Exception as e:
    print(f"Ошибка при загрузке модели: {e}")
    exit(1)

print("Nomis LLM готов. Введи запрос (exit или quit для выхода):")

while True:
    try:
        user_input = input(">> ")
        if user_input.lower() in ("exit", "quit"):
            print("Выход.")
            break

        response = llm(user_input)
        print("Nomis:", response.get('text', '[Нет текста в ответе]'))

    except KeyboardInterrupt:
        print("\nВыход по Ctrl+C.")
        break
    except Exception as e:
        print(f"Ошибка при генерации ответа: {e}")

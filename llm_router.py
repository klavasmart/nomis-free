import os

import requests

LLAMA_SERVER_URL = os.getenv(
    "LLAMA_SERVER_URL", "http://127.0.0.1:9000/v1/completions")


def generate_completion(prompt: str, max_tokens: int = 256) -> str:
    """
    Отправляет запрос на LLaMA-сервер и возвращает сгенерированный текст.
    """
    payload = {
        "model": "deepseek-llm-7b-base.Q4_K_M.gguf",
        "prompt": prompt,
        "max_tokens": max_tokens,
    }

    try:
        response = requests.post(LLAMA_SERVER_URL, json=payload, timeout=60)
        response.raise_for_status()
        data = response.json()
        if "choices" in data and len(data["choices"]) > 0:
            return data["choices"][0]["text"].strip()
        return ""
    except requests.exceptions.RequestException as e:
        return f"[Ошибка LLaMA-сервера]: {e}"


# Тестовый вызов при запуске напрямую
if __name__ == "__main__":
    test_prompt = "Привет, Nomis. Расскажи, что нового?"
    print(generate_completion(test_prompt))

# /root/nomis_project/core/reflection.py — продвинутый шаблон модуля Nomis (core)

class Reflection:
    def __init__(self):
        print("Инициализация Reflection (core)")

    # --------------------------
    # Общие функции для всех модулей
    # --------------------------
    def load_memory(self):
        print("Загрузка памяти... (SQLite + FAISS)")
        # TODO: подключение к memory/retrieval.sqlite

    def query_memory(self, query):
        print(f"Поиск по памяти: {query}")
        # TODO: возврат релевантных записей
        return []

    def interact_llm(self, prompt):
        print(f"Генерация ответа LLM на: {prompt}")
        # TODO: llama.cpp / PEFT вызов
        return "LLM ответ"


if __name__ == "__main__":
    module = Reflection()
    module.load_memory()
    print(module.interact_llm("Привет, Nomis"))


# --- Nomis memory integration: appended helper (non-invasive) ---
def generate_response_with_memory_wrapper(prompt, user_query=None, *args, **kwargs):
    """Helper that routes through core.response_scheduler.generate_response_with_memory if available.
    Non-invasive: does not replace existing functions, only provides a helper callable.
    """
    try:
        from core.response_scheduler import generate_response_with_memory
        return generate_response_with_memory(prompt, user_query or "", *args, **kwargs)
    except Exception:
        # fallback: try to call an existing generate_response if defined
        try:
            return generate_response(prompt, user_query, *args, **kwargs)
        except Exception:
            return {"error":"no generator available in module"}
# --- end Nomis memory integration ---

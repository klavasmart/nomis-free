from core.memory_maintainer import load_entries
import os
import shlex
import subprocess
import sys

# --- Корень проекта ---
project_root = "/root/nomis_project"
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# --- Работа с памятью ---


def query_memory(user_query, top_k=5):
    entries = load_entries()
    results = [
        e
        for e in entries
        if e.get("content") and user_query.lower() in e.get("content", "").lower()
    ]
    return results[:top_k]


# --- Wrapper для fast модели ---
class NomisModel:
    def __init__(self):
        self.model_script = os.path.join(
            project_root, "models/fast_model/run_fast_model.sh")

    def generate(self, prompt):
        cmd = f"bash {shlex.quote(self.model_script)} {shlex.quote(prompt)}"
        try:
            result = subprocess.run(
                cmd, shell=True, capture_output=True, text=True, timeout=30)
            return result.stdout.strip()
        except Exception as e:
            return f"Ошибка модели: {str(e)}"


# --- Функция Номис с памятью ---
def memory_aware_nomis(user_query):
    memory_context = query_memory(user_query)
    if memory_context:
        context_text = "\n".join(
            [
                f"{e.get('metadata', {{}}).get('title', '')} — {e.get('content', '')}"
                for e in memory_context
            ]
        )
    else:
        context_text = "(В памяти нет подходящих записей)"
    prompt = f"Контекст из памяти:\n{context_text}\n\nВопрос пользователя:\n{user_query}\n\nОтветь максимально точно:"
    model = NomisModel()
    return model.generate(prompt)


# --- CLI ---
print("Номис готов. Введите запрос (или 'exit' для выхода):")
while True:
    try:
        user_input = input(">>> ")
        if user_input.lower() in ["exit", "quit"]:
            break
        response = memory_aware_nomis(user_input)
        print(response)
    except KeyboardInterrupt:
        print("\nПрерывание работы. До встречи!")
        break

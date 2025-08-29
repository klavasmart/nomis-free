import os
from core.memory_maintainer import load_entries

def fast_path(prompt):
    return f"[FastPath] Ответ на: {prompt}"

def heavy_path(prompt):
    entries = load_entries()
    return f"[HeavyPath] Обработанный ответ на: {prompt} (дано {len(entries)} контекстов)"

def schedule_response(prompt, mode="fast"):
    if mode=="fast":
        return fast_path(prompt)
    else:
        return heavy_path(prompt)

if __name__=="__main__":
    print(schedule_response("Привет, Nomis!", "fast"))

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
# --- Nomis memory integration: generate_response_with_memory ---
try:
    from core.reflection_memory_integration import attach_memory_to_prompt
except Exception:
    attach_memory_to_prompt = None

def generate_response_with_memory(prompt: str, user_query: str, *args, **kwargs):
    """
    Helper wrapper: attaches relevant memories to prompt and attempts to call
    existing generate_response(...) in this module. If none found, returns the
    prompt_with_memory for inspection.
    """
    prompt_with_mem = prompt
    if attach_memory_to_prompt:
        try:
            prompt_with_mem = attach_memory_to_prompt(prompt, user_query)
        except Exception as e:
            # fallback to original prompt on error
            print("[response_scheduler] memory attach failed:", e)
            prompt_with_mem = prompt

    # try to call the original generate_response if it exists in this module
    if 'generate_response' in globals() and globals()['generate_response'].__name__ == 'generate_response':
        try:
            return globals()['generate_response'](prompt_with_mem, user_query, *args, **kwargs)
        except TypeError:
            # signature mismatch: try call with just prompt
            try:
                return globals()['generate_response'](prompt_with_mem)
            except Exception:
                pass
    # fallback return for debugging
    return {"prompt_with_memory": prompt_with_mem}
# --- end integration ---

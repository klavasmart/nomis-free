"""
response_scheduler.py
Robust generator + memory wrapper:
- Tries to call core.deepecho.generate_response(prompt, user_query)
- Falls back to core.reflection.generate_response if available
- If none available, returns placeholder response
- Provides generate_response_with_memory(...) which attaches memory and calls generator
"""
from typing import Any
try:
    from core.reflection_memory_integration import attach_memory_to_prompt
except Exception:
    # if missing, define a noop
    def attach_memory_to_prompt(prompt: str, user_query: str, *args, **kwargs):
        return prompt

def _call_core_generator(prompt: str, user_query: str = "", *args, **kwargs) -> Any:
    """
    Attempts to call LLM generator implementations in this order:
      1) core.deepecho.generate_response(prompt, user_query, ...)
      2) core.reflection.generate_response(prompt, user_query, ...)
      3) if not available, returns placeholder dict
    """
    # try deepecho
    try:
        from core import deepecho
        if hasattr(deepecho, "generate_response"):
            try:
                return deepecho.generate_response(prompt, user_query, *args, **kwargs)
            except TypeError:
                return deepecho.generate_response(prompt, *args, **kwargs)
    except Exception:
        pass

    # try reflection module
    try:
        from core import reflection
        if hasattr(reflection, "generate_response"):
            try:
                return reflection.generate_response(prompt, user_query, *args, **kwargs)
            except TypeError:
                return reflection.generate_response(prompt, *args, **kwargs)
    except Exception:
        pass

    # Try to see if module defines a plain generate_response in globals (fallback)
    gen = globals().get("generate_response_local")
    if gen and callable(gen):
        try:
            return gen(prompt, user_query, *args, **kwargs)
        except Exception:
            pass

    # last-resort placeholder
    return {"reply": "placeholder: no LLM generator detected. Replace core.deepecho.generate_response or core.reflection.generate_response.", "prompt": prompt, "user_query": user_query}

def generate_response(prompt: str, user_query: str = "", *args, **kwargs) -> Any:
    """Main entrypoint that calls available core generator."""
    return _call_core_generator(prompt, user_query, *args, **kwargs)

def generate_response_with_memory(prompt: str, user_query: str = "", *args, **kwargs) -> Any:
    """
    Attach memory to prompt (if available) and call generator.
    Returns whatever the underlying generator returns.
    """
    try:
        prompt_with_mem = attach_memory_to_prompt(prompt, user_query)
    except Exception:
        prompt_with_mem = prompt
    return generate_response(prompt_with_mem, user_query, *args, **kwargs)

# optional local placeholder generator for testing if desired
def generate_response_local(prompt: str, user_query: str = "", *args, **kwargs):
    return {"reply": f"[local placeholder reply] Q: {user_query}", "prompt": prompt}

import pathlib
import re

p = pathlib.Path("interfaces/adapter_webhook.py")
s = p.read_text(encoding="utf-8")
orig = s


# 1) убедимся, что импорты есть (requests, yaml, pathlib)
def ensure_import(s: str, name: str) -> str:
    if f"import {name}" in s:
        return s
    # вставим после блока импортов
    lines = s.splitlines(True)
    idx = 0
    for i, l in enumerate(lines):
        if l.startswith(("from ", "import ")):
            idx = i + 1
        elif l.strip():
            break
    lines.insert(idx, f"import {name}\n")
    return "".join(lines)


for mod in ("requests", "yaml", "pathlib"):
    s = ensure_import(s, mod)

# 2) блок хелперов
helpers = r"""
# ---- LLM health helpers (autogen) -------------------------------------------
def _load_llm_cfg():
    import os, yaml, pathlib
    base = os.getenv("LLM_BASE")
    model = os.getenv("NOMIS_MODEL")
    if not base or not model:
        cfg_path = pathlib.Path(__file__).resolve().parents[1] / "config" / "config" / "service_config.yaml"
        if cfg_path.exists():
            with open(cfg_path, "r", encoding="utf-8") as f:
                cfg = yaml.safe_load(f)
            base = base or cfg.get("service", {}).get("llm_url")
            model = model or cfg.get("service", {}).get("model_name")
    return (base or "http://127.0.0.1:8010/v1"), (model or "nomis")

def llm_quick_ping(timeout=15):
    import requests
    base, model = _load_llm_cfg()
    url = f"{base.rstrip('/')}/chat/completions"
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "ping"}],
        "max_tokens": 1,
        "temperature": 0,
        "stream": False,
        "stop": ["</s>", "\\n\\n", "<|im_end|>"]
    }
    r = requests.post(url, json=payload, timeout=timeout)
    r.raise_for_status()
    return True
"""

if "def llm_quick_ping(" not in s:
    # вставим helpers прямо перед определением /models/health (если есть), иначе в конец
    m = re.search(r"@health_router\.get\([\"']/models/health[\"']\)", s)
    if m:
        s = s[: m.start()] + helpers + "\n" + s[m.start() :]
    else:
        s = s.rstrip() + "\n\n" + helpers + "\n"

if s != orig:
    p.with_suffix(".py.bak_llmhelpers").write_text(orig, encoding="utf-8")
    p.write_text(s, encoding="utf-8")
    print("[ok] inserted llm helpers into interfaces/adapter_webhook.py")
else:
    print("[i] helpers already present; no changes")

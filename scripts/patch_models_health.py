import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
t = ROOT / "interfaces" / "adapter_webhook.py"
if not t.exists():
    c = list(ROOT.rglob("adapter_webhook.py"))
    if not c:
        print("[!] adapter_webhook.py не найден")
        sys.exit(2)
    t = c[0]
src = t.read_text(encoding="utf-8")


def ensure_imports(s: str) -> str:
    add = []
    for imp in ("requests", "yaml", "pathlib"):
        if f"import {imp}" not in s:
            add.append(f"import {imp}\n")
    if not add:
        return s
    lines = s.splitlines(True)
    idx = 0
    for i, l in enumerate(lines):
        if l.startswith(("from ", "import ")):
            idx = i + 1
        elif l.strip():
            break
    return "".join(lines[:idx]) + "".join(add) + "".join(lines[idx:])


src = ensure_imports(src)
helpers = r"""
# ---- LLM health helpers (autogen) -------------------------------------------
def _load_llm_cfg():
    import os, yaml, pathlib
    base = os.getenv("LLM_BASE"); model = os.getenv("NOMIS_MODEL")
    if base and model: return base, model
    cfg_path = pathlib.Path(__file__).resolve().parents[1] / "config" / "config" / "service_config.yaml"
    if cfg_path.exists():
        with open(cfg_path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
        base = cfg.get("service",{}).get("llm_url") or base
        model = cfg.get("service",{}).get("model_name") or model
    return (base or "http://127.0.0.1:8010/v1"), (model or "nomis")
def llm_quick_ping(timeout=15):
    import requests
    base, model = _load_llm_cfg()
    url = f"{base.rstrip('/')}/chat/completions"
    payload = {"model": model,"messages":[{"role":"user","content":"ping"}],
               "max_tokens":1,"temperature":0,"stream":False,
               "stop":["</s>","\\n\\n","<|im_end|>"]}
    r = requests.post(url, json=payload, timeout=timeout); r.raise_for_status(); return True
"""
if "def llm_quick_ping(" not in src:
    src = re.sub(
        r"(app\s*=\s*FastAPI\(\s*\).*\n)", r"\1" + helpers + "\n", src, count=1, flags=re.DOTALL
    )
pat = re.compile(
    r"@app\.get\([\"']/models/health[\"']\)\s*def\s+\w+\([^)]*\):\s*\n(?:\s.*\n)+", re.M
)
repl = """@app.get("/models/health")
def models_health():
    try:
        llm_quick_ping(timeout=15)
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}\n"""
src = pat.sub(repl, src, count=1) if pat.search(
    src) else (src.rstrip() + "\n\n" + repl)
t.with_suffix(".py.bak").write_text(
    t.read_text(encoding="utf-8"), encoding="utf-8")
t.write_text(src, encoding="utf-8")
print(f"[ok] Patched health in: {t}")

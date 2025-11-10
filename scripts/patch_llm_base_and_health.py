import pathlib
import re

root = pathlib.Path(__file__).resolve().parents[1]

# ---- A) core/model_adapter.py ----
mp = root / "core" / "model_adapter.py"
ms = mp.read_text(encoding="utf-8")

# (1) self.base -> гарантированно с /v1
ms = re.sub(
    r"(self\.base\s*=\s*base[^\n]*\n)",
    r"\1"
    r"        self.base = self.base.rstrip('/')\n"
    r"        if not self.base.endswith('/v1'):\n"
    r"            self.base += '/v1'\n",
    ms,
    count=1,
)

# (2) _get/_post оставляем как есть, но вызовы переводим на короткие пути
ms = re.sub(r"_post\(\"/v1/chat/completions\"",
            r"_post(\"/chat/completions\"", ms)
ms = re.sub(
    r"url = f\"{self\.base}/v1/chat/completions\"", r"url = f\"{self.base}/chat/completions\"", ms
)
ms = re.sub(r"_get\(\"/v1/models\"\)", r"_get(\"/models\")", ms)

mp.write_text(ms, encoding="utf-8")

# ---- B) interfaces/adapter_webhook.py ----
ap = root / "interfaces" / "adapter_webhook.py"
s = ap.read_text(encoding="utf-8")

# (1) _load_llm_cfg() -> вернуть base_api с /v1 на конце
s = re.sub(
    r"def _load_llm_cfg\(\):[\s\S]*?return[^\n]*\n",
    (
        "def _load_llm_cfg():\n"
        '    base = os.getenv("LLM_URL") or os.getenv("OPENAI_BASE_URL") or os.getenv("LLM_BASE")\n'
        '    model = os.getenv("NOMIS_MODEL")\n'
        '    cfg_path = pathlib.Path(__file__).resolve().parents[1] / "config" / "service_config.yaml"\n'
        "    if (not base or not model) and cfg_path.exists():\n"
        "        try:\n"
        '            cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}\n'
        "        except Exception:\n"
        "            cfg = {}\n"
        '        svc = cfg.get("service", {}) or {}\n'
        '        base = base or svc.get("llm_url")\n'
        '        model = model or svc.get("model_name")\n'
        "    base = (base or \"http://127.0.0.1:8010/v1\").rstrip('/')\n"
        "    if not base.endswith('/v1'):\n"
        "        base += '/v1'\n"
        '    return base, (model or "nomis")\n'
    ),
    s,
    count=1,
)

# (2) llm_quick_ping -> быстрый GET /models (5s), без двойного /v1
s = re.sub(
    r"\ndef\s+llm_quick_ping\s*\([^\)]*\):[\s\S]*?(?=\n@\w|\ndef\s+|\Z)",
    (
        "\n"
        "def llm_quick_ping(timeout=5):\n"
        "    import requests\n"
        "    base, _ = _load_llm_cfg()\n"
        '    url = f"{base}/models"\n'
        "    r = requests.get(url, timeout=timeout)\n"
        "    r.raise_for_status()\n"
        "    return True\n"
    ),
    s,
)

# (3) На всякий: если где-то остались прямые /v1/ в health-хэндлере — уберём
s = s.replace(
    "/v1/models", "/models").replace("/v1/chat/completions", "/chat/completions")

ap.write_text(s, encoding="utf-8")

print("[ok] unified LLM base (/v1) + fast health")

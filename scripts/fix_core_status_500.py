import pathlib
import re
import textwrap

ap = pathlib.Path("interfaces/adapter_webhook.py")
s = ap.read_text(encoding="utf-8")
orig = s

# 1) Гарантируем ROOT
if "ROOT =" not in s:
    s = s.replace(
        "app = FastAPI()",
        "app = FastAPI()\nimport pathlib\nROOT = pathlib.Path(__file__).resolve().parents[1]",
    )

# 2) Нормализуем _load_llm_cfg (env → config → дефолт). Возвращаем base_url (без лишних /) и model.
s = re.sub(
    r"def _load_llm_cfg\([^\)]*\):[\s\S]*?^\s*return .*$",
    textwrap.dedent(r"""
    def _load_llm_cfg():
        import os, yaml
        base = os.getenv("LLM_URL") or os.getenv("OPENAI_BASE_URL") or os.getenv("LLM_BASE")
        model = os.getenv("NOMIS_MODEL")
        cfg_path = ROOT / "config" / "service_config.yaml"
        cfg = {}
        if cfg_path.exists():
            try:
                cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
            except Exception:
                cfg = {}
        svc = cfg.get("service", {}) or {}
        base = (base or svc.get("llm_url") or "http://127.0.0.1:8010/v1").strip().rstrip("/")
        # требуем /v1 на конце
        if not base.endswith("/v1"):
            base = base + "/v1"
        model = (model or svc.get("model_name") or "nomis").strip()
        return base, model
    """).strip(),  # noqa
    s,
    flags=re.M,
)

# 3) Переписываем /core/status: никакого 500 — всегда JSON с ok и error при сбое.
core_pat = re.compile(
    r"@core_router\.get\(\"/status\"\)[\s\S]*?^\s*return\s+{[\s\S]*?}\s*$", re.M)
block = textwrap.dedent("""
@core_router.get("/status")
def core_status():
    import os, time
    try:
        base, model = _load_llm_cfg()
        cfg_path = ROOT / "config" / "service_config.yaml"
        return {
            "ok": True,
            "service": "nomis-web",
            "pid": os.getpid(),
            "cwd": str(ROOT),
            "time": int(time.time()),
            "llm": {"base_url": base, "model": model},
            "config": {"service_config_yaml": str(cfg_path), "exists": cfg_path.exists()}
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}
""").strip()

if core_pat.search(s):
    s = core_pat.sub(block, s)
else:
    # если ручки нет — создадим её (и сам core_router при необходимости)
    if "core_router = APIRouter" not in s:
        s = s.replace(
            "app = FastAPI()", 'app = FastAPI()\ncore_router = APIRouter(prefix="/core")')
    s += "\n\n" + block + "\n"

# 4) Убедимся, что include_router(core_router) есть в конце файла
if "app.include_router(core_router)" not in s:
    s += "\napp.include_router(core_router)\n"

ap.write_text(s, encoding="utf-8")
print("[ok] adapter_webhook.py hardened")

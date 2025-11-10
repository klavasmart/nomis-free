import pathlib
import re

ap = pathlib.Path("interfaces/adapter_webhook.py")
s = ap.read_text(encoding="utf-8")

# гарантируем ROOT
if "ROOT =" not in s:
    s = s.replace(
        "app = FastAPI()",
        "app = FastAPI()\nimport pathlib\nROOT = pathlib.Path(__file__).resolve().parents[1]",
    )

# вставим/обновим _load_thresholds()
pat = re.compile(
    r"\ndef\s+_load_thresholds\s*\(\)\s*:[\s\S]*?(?=\n@\w|\napp\.include_router|\Z)", re.M
)
block = """
def _load_thresholds():
    import yaml
    p = ROOT / "config" / "thresholds.yaml"
    d = {}
    if p.exists():
        try:
            d = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        except Exception:
            d = {}
    # жёсткие дефолты
    d.setdefault("fast_path_max_chars", 64)
    d.setdefault("search_top_k", 4)
    d.setdefault("max_hit_chars", 400)
    d.setdefault("heavy_keywords", ["план","архитектур","архитектура","пайплайн","pipeline","rag","метрик","метрики","metrics","проект"])
    return d
"""
if pat.search(s):
    s = pat.sub("\n" + block + "\n", s)
else:
    # добавим перед первыми маршрутами
    insert_at = s.find("\n@")
    s = s[:insert_at] + "\n" + block + "\n" + s[insert_at:]

# /core/thresholds для отладки
if '@core_router.get("/thresholds")' not in s:
    # если core_router нет — добавим
    if "core_router = APIRouter" not in s:
        s = s.replace(
            "app = FastAPI()", 'app = FastAPI()\ncore_router = APIRouter(prefix="/core")')
    s += """
@core_router.get("/thresholds")
def core_thresholds():
    try:
        return {"ok": True, "thresholds": _load_thresholds()}
    except Exception as e:
        return {"ok": False, "error": str(e)}
"""

# ensure include_router(core_router)
if "app.include_router(core_router)" not in s:
    s += "\napp.include_router(core_router)\n"

ap.write_text(s, encoding="utf-8")
print("[ok] adapter_webhook: thresholds loader + /core/thresholds")

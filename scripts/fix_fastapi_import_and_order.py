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
orig = src


def ensure_fastapi_imports(s: str) -> str:
    # есть ли строка "from fastapi import ..."
    m = re.search(r"^from\s+fastapi\s+import\s+([^\n]+)$", s, flags=re.M)
    if m:
        names = [v.strip() for v in m.group(1).split(",")]
        need = False
        if "FastAPI" not in names:
            names.append("FastAPI")
            need = True
        if "APIRouter" not in names:
            names.append("APIRouter")
            need = True
        if need:
            s = re.sub(
                r"^from\s+fastapi\s+import\s+[^\n]+$",
                "from fastapi import " + ", ".join(sorted(set(names))),
                s,
                count=1,
                flags=re.M,
            )
        return s
    # может быть "import fastapi" без FastAPI-импорта
    if "import fastapi" in s and "FastAPI(" in s:
        s = re.sub(
            r"(^import fastapi[^\n]*\n)",
            r"\1from fastapi import FastAPI, APIRouter\n",
            s,
            count=1,
            flags=re.M,
        )
        return s
    # вообще нет импортов fastapi — добавим в самый верх
    return "from fastapi import FastAPI, APIRouter\n" + s


def insert_after_imports(s: str, block: str) -> str:
    lines = s.splitlines(True)
    idx = 0
    for i, l in enumerate(lines):
        if l.startswith(("from ", "import ")):
            idx = i + 1
        elif l.strip():
            break
    lines.insert(idx, block)
    return "".join(lines)


# 1) гарантируем нужные импорты
src = ensure_fastapi_imports(src)

# 2) гарантируем наличие health_router
if "health_router = APIRouter()" not in src:
    src = insert_after_imports(src, "health_router = APIRouter()\n")

# 3) если где-то декоратор ещё привязан к app — переведём его на router
src = re.sub(
    r"@\s*app\.get\(\s*[\"']/models/health[\"']\s*\)", '@health_router.get("/models/health")', src
)

# 4) гарантируем app = FastAPI() и include_router сразу после него
if "app = FastAPI" not in src:
    src = insert_after_imports(
        src, "app = FastAPI()\napp.include_router(health_router)\n")
else:
    # убедимся, что include_router стоит после объявления app
    # найдём позицию app = FastAPI(…)
    m = re.search(r"app\s*=\s*FastAPI\([^\)]*\)\s*", src)
    if m and "include_router(health_router)" not in src[m.end() : m.end() + 200]:
        # вставим сразу после app
        src = src[: m.end()] + \
                          "\napp.include_router(health_router)\n" + \
                                                src[m.end() :]

# 5) если по какой-то причине блок с обработчиком health отсутствует — добавим безопасный
if "/models/health" not in src:
    block = """
@health_router.get("/models/health")
def models_health():
    try:
        llm_quick_ping(timeout=15)
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}
"""
    src = src.rstrip() + "\n" + block + "\n"

if src != orig:
    t.with_suffix(".py.bak_fixfastapi").write_text(orig, encoding="utf-8")
    t.write_text(src, encoding="utf-8")
    print(f"[ok] FastAPI/APIRouter imports & order fixed: {t}")
else:
    print("[i] No changes required")

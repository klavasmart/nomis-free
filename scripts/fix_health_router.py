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


def ensure_import(s: str, name: str, from_fastapi=False) -> str:
    if from_fastapi:
        # добавим APIRouter в существующую строку импорта fastapi
        if re.search(r"from\s+fastapi\s+import\s+.*\bAPIRouter\b", s):
            return s
        if re.search(r"from\s+fastapi\s+import\s+.+", s):
            s = re.sub(
                r"(from\s+fastapi\s+import\s+)([^\n]+)",
                lambda m: m.group(1) + m.group(2).strip() + ", APIRouter",
                s,
                count=1,
            )
            return s
        # если импорта fastapi по именам нет — добавим
        s = "from fastapi import APIRouter\n" + s
        return s
    else:
        if f"import {name}" in s:
            return s
        # вставим импорт после первых импортов
        lines = s.splitlines(True)
        idx = 0
        for i, l in enumerate(lines):
            if l.startswith(("from ", "import ")):
                idx = i + 1
            elif l.strip():
                break
        return "".join(lines[:idx]) + f"import {name}\n" + "".join(lines[idx:])


# 1) гарантируем APIRouter/requests/yaml/pathlib
src = ensure_import(src, "APIRouter", from_fastapi=True)
for m in ("requests", "yaml", "pathlib"):
    src = ensure_import(src, m, from_fastapi=False)

# 2) гарантируем наличие health_router = APIRouter()
if "health_router = APIRouter()" not in src:
    # вставим под импортами
    lines = src.splitlines(True)
    idx = 0
    for i, l in enumerate(lines):
        if l.startswith(("from ", "import ")):
            idx = i + 1
        elif l.strip():
            break
    lines.insert(idx, "health_router = APIRouter()\n")
    src = "".join(lines)

# 3) переведём декоратор /models/health на health_router
src = re.sub(
    r"@\s*app\.get\(\s*[\"']/models/health[\"']\s*\)", '@health_router.get("/models/health")', src
)

# 4) если ранее не было роута — добавим наш безопасный вариант (через llm_quick_ping)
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
    # добавим перед любым include_router или в конец
    if "include_router(" in src:
        src = re.sub(
            r"(include_router\([^\)]*\).*)", block + r"\n\1", src, count=1, flags=re.DOTALL
        )
    else:
        src = src.rstrip() + "\n\n" + block + "\n"

# 5) после первой строки вида "app = FastAPI(" добавим include_router, если его нет
if "app = FastAPI" in src and "include_router(health_router)" not in src:
    src = re.sub(
        r"(app\s*=\s*FastAPI\([^\)]*\)\s*)",
        r"\1\napp.include_router(health_router)\n",
        src,
        count=1,
    )

# 6) если в файле вообще нет app = FastAPI, создадим минимальный, чтобы сервис не падал
if "app = FastAPI" not in src:
    src = ensure_import(src, "FastAPI", from_fastapi=True)
    src = "app = FastAPI()\n" + "app.include_router(health_router)\n" + src

if src != orig:
    t.with_suffix(".py.bak3").write_text(orig, encoding="utf-8")
    t.write_text(src, encoding="utf-8")
    print(f"[ok] Converted health to APIRouter and included it: {t}")
else:
    print("[i] No changes applied; file already OK")

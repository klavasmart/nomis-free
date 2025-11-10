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

s = t.read_text(encoding="utf-8")
orig = s


def ensure_top_import(s: str) -> str:
    hdr = "from fastapi import FastAPI, APIRouter\n"
    if not s.lstrip().startswith("from fastapi import FastAPI"):
        # не дублируем, если уже есть другой импорт fastapi ниже
        if "from fastapi import" not in s:
            s = hdr + s
    return s


def ensure_app(s: str) -> str:
    if re.search(r"^\s*app\s*=\s*FastAPI\(", s, flags=re.M):
        return s
    # вставим сразу после блока импортов
    lines = s.splitlines(True)
    idx = 0
    for i, l in enumerate(lines):
        if l.startswith(("from ", "import ")):
            idx = i + 1
        elif l.strip():
            break
    lines.insert(idx, "app = FastAPI()\n")
    return "".join(lines)


def ensure_health_router(s: str) -> str:
    if re.search(r"^\s*health_router\s*=\s*APIRouter\(\)\s*$", s, flags=re.M):
        return s
    # вставим сразу после app = FastAPI(...)
    m = re.search(r"^\s*app\s*=\s*FastAPI\([^\n]*\)\s*$", s, flags=re.M)
    if m:
        pos = m.end()
        s = s[:pos] + "\nhealth_router = APIRouter()\n" + s[pos:]
        return s
    # на всякий случай в самый верх после импортов
    lines = s.splitlines(True)
    idx = 0
    for i, l in enumerate(lines):
        if l.startswith(("from ", "import ")):
            idx = i + 1
        elif l.strip():
            break
    lines.insert(idx, "health_router = APIRouter()\n")
    return "".join(lines)


def fix_include_router(s: str) -> str:
    # вырезаем все include_router(health_router)
    s_wo = re.sub(
        r"^\s*app\.include_router\(\s*health_router\s*\)\s*$", "", s, flags=re.M)
    # вставим один include сразу после объявления health_router
    m = re.search(r"^\s*health_router\s*=\s*APIRouter\(\)\s*$",
                  s_wo, flags=re.M)
    if m:
        insert_pos = m.end()
        s_wo = s_wo[:insert_pos] + \
            "\napp.include_router(health_router)\n" + s_wo[insert_pos:]
    else:
        # если по какой-то причине не нашли — вставим после app
        m2 = re.search(
            r"^\s*app\s*=\s*FastAPI\([^\n]*\)\s*$", s_wo, flags=re.M)
        if m2:
            insert_pos = m2.end()
            s_wo = s_wo[:insert_pos] + \
                "\napp.include_router(health_router)\n" + s_wo[insert_pos:]
    return s_wo


s = ensure_top_import(s)
s = ensure_app(s)
s = ensure_health_router(s)
s = fix_include_router(s)

if s != orig:
    t.with_suffix(".py.bak_order").write_text(orig, encoding="utf-8")
    t.write_text(s, encoding="utf-8")
    print(f"[ok] header order repaired: {t}")
else:
    print("[i] header already OK")

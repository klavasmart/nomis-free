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
snippet = (
    "## autogen: safe lazy import for schedule_response\n"
    "def _import_schedule_response():\n"
    "    try:\n"
    "        from core.response_scheduler import schedule_response as _sr\n"
    "        return _sr\n"
    "    except Exception as e:\n"
    "        def _stub(*args, **kwargs):\n"
    '            return {"status":"skipped","error":str(e)}\n'
    "        return _stub\n"
    "schedule_response = _import_schedule_response()\n"
)
pat = re.compile(
    r"from\s+core\.response_scheduler\s+import\s+schedule_response\s*\n")
if pat.search(src):
    src = pat.sub(snippet, src, count=1)
elif "schedule_response = _import_schedule_response()" not in src:
    lines = src.splitlines(True)
    idx = 0
    for i, l in enumerate(lines):
        if l.startswith(("from ", "import ")):
            idx = i + 1
        elif l.strip():
            break
    src = "".join(lines[:idx]) + snippet + "".join(lines[idx:])
t.with_suffix(".py.bak2").write_text(
    t.read_text(encoding="utf-8"), encoding="utf-8")
t.write_text(src, encoding="utf-8")
print(f"[ok] Patched scheduler import in: {t}")

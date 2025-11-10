import pathlib
import re

p = pathlib.Path("interfaces/adapter_webhook.py")
s = p.read_text(encoding="utf-8")
orig = s

# 1) убрать все существующие include_router(health_router)
s = re.sub(r"^\s*app\.include_router\(\s*health_router\s*\)\s*$",
           "", s, flags=re.M)

# 2) добавить один include в самый конец файла
s = s.rstrip() + "\n\napp.include_router(health_router)\n"

if s != orig:
    p.with_suffix(".py.bak_includemove").write_text(orig, encoding="utf-8")
    p.write_text(s, encoding="utf-8")
    print("[ok] moved include_router to file end")
else:
    print("[i] no changes")

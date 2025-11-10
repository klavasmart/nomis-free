#!/usr/bin/env python3
"""
Автопатч Nomis-сервиса: подключает роутер /sessions ко включаемому FastAPI-приложению.

Ищет кандидатов:
  - interfaces/nomis_real_service.py
  - interfaces/nomis_service.py

Делает две операции (если их ещё нет):
  1) Добавляет импорт:
       from interfaces.sessions_router import router as sessions_router
  2) Вставляет после создания FastAPI-приложения:
       <APPVAR>.include_router(sessions_router)

Создаёт резервные копии *.bak. Идempotent — повторный запуск не дублирует вставки.

Запуск из корня проекта:
  python3 scripts/patch_add_sessions_router.py

После патча перезапусти веб:
  ./bin/nomisctl restart   # или твоя команда

Проверка:
  curl -s http://127.0.0.1:8090/openapi.json | jq -r '.paths | keys[]' | grep '^/sessions'
  curl -s http://127.0.0.1:8090/sessions/stats | jq .
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(".").resolve()
CANDIDATES = [
    ROOT / "interfaces" / "nomis_real_service.py",
    ROOT / "interfaces" / "nomis_service.py",
]
IMPORT_LINE = "from interfaces.sessions_router import router as sessions_router\n"

APP_ASSIGN_RX = re.compile(
    r"^(\s*)([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*FastAPI\s*\(.*?\)\s*$", re.MULTILINE
)


def patch_file(p: Path) -> bool:
    if not p.exists():
        return False
    s = p.read_text(encoding="utf-8")
    changed = False

    # 1) импорт
    if "sessions_router" not in s:
        # вставим импорт после последнего импорт-блока
        m = None
        for m in re.finditer(r"^(?:from\s+\S+\s+import\s+\S+|import\s+\S+).*$", s, re.MULTILINE):
            pass
        insert_pos = m.end() if m else 0
        s = s[:insert_pos] + ("\n" if insert_pos else "") + \
                              IMPORT_LINE + s[insert_pos:]
        changed = True

    # 2) include_router после FastAPI(<...>)
    if "include_router(sessions_router)" not in s:
        m = APP_ASSIGN_RX.search(s)
        if not m:
            print(f"[WARN] {p}: не найдено выражение создания FastAPI(app)")
        else:
            indent, appvar = m.group(1), m.group(2)
            injection = f"\n{indent}{appvar}.include_router(sessions_router)\n"
            insert_pos = m.end()
            s = s[:insert_pos] + injection + s[insert_pos:]
            changed = True

    if changed:
        bak = p.with_suffix(p.suffix + ".bak")
        if not bak.exists():
            # временно положим текущую версию (до перезаписи)
            bak.write_text(s, encoding="utf-8")
            # Перепутали порядок? Исправим: bak должен хранить старое содержимое
            bak.write_text(open(p, encoding="utf-8").read(), encoding="utf-8")
        # теперь пишем новую версию
        p.write_text(s, encoding="utf-8")
        print(f"[OK] Patched {p}")
    else:
        print(f"[SKIP] {p}: уже подключён /sessions")
    return changed


def main():
    any_changed = False
    for p in CANDIDATES:
        changed = patch_file(p)
        any_changed = any_changed or changed
    if not any_changed:
        print("Нет изменений. Возможно, сервис использует другой файл или /sessions уже подключён.")
        print(
            "Подсказка: посмотри заголовок openapi.info.version и найди его в коде, чтобы понять, какой модуль в проде."
        )


if __name__ == "__main__":
    main()

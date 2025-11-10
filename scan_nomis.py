#!/usr/bin/env python3
"""
scan_nomis.py — быстрый оффлайн-сканер репозитория Nomis.

Цель: пройтись по дереву проекта и проверить наличие ключевых файлов,
эндпоинтов, паттернов (SQLite FTS5, FAISS, llama_cpp.server, SSE, метрики),
конфигов и переменных окружения. Выводит краткий отчёт в консоль и (по желанию)
в JSON.

Пример:
  python3 scan_nomis.py                 # скан текущей директории
  python3 scan_nomis.py --root ..       # явный путь к корню проекта
  python3 scan_nomis.py --json out.json # параллельно сохранить JSON-отчёт
  python3 scan_nomis.py --only-missing  # печатать только недостающие элементы
  python3 scan_nomis.py --strict        # exit 1, если важное не найдено

Скан без внешних зависимостей; работает на CPython 3.8+.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

# ------------------------- Конфигурация сканера ------------------------- #

# Ключевые ожидаемые пути (из архитектурной карты)
REQUIRED_PATHS: list[tuple[str, str]] = [
    ("core/architect_grain.py", "Инициализация ядра"),
    ("core/response_scheduler.py", "Планировщик ответов"),
    ("core/deepecho.py", "Промпт-конструктор deepecho"),
    ("core/model_adapter.py", "Адаптер модели (OpenAI API совместимый)"),
    ("core/reflection.py", "Пост-обработка (reflection)"),
    ("core/memory_maintainer.py", "Память: менеджер (MemoryMaintainer)"),
    ("core/memory_proxy.py", "Память: прокси (опционально)"),
    ("core/session.py", "Сессии/саммари"),
    ("core/persona.yaml", "Персона: конфиг"),
    ("core/persona_meta.json", "Персона: мета"),
    ("core/persona.schema.json", "Персона: схема"),
    ("core/self_training.py", "Self-training (опционально)"),
    ("core/self_audit.py", "Self-audit (опционально)"),
    ("core/integrity_check.py", "Проверка целостности"),
    ("interfaces/nomis_service.py", "Основной web-сервис"),
    ("interfaces/adapter_webhook.py", "Вебхук-адаптер (legacy)"),
    ("interfaces/adapter_telegram.py", "Telegram-адаптер"),
    ("interfaces/adapter_voice.py", "Voice-адаптер (заготовка)"),
    ("storage/entries.jsonl", "Лента истины (jsonl)"),
    ("memory/retrieval.sqlite", "SQLite-индекс (FTS5)"),
    ("memory/retrieval_index.faiss", "FAISS-индекс"),
    ("memory/retrieval_meta.json", "FAISS-мета"),
    ("memory/short_term.json", "Краткосрочная память"),
    ("memory/macro_summaries.json", "Макро-саммари"),
    ("config/service_config.yaml", "Конфиг сервиса"),
    ("config/thresholds.yaml", "Пороги fast/heavy, лимиты RAG"),
    ("observability/structured_logging.py", "Структурированные логи"),
    ("observability/metrics_exporter.py", "Метрики Prometheus"),
    ("observability/grafana", "Grafana дашборды (каталог)"),
    ("web/chat.html", "Мини-чат UI (html)"),
    ("web/chat.js", "Мини-чат UI (js)"),
    ("web/chat.css", "Мини-чат UI (css)"),
    ("cli/nomisctl", "CLI-утилита nomisctl"),
    ("cli/commands", "CLI-команды (каталог)"),
    ("snapshots", "Снапшоты экосистемы (каталог)"),
]

# Эндпоинты/контракты API, которые ищем в коде
ENDPOINT_PATTERNS: list[tuple[str, str]] = [
    (
        r"(?:@app\.(?:get|post)\(|route\()[\s\S]*?['\"]/models/health['\"]",
        "Endpoint /models/health",
    ),
    (r"['\"]/core/status['\"]", "Endpoint /core/status (literal)"),
    (r"(?:@app\.(?:post|get)\(|route\()[\s\S]*?['\"]/process['\"]",
     "Endpoint /process"),
    (r"['\"]/process/sse['\"]", "Endpoint /process/sse (literal)"),
    (r"['\"]/memory/search['\"]", "Endpoint /memory/search"),
    (r"['\"]/memory/recent['\"]", "Endpoint /memory/recent"),
    (r"['\"]/memory/append['\"]", "Endpoint /memory/append"),
]

# Общие паттерны по технологиям/фичам
TECH_PATTERNS: list[tuple[str, str]] = [
    (r"llama_cpp\.server", "llama_cpp.server (запуск/упоминание)"),
    (
        r"--model_alias\s+nomis|\bNOMIS_MODEL\b|model_alias\s*=\s*['\"]nomis['\"]",
        "alias модели 'nomis'",
    ),
    (r"127\.0\.0\.1\s*:\s*8010|LLM_URL|/v1/chat/completions",
     "локальный LLM URL/порт/API"),
    (r"text/event-stream|EventSource\(|SSE", "SSE/стрим"),
    (r"VIRTUAL\s+TABLE[\s\S]{0,200}USING\s+fts5|\bfts5\b\s*\(", "SQLite FTS5"),
    (r"\bbm25\s*\(", "bm25()"),
    (r"\bfaiss\b", "FAISS"),
    (r"retrieval_index\.faiss", "FAISS индекс-файл"),
    (r"prometheus_client|\/metrics|Prometheus", "Метрики Prometheus"),
    (r"structured_logging|jsonlogger", "Структурные логи"),
    (r"_is_echo|is_echo|anti-echo", "Анти-эхо"),
    (r"outline|fallback", "Outline/fallback"),
    (r"nginx|proxy_buffering\s+off;|proxy_read_timeout", "Nginx reverse-proxy"),
    (r"nomis-ecosystem-snapshot\.sh|snapshots/eco_", "Снапшот-скрипт"),
]

# Имена переменных окружения
ENV_VARS = ["LLM_URL", "NOMIS_MODEL", "NOMIS_PORT"]

# Какие расширения файлов считаем текстовыми для grep-поиска
TEXT_EXTS = {
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".css",
    ".html",
    ".md",
    ".rst",
    ".yaml",
    ".yml",
    ".json",
    ".conf",
    ".ini",
    ".service",
    ".sh",
    ".env",
    ".sql",
    ".cfg",
    ".toml",
    ".nginx",
    ".txt",
    ".pyi",
}

# Исключаемые директории
EXCLUDE_DIRS = {
    ".git",
    "node_modules",
    "venv",
    ".venv",
    "__pycache__",
    "dist",
    "build",
    "models",
    "logs",
    "snapshots/.cache",
    ".mypy_cache",
    ".pytest_cache",
    ".idea",
    ".vscode",
    "artifacts",
}

# ---------------------------- Модель результата ------------------------- #


@dataclass
class Finding:
    key: str
    description: str
    present: bool
    locations: list[str]


@dataclass
class Report:
    root: str
    files: list[Finding]
    endpoints: list[Finding]
    tech: list[Finding]
    envvars: list[Finding]

    def to_dict(self) -> dict:
        return {
            "root": self.root,
            "files": [asdict(f) for f in self.files],
            "endpoints": [asdict(f) for f in self.endpoints],
            "tech": [asdict(f) for f in self.tech],
            "envvars": [asdict(f) for f in self.envvars],
        }


# ---------------------------- Вспомогательные функции ------------------- #


def is_text_file(p: Path) -> bool:
    if not p.is_file():
        return False
    return p.suffix.lower() in TEXT_EXTS


def walk_text_files(root: Path) -> list[Path]:
    out: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        # Фильтрация каталогов на месте
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
        for fn in filenames:
            p = Path(dirpath) / fn
            if is_text_file(p):
                out.append(p)
    return out


def grep_regex(root: Path, pattern: str) -> list[str]:
    """Ищет regex во всех текстовых файлах; возвращает список "file:lineno:line"."""
    rx = re.compile(pattern, re.IGNORECASE | re.MULTILINE)
    hits: list[str] = []
    for p in walk_text_files(root):
        try:
            with p.open("r", encoding="utf-8", errors="ignore") as f:
                for i, line in enumerate(f, 1):
                    if rx.search(line):
                        hits.append(f"{p}:{i}:{line.strip()}")
        except Exception:
            # не текст/нет доступа — пропускаем
            continue
    return hits


def color(s: str, code: str) -> str:
    if sys.stdout.isatty():
        return f"\033[{code}m{s}\033[0m"
    return s


def GREEN(s):
    return color(s, "32")


def RED(s):
    return color(s, "31")


def CYAN(s):
    return color(s, "36")


def BOLD(s):
    return color(s, "1")


# ---------------------------- Основная логика --------------------------- #


def check_files(root: Path) -> list[Finding]:
    out: list[Finding] = []
    for rel, desc in REQUIRED_PATHS:
        p = root / rel
        present = p.exists()
        out.append(Finding(rel, desc, present, [str(p)] if present else []))
    return out


def check_patterns(root: Path, patterns: list[tuple[str, str]], prefix: str) -> list[Finding]:
    out: list[Finding] = []
    for i, (rx, desc) in enumerate(patterns, 1):
        key = f"{prefix}{i:02d}"
        hits = grep_regex(root, rx)
        out.append(Finding(key, desc, bool(hits), hits))
    return out


def check_env_vars(root: Path, names: list[str]) -> list[Finding]:
    out: list[Finding] = []
    for name in names:
        # Ищем упоминания переменной окружения в конфиге/коде/.env*
        rx = rf"\b{name}\b"
        hits = grep_regex(root, rx)
        out.append(Finding(name, f"ENV {name}", bool(hits), hits))
    return out


def print_report(rep: Report, only_missing: bool = False) -> None:
    def section(title: str):
        print(BOLD(CYAN(f"\n== {title} ==")))

    def line(f: Finding):
        mark = GREEN("✅") if f.present else RED("❌")
        print(f" {mark} {f.description} [{f.key}]")
        if f.present and not only_missing:
            # печатаем только первые 3 попадания для компактности
            for loc in f.locations[:3]:
                print(f"    ↳ {loc}")
        if not f.present:
            print("    ↳ не найдено")

    section("Файлы и каталоги")
    for f in rep.files:
        if only_missing and f.present:
            continue
        line(f)

    section("Эндпоинты/контракты API")
    for f in rep.endpoints:
        if only_missing and f.present:
            continue
        line(f)

    section("Технологические паттерны")
    for f in rep.tech:
        if only_missing and f.present:
            continue
        line(f)

    section("Переменные окружения")
    for f in rep.envvars:
        if only_missing and f.present:
            continue
        line(f)

    # Краткая сводка
    total = len(rep.files) + len(rep.endpoints) + \
                len(rep.tech) + len(rep.envvars)
    found = sum(int(f.present)
                for f in rep.files + rep.endpoints + rep.tech + rep.envvars)
    print(BOLD(CYAN(f"\nИТОГО: найдено {found}/{total}")))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Сканер проекта Nomis")
    ap.add_argument("--root", default=".",
                    help="Корень проекта (по умолчанию '.')")
    ap.add_argument("--json", dest="json_path", default=None,
                    help="Путь для JSON-отчёта")
    ap.add_argument(
        "--only-missing", action="store_true", help="Печатать только недостающие элементы"
    )
    ap.add_argument(
        "--strict", action="store_true", help="Выход с кодом 1, если важные элементы не найдены"
    )
    args = ap.parse_args(argv)

    root = Path(args.root).resolve()
    if not root.exists():
        print(RED(f"Путь не существует: {root}"))
        return 2

    files = check_files(root)
    endpoints = check_patterns(root, ENDPOINT_PATTERNS, prefix="ep_")
    tech = check_patterns(root, TECH_PATTERNS, prefix="tech_")
    envvars = check_env_vars(root, ENV_VARS)

    rep = Report(str(root), files, endpoints, tech, envvars)

    print_report(rep, only_missing=args.only_missing)

    if args.json_path:
        try:
            with open(args.json_path, "w", encoding="utf-8") as f:
                json.dump(rep.to_dict(), f, ensure_ascii=False, indent=2)
            print(GREEN(f"\nJSON-отчёт сохранён в {args.json_path}"))
        except Exception as e:
            print(RED(f"Не удалось сохранить JSON: {e}"))

    if args.strict:
        # Критерий: отсутствует хотя бы одна из ключевых сущностей ядра или web-сервиса
        critical_keys = {
            "core/architect_grain.py",
            "core/response_scheduler.py",
            "core/deepecho.py",
            "core/model_adapter.py",
            "core/reflection.py",
            "interfaces/nomis_service.py",
        }
        missing_critical = [f for f in files if (
            f.key in critical_keys and not f.present)]
        if missing_critical:
            print(RED("\nSTRICT: отсутствуют критические компоненты:"))
            for f in missing_critical:
                print(RED(f" - {f.key} ({f.description})"))
            return 1

    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

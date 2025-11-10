#!/usr/bin/env python3
"""
summarize_manifest.py
Находит последний merge_manifest_*.txt в ~/nomis_project/,
парсит его и генерирует реальную архитектуру проекта с пояснениями.
Сохраняет вывод в ~/nomis_project/ARCHITECTURE_REAL.md и печатает в stdout.
"""

import glob
import re
import sys
from pathlib import Path

HOME = Path.home()
TARGET = HOME / "nomis_project"
MANIFEST_GLOB = TARGET / "merge_manifest_*.txt"

# descriptions for known filenames (русские краткие пояснения)
DESC = {
    "README.md": "Общее описание проекта.",
    "Makefile": "Шаблон команд для сборки/запуска/тестов.",
    "setup.sh": "Скрипт начальной установки.",
    "env-check.sh": "Проверка окружения/зависимостей.",
    "bootstrap.sh": "Бутстрап (инициализация сервиса).",
    "prepare_models.sh": "Скачивание/подготовка моделей.",
    "post_install.sh": "Шаги после установки.",
    "bootstrap.yaml": "Конфиг bootstrap.",
    "service_config.yaml": "Конфигурация сервисов.",
    "thresholds.yaml": "Пороговые значения/параметры.",
    "env_check.json": "Результат проверки окружения.",
    "setup-report.json": "Отчёт установки.",
    # core
    "persona.yaml": "Декларация 'персоны' Nomis.",
    "persona.schema.json": "Схема для persona.yaml.",
    "persona_meta.json": "Метаданные персоны.",
    "integrity_check.py": "Проверки целостности системы.",
    "reflection.py": "Механизмы самооценки/рефлексии.",
    "response_scheduler.py": "Scheduler FastPath / HeavyPath (основная логика ответов).",
    "deepecho.py": "Композиция памяти + тональности (deepecho).",
    "emotion_classifier.py": "Классификатор эмоций / тональности.",
    "self_training.py": "Цикл self-training / дообучения.",
    "self_audit.py": "Самостоятельный аудит/логика ревью.",
    "memory_maintainer.py": "Доступ/поддержка памяти (SQLite + FAISS).",
    # translation_engine src
    "asr.py": "ASR (speech->text).",
    "embeddings.py": "Генерация/индексация embedding'ов.",
    "faiss_index.py": "FAISS индекс и работа с ним.",
    "translate.py": "Машинный перевод (MT).",
    "postedit_llm.py": "Постредактирование переводов LLM'ом.",
    "semantic_check.py": "Семантические проверки (косинус).",
    "tts.py": "TTS wrapper (Coqui или др.).",
    "api.py": "API для translation engine.",
    "telegram_bot.py": "Интеграция Telegram для переводов/загрузок.",
    "self_train_loop.py": "Цикл для self-training моделей.",
    "train_lora.py": "Скрипт тренировки LoRA.",
    "utils.py": "Вспомогательные функции.",
    # infra
    "watchdog.py": "Health checks и рестарт-политики.",
    "supervisord.conf": "Конфигурация supervisord.",
    "health_aggregator.py": "Агрегатор состояния сервисов.",
    # media
    "media_generator.py": "Генерация медиа (audio/video/image).",
    "manifest.json": "Манифест сгенерированных файлов.",
    # trading
    "data_ingest.py": "Сбор котировок и новостей (Binance/Forex/RSS).",
    "feature_engine.py": "Построение признаков (TA, sentiment).",
    "ml_models.py": "Обучение/инференс ML-моделей (XGBoost, RF и т.д.).",
    "backtesting.py": "Backtest симуляции стратегий.",
    "execution.py": "Execution (paper/live trade) симулятор.",
    "portfolio_manager.py": "Управление портфелем и риск-модуль.",
    # others
    ".gitkeep": "Технический placeholder-файл для пустых директорий.",
    "requirements.txt": "Список Python-зависимостей.",
    "nomisctl": "CLI-утилита управления Nomis (контроллер).",
    "tui_dashboard.py": "TUI дашборд (в консоли).",
    "lora_ab_test.py": "Инструмент AB-тестирования LoRA.",
    "load_test.py": "Нагрузочное тестирование.",
    "reindex_embeddings.py": "Переиндексация embedding'ов (FAISS).",
    "audit_log.md": "Лог аудита (append-only).",
    "roles.yaml": "Роли и права (governance).",
    "approvals_api.py": "API для утверждений/проверок.",
    "metrics_exporter.py": "Экспорт метрик для observability.",
    "structured_logging.py": "Структурированный логгер.",
}

# fallback description based on file extension
EXT_DESC = {
    ".py": "Python-скрипт",
    ".md": "Markdown документ",
    ".yaml": "YAML конфигурация",
    ".yml": "YAML конфигурация",
    ".json": "JSON файл/конфигурация",
    ".conf": "Конфигурационный файл",
    ".sqlite": "SQLite база данных",
    ".faiss": "FAISS индекс",
    ".pt": "Вес модели (PyTorch)",
}


def choose_desc(path: Path):
    name = path.name
    if name in DESC:
        return DESC[name]
    for key in DESC:
        if key.startswith(name) and key.endswith("*"):
            return DESC[key]
    ext = path.suffix.lower()
    return EXT_DESC.get(ext, "Файл/ресурс проекта")


def parse_manifest(manifest_path):
    entries = []
    pat_arrow = re.compile(
        r"^(COPIED_FILE|COPIED_DIR|COPIED_TREE|TREE|COPIED|COPIED_DIR|COPIED_FILE|COPIED_TREE|COPIED_DIR)\s*\t?(.*?)\s*(?:->\s*(.*))?$"
    )
    # generic patterns: "EXISTS  /path" or "EXISTS\t/path" or "FILE\tsrc\t->\t dest"
    with open(manifest_path, encoding="utf-8", errors="ignore") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            # handle tabbed formats like "COPIED_FILE\tsrc\t->\t dest"
            if "\t" in line:
                parts = line.split("\t")
                # many log lines are like: TYPE \t src \t -> \t dest
                typ = parts[0].strip()
                if "->" in line:
                    # dest is last field
                    dest = parts[-1].strip()
                    # Prefer destination under TARGET; fallback to the source path if needed.
                    entries.append((typ, parts[1].strip(), dest))
                else:
                    entries.append((typ, parts[1].strip(), None))
                continue
            # else try arrow patterns
            m = pat_arrow.match(line)
            if m:
                typ = m.group(1)
                src = m.group(2).strip() if m.group(2) else ""
                dest = m.group(3).strip() if m.group(3) else None
                entries.append((typ, src, dest))
                continue
            # fallback: lines starting with keyword and path
            m2 = re.match(
                r"^(EXISTS|CREATED_PLACEHOLDER|CREATED_GITKEEP|DIR_OK|SKIP_EXISTS|FILE|DIR)\s+(.+)$",
                line,
            )
            if m2:
                entries.append((m2.group(1), m2.group(2).strip(), None))
                continue
            # generic split by '->'
            if "->" in line:
                left, right = line.split("->", 1)
                entries.append(("COPIED", left.strip(), right.strip()))
            else:
                # last resort: treat whole as path (EXISTS)
                entries.append(("EXISTS", line, None))
    return entries


def build_tree(entries):
    tree = {}
    for typ, src, dest in entries:
        # decide which path to use as the canonical project location
        # prefer dest if exists and inside TARGET, else if src inside TARGET else src
        chosen = None
        for cand in (dest, src):
            if not cand:
                continue
            p = Path(cand)
            if str(p).startswith(str(TARGET)):
                chosen = p
                break
        if not chosen:
            # attempt to find any path under TARGET by basename
            name = Path(src).name
            possible = list(TARGET.rglob(name))[:1] if TARGET.exists() else []
            chosen = Path(possible[0]) if possible else Path(
                TARGET) / Path(src).name
        rel = (
            chosen.relative_to(TARGET)
            if TARGET in chosen.parents or chosen == TARGET
            else Path(src).name
        )
        key = rel.parts[0] if len(rel.parts) > 0 else "."
        tree.setdefault(key, []).append((rel.as_posix(), typ))
    return tree


def format_output(tree):
    lines = []
    lines.append(
        "# Реальная архитектура проекта (сгенерирована из merge manifest)\n")
    lines.append("Проект расположен в: `~/nomis_project`\n")
    lines.append("Ниже — каталог и файлы с краткими пояснениями.\n")
    for section in sorted(tree.keys()):
        lines.append(f"## {section}\n")
        items = sorted(tree[section], key=lambda x: x[0])
        for relpath, typ in items:
            TARGET / relpath
            desc = choose_desc(Path(relpath))
            lines.append(
                f"- `~/{TARGET.name}/{relpath}` — {desc}  _(статус: {typ})_")
        lines.append("")  # blank line
    return "\n".join(lines)


def main():
    manifests = sorted(glob.glob(str(MANIFEST_GLOB)))
    if not manifests:
        print("Не найден ни один manifest merge_manifest_*.txt в ~/nomis_project/")
        sys.exit(1)
    latest = manifests[-1]
    print(f"Использую manifest: {latest}")
    entries = parse_manifest(latest)
    tree = build_tree(entries)
    out = format_output(tree)
    out_path = TARGET / "ARCHITECTURE_REAL.md"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(out)
    print("\n=== Сформирован файл: ~/nomis_project/ARCHITECTURE_REAL.md ===\n")
    print(out[:2000])  # print first chunk for quick inspection


if __name__ == "__main__":
    main()

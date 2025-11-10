#!/usr/bin/env python3
"""
annotate_architecture.py — создаёт недостающие заглушки и генерирует ARCHITECTURE_REAL_DETAILED.md

Поведение:
- Имеется жёстко заданный список ожидаемых файлов/директорий внутри ~/nomis_project.
- Для каждого элемента:
    - если уже существует — не трогает;
    - если отсутствует — создаёт директорию или файл-заглушку (минимальный рабочий шаблон).
- Генерирует ARCHITECTURE_REAL_DETAILED.md с полным списком и статусами:
    - present — уже был (не трогали)
    - created (stub) — создана заглушка (минимальный скрипт/placeholder)
    - dir_created — создана пустая директория
- Печатает строчку "Wrote: <path>" и затем "=== Preview ===" и содержимое.
"""

import stat
import textwrap
from pathlib import Path

HOME = Path.home()
PROJECT = HOME / "nomis_project"
OUT = PROJECT / "ARCHITECTURE_REAL_DETAILED.md"

# список элементов: (relative_path, description, kind_hint)
# kind_hint необязательный; если нужно специальное содержимое.
ITEMS = [
    (
        "Makefile",
        "Набор команд (make) для сборки, установки, тестов и прочих рутинных действий.",
        None,
    ),
    (
        "README.md",
        "Главная страница проекта — содержит описание и инструкции быстрого старта.",
        "md",
    ),
    ("bootstrap.sh", "Бутстрап (инициализация сервиса).", "sh"),
    ("env-check.sh", "Проверка окружения/зависимостей.", "sh"),
    ("setup.sh", "Скрипт начальной установки.", "sh"),
    ("prepare_models.sh", "Подготовка/скачивание локальных моделей.", "sh"),
    ("post_install.sh", "Шаги после установки (права, бэкап ключей и т.п.).", "sh"),
    ("config/bootstrap.yaml", "Конфигурация bootstrap.", "yaml"),
    ("config/service_config.yaml", "Конфигурация сервисов.", "yaml"),
    ("config/thresholds.yaml", "Пороговые значения/параметры.", "yaml"),
    ("logs/env_check.json", "Результат проверки окружения.", "json"),
    ("logs/setup-report.json", "Отчёт установки.", "json"),
    ("core/persona.yaml", "Декларация персоны Nomis.", "yaml"),
    ("core/persona.schema.json", "Схема для persona.yaml.", "json"),
    ("core/persona_meta.json", "Метаданные персоны.", "json"),
    ("core/integrity_check.py", "Проверки целостности системы.", "py"),
    ("core/reflection.py", "Модули для мета-рефлексии и оценки качества.", "py"),
    ("core/response_scheduler.py",
     "Основной диспетчер ответов Nomis: FastPath / HeavyPath.", "py"),
    ("core/deepecho.py", "Композиция памяти + тональности (deepecho).", "py"),
    ("core/emotion_classifier.py", "Классификатор эмоций / тональности.", "py"),
    ("core/self_training.py", "Цикл self-training / дообучения.", "py"),
    ("core/self_audit.py", "Самостоятельный аудит/ревью.", "py"),
    ("core/memory_maintainer.py", "Интерфейс к SQLite + FAISS.", "py"),
    ("cli/nomisctl", "CLI-утилита управления Nomis.", "sh"),
    ("cli/commands/.gitkeep", "Placeholder для команд CLI.", "gitkeep"),
    ("ui/tui_dashboard.py", "TUI дашборд (консольный).", "py"),
    ("ui/web/.gitkeep", "Placeholder для веб UI.", "gitkeep"),
    ("interfaces/adapter_telegram.py",
     "Telegram adapter: нормализация входа → очередь.", "py"),
    ("interfaces/adapter_webhook.py", "Webhook adapter: HTTP → очередь.", "py"),
    ("interfaces/adapter_voice.py", "Voice adapter: аудио → ASR → текст.", "py"),
    ("infra/watchdog.py", "Health checks и рестарт-политики.", "py"),
    ("infra/supervisord.conf", "Конфигурация supervisord.", "conf"),
    ("infra/backup/.gitkeep", "Backup folder placeholder.", "gitkeep"),
    ("infra/health_aggregator.py", "Агрегатор статусов сервисов.", "py"),
    ("media/generated/.gitkeep", "Папка для сгенерированных медиа.", "gitkeep"),
    ("media/manifest.json", "Манифест сгенерированных файлов.", "json"),
    ("media/generator/media_generator.py",
     "Генерация медиа (audio/video/image).", "py"),
    ("tests/unit/.gitkeep", "Unit tests placeholder.", "gitkeep"),
    ("tests/integration/.gitkeep", "Integration tests placeholder.", "gitkeep"),
    ("tests/e2e/.gitkeep", "E2E tests placeholder.", "gitkeep"),
    ("tests/fixtures/.gitkeep", "Fixtures placeholder.", "gitkeep"),
    ("ci/github_actions_templates/.gitkeep",
     "CI templates placeholder.", "gitkeep"),
    ("ci/local_runner.sh", "Local CI runner script.", "sh"),
    ("tools/lora_ab_test.py", "Инструмент AB-тестирования LoRA.", "py"),
    ("tools/load_test.py", "Нагрузочное тестирование HTTP/QUEUE компонентов.", "py"),
    ("tools/reindex_embeddings.py", "Переиндексация embedding'ов (FAISS).", "py"),
    ("chronicles/audit_log.md", "Лог аудита (append-only).", "md"),
    ("chronicles/persona_history/.gitkeep",
     "Placeholder for persona history.", "gitkeep"),
    (
        "chronicles/self_training_reports/.gitkeep",
        "Placeholder for self-training reports.",
        "gitkeep",
    ),
    ("observability/metrics_exporter.py", "Экспорт метрик.", "py"),
    ("observability/structured_logging.py",
     "Структурированное логирование.", "py"),
    ("observability/grafana/.gitkeep", "Grafana artifacts placeholder.", "gitkeep"),
    ("governance/roles.yaml", "Роли и права (governance).", "yaml"),
    ("governance/approvals_api.py", "API для approvals.", "py"),
    ("governance/audit_review_ui.py", "UI/утилиты для ревью.", "py"),
    ("security/backups_keys.json", "Бэкап ключей (шифрованный).", "json"),
    ("security/keyring/.gitkeep", "Keyring placeholder.", "gitkeep"),
    ("security/threat_model.md", "Threat model / security notes.", "md"),
    ("plugins/plugin_spec.yaml", "Spec для плагинов.", "yaml"),
    ("plugins/sample_plugin.py", "Пример плагина.", "py"),
    ("docs/ARCHITECTURE.md", "Документация архитектуры.", "md"),
    ("docs/ROADMAP.md", "Roadmap.", "md"),
    ("docs/OPERATIONS.md", "Операционные инструкции.", "md"),
    ("docs/API.md", "API documentation.", "md"),
    # trading module
    ("trading/data_ingest.py", "Сбор котировок и новостей (Binance/Forex/RSS).", "py"),
    ("trading/feature_engine.py", "Построение признаков (TA, sentiment).", "py"),
    ("trading/ml_models.py", "ML: XGBoost/LightGBM/PyTorch pipelines.", "py"),
    ("trading/backtesting.py", "Backtesting: симуляция стратегий.", "py"),
    ("trading/execution.py", "Execution: paper/live trading adapters.", "py"),
    ("trading/portfolio_manager.py", "Risk & portfolio manager.", "py"),
    ("memory/trading_entries.jsonl", "Memory entries for trading.", "jsonl"),
    ("memory/trading_index.faiss", "FAISS index for trading.", "faiss"),
    ("models/trading_ml/.gitkeep", "Models trading ML placeholder.", "gitkeep"),
    ("models/trading_dl/.gitkeep", "Models trading DL placeholder.", "gitkeep"),
    # translation engine
    ("translation_engine/config.json", "Конфиг translation engine.", "json"),
    (
        "translation_engine/db/nomis_translation.sqlite",
        "SQLite DB for translation engine.",
        "sqlite",
    ),
    ("translation_engine/requirements.txt",
     "Dependencies for translation engine.", "txt"),
    ("translation_engine/models_cache/.gitkeep",
     "Models cache placeholder.", "gitkeep"),
    ("translation_engine/uploads/.gitkeep", "Uploads placeholder.", "gitkeep"),
    ("translation_engine/audio/.gitkeep", "Audio uploads placeholder.", "gitkeep"),
    ("translation_engine/training_pool/.gitkeep",
     "Training pool placeholder.", "gitkeep"),
    ("translation_engine/src/asr.py", "ASR wrapper (Whisper/Vosk).", "py"),
    ("translation_engine/src/embeddings.py",
     "Embeddings generator/indexer.", "py"),
    ("translation_engine/src/faiss_index.py", "FAISS index utilities.", "py"),
    ("translation_engine/src/translate.py", "MT wrapper.", "py"),
    ("translation_engine/src/postedit_llm.py", "LLM post-edit pipeline.", "py"),
    ("translation_engine/src/semantic_check.py",
     "Semantic checks (cosine sim).", "py"),
    ("translation_engine/src/tts.py", "TTS wrapper (Coqui/TTS).", "py"),
    ("translation_engine/src/api.py", "API for translation engine.", "py"),
    ("translation_engine/src/telegram_bot.py", "Telegram integration.", "py"),
    ("translation_engine/src/self_train_loop.py", "Self-training loop.", "py"),
    ("translation_engine/src/train_lora.py", "LoRA training script.", "py"),
    ("translation_engine/src/utils.py", "Utilities.", "py"),
]


# helper generators for stub contents
def make_sh_stub(path, desc):
    return textwrap.dedent(f"""\
    #!/usr/bin/env bash
    # {desc}
    set -euo pipefail
    echo "Stub: {path.name} - {desc}"
    """)


def make_py_stub(path, desc):
    return textwrap.dedent(f'''\
    #!/usr/bin/env python3
    # -*- coding: utf-8 -*-
    """
    {desc}
    Path: {path}
    """
    import sys

    def main():
        print("Stub: {path.name} - {desc}")

    if __name__ == "__main__":
        main()
    ''')


def make_md_stub(desc):
    return f"# {desc}\n\nTODO: fill documentation.\n"


def make_yaml_stub(desc):
    return f"# {desc}\n# TODO: fill\n"


def make_json_stub(desc):
    return '{\n  "note": "TODO: fill",\n  "desc": "' + desc.replace('"', '\\"') + '"\n}\n'


def make_conf_stub(desc):
    return f"; {desc}\n; supervisord.conf placeholder\n[supervisord]\n nodaemon=true\n"


def ensure_parent(path: Path):
    if not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)


def create_if_missing(rel, desc, kind):
    full = PROJECT / rel
    if full.exists():
        return "present"
    # directory placeholders
    if rel.endswith("/.gitkeep") or kind == "gitkeep":
        ensure_parent(full)
        full.write_text("", encoding="utf-8")
        return "created (stub)"
    # if ends with slash treat as dir
    if rel.endswith("/"):
        full.mkdir(parents=True, exist_ok=True)
        return "dir_created"
    # create based on kind/extension
    ensure_parent(full)
    k = kind or full.suffix.lstrip(".").lower()
    try:
        if k in ("sh",) or full.suffix == ".sh" or rel in ("cli/nomisctl",):
            full.write_text(make_sh_stub(full, desc), encoding="utf-8")
            # make executable
            st = full.stat().st_mode
            full.chmod(st | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            return "created (stub)"
        if k in ("py",) or full.suffix == ".py":
            full.write_text(make_py_stub(full, desc), encoding="utf-8")
            st = full.stat().st_mode
            full.chmod(st | stat.S_IXUSR)
            return "created (stub)"
        if k in ("md",):
            full.write_text(make_md_stub(desc), encoding="utf-8")
            return "created (stub)"
        if k in ("yaml", "yml"):
            full.write_text(make_yaml_stub(desc), encoding="utf-8")
            return "created (stub)"
        if k in ("json",):
            full.write_text(make_json_stub(desc), encoding="utf-8")
            return "created (stub)"
        if k in ("conf",):
            full.write_text(make_conf_stub(desc), encoding="utf-8")
            return "created (stub)"
        if k in ("sqlite", "db"):
            # create empty file (sqlite will be initialised later)
            full.write_bytes(b"")
            return "created (stub)"
        if k in ("faiss", "bin"):
            full.write_bytes(b"")
            return "created (stub)"
        if k in ("txt",):
            full.write_text(f"# {desc}\n", encoding="utf-8")
            return "created (stub)"
        if k in ("jsonl",):
            full.write_text("", encoding="utf-8")
            return "created (stub)"
    except PermissionError:
        return "error (no-permission)"
    # fallback: empty file
    full.write_text("", encoding="utf-8")
    return "created (stub)"


def build_md(items_results):
    lines = []
    lines.append("# Реальная архитектура проекта (детально)\n")
    lines.append("Проект: `~/nomis_project`\n")
    lines.append(
        "Сгенерировано автоматически — создано отсутствующее как заглушки; "
        "каждый элемент имеет статус.\n"
    )
    lines.append("---\n")
    # group by top-level directory in order of occurrence in ITEMS
    current_group = None
    for rel, desc, kind in ITEMS:
        top = rel.split("/", 1)[0]
        if top != current_group:
            current_group = top
            lines.append(f"## {top}\n")
        status = items_results.get(rel, "missing")
        lines.append(
            f"- `~/nomis_project/{rel}` — {desc}  _(status: {status})_")
    return "\n".join(lines)


def main():
    PROJECT.mkdir(parents=True, exist_ok=True)
    results = {}
    for rel, desc, kind in ITEMS:
        try:
            status = create_if_missing(rel, desc, kind)
        except Exception as e:
            status = f"error ({str(e)})"
        results[rel] = status

    md = build_md(results)
    OUT.write_text(md, encoding="utf-8")
    print(f"Wrote: {OUT.resolve()}\n")
    print("=== Preview ===\n")
    print(md)


if __name__ == "__main__":
    main()

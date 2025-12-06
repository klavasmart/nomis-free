# Scripts Manifest

Этот файл фиксирует статус оперскриптов Nomis и описывает требования к новым утилитам.

## Canonical (поддерживаются)
- `bin/env-sync` — единственный источник .env, заполняет `PROJECT_ROOT`, storage и web-конфиги.
- `bin/nomis-up` / `bin/nomis-down` — orchestration стека (LLM → API → Web), обязаны использовать `_nomis-common.sh`.
- `bin/api-up`, `bin/web-up`, `bin/llm-up` — слой ниже `nomis-up`, управляют отдельными сервисами.
- `bin/test-health` — проверяет health endpoints, Науру (`bin/test-naura`) и контракт Nomis House.
- `bin/nomis-logs` — tail логов и PID-файлов, ориентируется на директории из `env-sync`.
- `scripts/readme_check.py` — линтер документации, используется в CI (`make docs-check`).

## Legacy / Hotfix (поддержка «как есть»)
- Любые `scripts/patch_*.py`/`.sh`, `scripts/force_*`, `scripts/enable_*` и `scripts/migrate_*` — точечные монки-патчи периода genesis. Не переписывайте ядро через них, только документируйте вывод и аккуратно удаляйте после миграций.
- `scripts/run_*` для экспериментальных движков (ark, deepseek) считаются legacy: меняйте только после ревью владельца слоя.

## Общая логика
1. Каждая новая утилита должна начинаться с метаблока:
   ```bash
   # === Nomis Script Metadata ===
   # status: canonical|legacy
   # domain: ops_infra|diagnostics|migration
   # summary: однострочное назначение
   # references: docs/SCRIPTS_MANIFEST.md#...
   ```
   Для Python используйте `"""Nomis Script Metadata: status=legacy; domain=migration; summary=..."""`.
2. Canonical Bash-скрипты подключают `bin/_nomis-common.sh` и работают через `nomis::log/die`.
3. Всегда включайте `set -Eeuo pipefail` + `IFS=$'\n\t'`.
4. Legacy-скрипты можно помечать `status=legacy` и ссылаться на канон файл/issue, но не удалять без плана миграции.
5. После правок ops-скриптов прогоняйте `bin/test-health --house-only` и проверяйте, что `Makefile` таргеты (`make up/down/deps`) по-прежнему работают.

Документ обновляйте синхронно с любыми изменениями статуса script-утилит.

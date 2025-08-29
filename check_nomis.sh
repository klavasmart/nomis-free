#!/bin/bash
# check_nomis.sh — комплексная проверка Nomis / Naura
# Хозяйка: Клава

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${YELLOW}=== Проверка Nomis / Naura ===${NC}"

# Этап 0: Окружение
echo -e "${YELLOW}\n[Этап 0] Проверка окружения${NC}"
echo "Python версия:"
python3 --version || echo -e "${RED}Python не найден!${NC}"

echo "Проверка виртуального окружения venv:"
if [ -d "venv" ]; then
    echo -e "${GREEN}OK${NC}"
else
    echo -e "${RED}venv отсутствует${NC}"
fi

echo "Проверка зависимостей:"
for pkg in fastapi uvicorn faiss torch transformers; do
    pip show $pkg > /dev/null 2>&1 && echo -e "${GREEN}$pkg установлен${NC}" || echo -e "${RED}$pkg отсутствует${NC}"
done

echo "Проверка структуры проекта:"
dirs=("core" "models" "memory" "cli" "config" "tests")
for d in "${dirs[@]}"; do
    [ -d "$d" ] && echo -e "${GREEN}$d OK${NC}" || echo -e "${RED}$d отсутствует${NC}"
done

# Этап 1: Ядро личности
echo -e "${YELLOW}\n[Этап 1] Проверка ядра личности${NC}"
core_files=("persona.txt" "reflection.py" "macro_builder.py" "memory_proxy.py" "orchestrator.py" "consciousness_monitor.py" "echo_past.py" "auto_svitok.py" "auto_reflect_infra.py" "media_generator.py")
for f in "${core_files[@]}"; do
    [ -f "core/$f" ] && echo -e "${GREEN}core/$f OK${NC}" || echo -e "${RED}core/$f отсутствует${NC}"
done

# Этап 2: Многоуровневая память
echo -e "${YELLOW}\n[Этап 2] Проверка памяти${NC}"
memory_files=("short_term.json" "macro_summaries.json" "retrieval_index.faiss" "retrieval_index.json" "retrieval_meta.json")
for f in "${memory_files[@]}"; do
    [ -f "memory/$f" ] && echo -e "${GREEN}memory/$f OK${NC}" || echo -e "${RED}memory/$f отсутствует${NC}"
done

# Проверка Continuum
[ -d "memory/continuum" ] && echo -e "${GREEN}memory/continuum OK${NC}" || echo -e "${RED}memory/continuum отсутствует${NC}"

# Этап 3: Модели Fast/Heavy Path
echo -e "${YELLOW}\n[Этап 3] Проверка моделей${NC}"
model_dirs=("fast_model" "heavy_model" "mistral-7b")
for m in "${model_dirs[@]}"; do
    [ -d "models/$m" ] && echo -e "${GREEN}models/$m OK${NC}" || echo -e "${RED}models/$m отсутствует${NC}"
done

# Этап 4: LoRA и саморазвитие
echo -e "${YELLOW}\n[Этап 4] Проверка LoRA и авто-рефлексии${NC}"
reflect_files=("cli/commands/reflect.py" "cli/commands/reflect_cli.py" "cli/commands/train.py")
for f in "${reflect_files[@]}"; do
    [ -f "$f" ] && echo -e "${GREEN}$f OK${NC}" || echo -e "${RED}$f отсутствует${NC}"
done

# Этап 5: CLI и интерфейсы
echo -e "${YELLOW}\n[Этап 5] Проверка CLI${NC}"
cli_main="cli/nomisctl"
[ -f "$cli_main" ] && echo -e "${GREEN}$cli_main OK${NC}" || echo -e "${RED}$cli_main отсутствует${NC}"

cli_cmds=("talk.py" "reflect.py" "reflect_cli.py" "train.py" "recall.py" "respond.py")
for c in "${cli_cmds[@]}"; do
    [ -f "cli/commands/$c" ] && echo -e "${GREEN}cli/commands/$c OK${NC}" || echo -e "${RED}cli/commands/$c отсутствует${NC}"
done

# Этап 6: Инфраструктура
echo -e "${YELLOW}\n[Этап 6] Проверка процессов и supervisord${NC}"
services=("nomis-fast" "nomis-heavy" "nomis-memory")
for s in "${services[@]}"; do
    pgrep -f $s > /dev/null && echo -e "${GREEN}$s активен${NC}" || echo -e "${RED}$s не запущен${NC}"
done

[ -f "config/supervisord.conf" ] && echo -e "${GREEN}config/supervisord.conf OK${NC}" || echo -e "${RED}config/supervisord.conf отсутствует${NC}"

# Этап 7-8: DeepEcho и генерация контента
echo -e "${YELLOW}\n[Этап 7-8] Проверка DeepEcho и генерации контента${NC}"
[ -f "core/media_generator.py" ] && echo -e "${GREEN}core/media_generator.py OK${NC}" || echo -e "${RED}core/media_generator.py отсутствует${NC}"

[ -f "cli/commands/respond.py" ] && echo -e "${GREEN}cli/commands/respond.py OK${NC}" || echo -e "${RED}cli/commands/respond.py отсутствует${NC}"

# Этап 9: Тесты
echo -e "${YELLOW}\n[Этап 9] Проверка тестов${NC}"
test_files=("test_memory.py" "test_fastpath.py" "test_heavypath.py" "test_integration.py")
for t in "${test_files[@]}"; do
    [ -f "tests/$t" ] && echo -e "${GREEN}tests/$t OK${NC}" || echo -e "${RED}tests/$t отсутствует${NC}"
done

# Этап 10: Самообучение
echo -e "${YELLOW}\n[Этап 10] Проверка самообучения${NC}"
[ -f "core/self_training.py" ] && echo -e "${GREEN}core/self_training.py OK${NC}" || echo -e "${RED}core/self_training.py отсутствует${NC}"

echo -e "${YELLOW}\n=== Проверка завершена ===${NC}"

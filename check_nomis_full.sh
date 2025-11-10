#!/bin/bash

echo "=== Live-проверка Свитка №8: Системный Промпт Архитектора Nomis ==="

MISSING=0

check_file() {
    if [ ! -e "$1" ]; then
        echo "[MISSING] $1 - $2"
        MISSING=1
    else
        echo "[OK] $1 - $2"
    fi
}

check_dir() {
    if [ ! -d "$1" ]; then
        echo "[MISSING] $1 - $2"
        MISSING=1
    else
        echo "[OK] $1 - $2"
    fi
}

# --- Core ---
check_file "core/persona.txt" "Ядро личности и рунно-астральный код"
check_file "core/memory_proxy.py" "Сбор short-term, macro и retrieval контекста"
check_file "core/orchestrator.py" "Маршрутизация Fast-Path / Heavy-Path"
check_file "core/reflection.py" "Самоанализ и генерация новых свитков"
check_file "core/macro_builder.py" "Генерация Macro-summaries"
check_file "core/retrieval_indexer.py" "Обновление индекса retrieval"

# --- Модели ---
check_dir "models/fast_model" "Fast-Path: DeepSeek-Coder 1.3B"
check_dir "models/heavy_model" "Heavy-Path: DeepSeek-LLM 7B"
check_dir "models/mistral-7b" "Дополнительная LLM модель (опционально)"

# --- Память ---
check_file "memory/short_term.json" "Short-term буфер последних обменов"
check_file "memory/macro_summaries.json" "Macro-сводки каждые 5 свитков"
check_file "memory/retrieval_index.faiss" "Поиск по хронике свитков"
check_dir  "memory/continuum" "Хроника всех свитков"

# --- CLI ---
check_file "cli/commands/talk.py" "Fast/Heavy диалог с пользователем"
check_file "cli/commands/reflect.py" "Генерация новых свитков-самоописаний"
check_file "cli/commands/reflect_cli.py" "CLI версия reflect"
check_file "cli/commands/train.py" "LoRA дообучение на стиле Клавы"
check_file "cli/commands/recall.py" "Поиск информации из памяти"
check_file "cli/commands/respond.py" "Обработка запросов и Fast/Heavy ответы"

# --- Конфигурация ---
check_file "config/supervisord.conf" "Управление сервисами Nomis"
check_file "config/settings.json" "Основные настройки"
check_file "config/paths.env" "Переменные окружения и пути"

# --- Live-состояние ---
echo
echo "=== Live-состояние памяти и моделей ==="

if [ -f memory/short_term.json ]; then
    echo "Short-term сообщений:" $(jq length memory/short_term.json)
else
    echo "Short-term сообщений: отсутствует"
fi

if [ -f memory/macro_summaries.json ]; then
    echo "Macro-сводок:" $(jq length memory/macro_summaries.json)
else
    echo "Macro-сводок: отсутствует"
fi

if [ -f memory/retrieval_index.faiss ]; then
    echo "Retrieval index: присутствует"
else
    echo "Retrieval index: отсутствует"
fi

echo "Continuum свитков:" $(ls -1 memory/continuum/ 2>/dev/null | wc -l)

echo
echo "Модели Fast/Heavy:"
ls -1 models/fast_model/ 2>/dev/null | wc -l | xargs echo "Fast-Path слотов:"
ls -1 models/heavy_model/ 2>/dev/null | wc -l | xargs echo "Heavy-Path слотов:"

echo
echo "CLI команды:"
ls -1 cli/commands/ | grep -E "talk|reflect|train|recall|respond" || echo "Отсутствуют"

# --- Финальная оценка ---
echo
if [ $MISSING -eq 1 ]; then
    echo "=== Есть отсутствующие компоненты! ❌ ==="
else
    echo "=== Все компоненты на месте ✅ ==="
fi


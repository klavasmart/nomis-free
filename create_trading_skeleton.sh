#!/bin/bash

BASE_DIR=~/nomis_project

echo "Создаём структуру AI-трейдинг-модуля Nomis в $BASE_DIR ..."

# Создаём каталоги
mkdir -p $BASE_DIR/trading
mkdir -p $BASE_DIR/memory
mkdir -p $BASE_DIR/models/trading_ml
mkdir -p $BASE_DIR/models/trading_dl

# Создаём пустые memory файлы
touch $BASE_DIR/memory/trading_entries.jsonl
touch $BASE_DIR/memory/trading_index.faiss

# Функция для создания Python-файла с шаблоном
create_py_file() {
    FILE_PATH=$1
    CLASS_NAME=$2
    cat > $FILE_PATH <<EOL
# $FILE_PATH — заготовка скрипта для Nomis AI-трейдинга

class $CLASS_NAME:
    def __init__(self):
        pass

    def info(self):
        print("Этот модуль: $CLASS_NAME")

if __name__ == "__main__":
    module = $CLASS_NAME()
    module.info()
EOL
    echo "Создан: $FILE_PATH"
}

# Создаём скрипты с базовыми шаблонами
create_py_file $BASE_DIR/trading/data_ingest.py "DataIngest"
create_py_file $BASE_DIR/trading/feature_engine.py "FeatureEngine"
create_py_file $BASE_DIR/trading/ml_models.py "MLModels"
create_py_file $BASE_DIR/trading/backtesting.py "Backtesting"
create_py_file $BASE_DIR/trading/execution.py "Execution"
create_py_file $BASE_DIR/trading/portfolio_manager.py "PortfolioManager"

echo "Структура и заготовки скриптов AI-трейдинга созданы!"

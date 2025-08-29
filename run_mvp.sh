#!/bin/bash

# -----------------------------
# MVP Runner для Nomis / Trading
# -----------------------------
BASE_DIR=~/nomis_project
TRADING_DIR=$BASE_DIR/trading

echo "Запуск MVP Trading Pipeline..."

# 1️⃣ Data Ingest
echo "[1/6] Data Ingest"
python3 $TRADING_DIR/data_ingest.py || { echo "Ошибка в data_ingest.py"; exit 1; }

# 2️⃣ Feature Engineering
echo "[2/6] Feature Engineering"
python3 $TRADING_DIR/feature_engine.py || { echo "Ошибка в feature_engine.py"; exit 1; }

# 3️⃣ ML Models Training
echo "[3/6] ML Models Training"
python3 $TRADING_DIR/ml_models.py || { echo "Ошибка в ml_models.py"; exit 1; }

# 4️⃣ Backtesting
echo "[4/6] Backtesting"
python3 $TRADING_DIR/backtesting.py || { echo "Ошибка в backtesting.py"; exit 1; }

# 5️⃣ Execution
echo "[5/6] Execution"
python3 $TRADING_DIR/execution.py || { echo "Ошибка в execution.py"; exit 1; }

# 6️⃣ Portfolio Manager
echo "[6/6] Portfolio Manager"
python3 $TRADING_DIR/portfolio_manager.py || { echo "Ошибка в portfolio_manager.py"; exit 1; }

echo "MVP Pipeline завершён успешно!"

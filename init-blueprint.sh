#!/usr/bin/env bash
set -e

echo "[INFO] Создаю структуру и базовые файлы..."

# 1. Nomis System Plan
cat > nomis_system_plan.md <<'MD'
# Nomis System Plan (v1)
## 🎯 Цель
Построить MVP интеллектуальной торгово-аналитической системы Nomis с модульной архитектурой.
(Подробности см. roadmap внутри)
MD

# 2. requirements (MVP)
cat > requirements-mvp.txt <<'REQ'
requests
pandas
numpy
yfinance
alpha_vantage
python-binance
finnhub-python
pycoingecko
praw
tweepy
newsapi-python
scikit-learn
xgboost
torch
transformers
backtesting
pandas_ta
duckdb
sqlalchemy
fastapi
uvicorn[standard]
python-dotenv
REQ

# 3. requirements (Full)
cat > requirements-full.txt <<'REQ'
-r requirements-mvp.txt
lightgbm
pycaret
stable-baselines3
redis
psycopg2-binary
websockets
ray
tensorboard
REQ

# 4. project_structure.yaml
cat > project_structure.yaml <<'YAML'
nomis_project:
  core:
    - persona.yaml
    - integrity_check.py
    - reflection.py
  api:
    - fastapi_app.py
  ml:
    - sentiment_model.py
    - reinforcement_agent.py
  backtesting:
    - strategy_runner.py
  storage:
    - db_manager.py
  config:
    - data_sources.yaml
YAML

# 5. Makefile
cat > Makefile <<'MAKE'
.PHONY: init-blueprint
init-blueprint:
	bash init-blueprint.sh
MAKE

echo "[INFO] Все файлы созданы:"
echo " - nomis_system_plan.md"
echo " - requirements-mvp.txt"
echo " - requirements-full.txt"
echo " - project_structure.yaml"
echo " - init-blueprint.sh"
echo " - Makefile"

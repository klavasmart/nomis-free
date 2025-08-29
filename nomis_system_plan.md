# Nomis System Plan (v1)

## 🎯 Цель
Построить MVP интеллектуальной торгово-аналитической системы Nomis с модульной архитектурой.

---

## 🏗 Архитектура
- **Ядро**: Python 3.10+
- **API-сервисы**: FastAPI
- **Хранилище**: SQLite (MVP), PostgreSQL (Scale)
- **Интеграции**: REST + WebSocket
- **ML-аналитика**: PyTorch + Hugging Face + scikit-learn
- **Backtesting**: Backtesting.py

---

## 📅 Этапы реализации

### ✅ Этап 1. Базовая инфраструктура (1–2 дня)
- [ ] Создать структуру проекта (`nomis_project`)
- [ ] Добавить `Makefile`, `bootstrap.sh`, `env-check.sh`
- [ ] Настроить `requirements.txt` и виртуальное окружение
- [ ] Подготовить `config/data_sources.yaml`

### ✅ Этап 2. Интеграции с источниками данных (3–4 дня)
- [ ] Binance API (REST + WebSocket)
- [ ] Alpha Vantage (форекс, акции)
- [ ] Yahoo Finance (исторические данные)
- [ ] CoinGecko (крипто-метрики)
- [ ] Finnhub (новости + sentiment)

### ✅ Этап 3. Хранилище и ETL (1–2 дня)
- [ ] SQLite база (`retrieval.sqlite`)
- [ ] Модуль `data_pipeline.py` (загрузка → очистка → сохранение)
- [ ] DuckDB для аналитических запросов

### ✅ Этап 4. Аналитика и ML (3–5 дней)
- [ ] TA-Lib / pandas_ta для техиндикаторов
- [ ] Hugging Face Transformers → sentiment (новости, Reddit)
- [ ] PyCaret для AutoML
- [ ] RL: Stable-Baselines3 для стратегий

### ✅ Этап 5. Бэктестинг и симуляции (2–3 дня)
- [ ] Backtesting.py → тест простой стратегии (MA crossover)
- [ ] Подключить к историческим данным Binance

### ✅ Этап 6. API и интерфейсы (2 дня)
- [ ] FastAPI сервер (`/signals`, `/backtest`, `/analysis`)
- [ ] CLI (`nomisctl`) для запуска модулей

### ✅ Этап 7. Деплой (опционально)
- [ ] Dockerfile + docker-compose
- [ ] Hugging Face Spaces / Streamlit (для UI)

---

## 🔥 Приоритет для MVP
1. Binance API + Backtesting.py
2. Sentiment-анализ (Hugging Face + Reddit/NewsAPI)
3. SQLite для хранения
4. FastAPI для API доступа

---

## 🧩 Примечания по реализации
- Отдельный конфиг `config/data_sources.yaml` с ключами и лимитами.
- Логирование в `logs/` (json-логи), health-check эндпоинты и watchdog process.
- CI: базовый workflow для тестов и статического анализа.


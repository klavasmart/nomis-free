#!/usr/bin/env python3
import os

import joblib
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MEMORY_DIR = os.path.join(BASE_DIR, "..", "memory")

FEATURES_FILE = os.path.join(MEMORY_DIR, "trading_features.csv")
MODEL_FILE = os.path.join(BASE_DIR, "ml_models.pkl")  # сохранённая модель
REPORT_FILE = os.path.join(MEMORY_DIR, "backtesting_report.csv")

# -----------------------------
# Загружаем фичи
# -----------------------------
features_df = pd.read_csv(FEATURES_FILE)
X = features_df.drop(columns=["timestamp", "target"], errors="ignore")
timestamps = features_df["timestamp"].values if "timestamp" in features_df else range(
    len(X))

# -----------------------------
# Загружаем модель
# -----------------------------
if os.path.exists(MODEL_FILE):
    model = joblib.load(MODEL_FILE)
else:
    print("Модель не найдена! Сначала запустите ml_models.py")
    exit(1)

# -----------------------------
# Симуляция торговли
# -----------------------------
positions = []
capital = 10000  # начальный капитал
position = 0  # текущее количество лотов
cash = capital

for i, row in enumerate(X.values):
    signal = model.predict([row])[0]  # 1 = buy, 0 = hold/sell
    if signal == 1 and cash > 0:
        # покупаем на весь капитал
        position = cash / features_df.loc[i, "close"]
        cash = 0
    elif signal == 0 and position > 0:
        cash = position * features_df.loc[i, "close"]  # продаём
        position = 0
    positions.append(
        {
            "timestamp": timestamps[i],
            "signal": signal,
            "cash": cash,
            "position": position,
            "total_value": cash + position * features_df.loc[i, "close"],
        }
    )

# -----------------------------
# Сохраняем отчёт
# -----------------------------
report_df = pd.DataFrame(positions)
report_df.to_csv(REPORT_FILE, index=False)
print(f"Backtesting завершён. Отчёт сохранён: {REPORT_FILE}")
print(report_df.tail(10))

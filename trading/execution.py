#!/usr/bin/env python3
import os
import pandas as pd
import numpy as np

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MEMORY_DIR = os.path.join(BASE_DIR, '..', 'memory')

BACKTEST_FILE = os.path.join(MEMORY_DIR, 'backtesting_report.csv')
EXECUTION_FILE = os.path.join(MEMORY_DIR, 'execution_report.csv')

# Параметры симуляции
COMMISSION_RATE = 0.001  # 0.1% комиссия за сделку
SLIPPAGE_PCT = 0.002     # ±0.2% случайное отклонение цены

# -----------------------------
# Загружаем backtesting отчёт
# -----------------------------
if not os.path.exists(BACKTEST_FILE):
    print("Файл backtesting_report.csv не найден! Сначала запустите backtesting.py")
    exit(1)

df = pd.read_csv(BACKTEST_FILE)
df['executed_cash'] = 0.0
df['executed_position'] = 0.0
df['total_value'] = 0.0

cash = 10000  # начальный капитал
position = 0

np.random.seed(42)  # для воспроизводимости

# -----------------------------
# Симуляция исполнения
# -----------------------------
for i, row in df.iterrows():
    price = row['total_value'] / max(position, 1) if position > 0 else row['total_value']
    # добавим случайный слippage
    price *= (1 + np.random.uniform(-SLIPPAGE_PCT, SLIPPAGE_PCT))
    
    signal = row['signal']
    
    # Исполнение
    if signal == 1 and cash > 0:
        position = cash / price
        cash -= cash * COMMISSION_RATE
    elif signal == 0 and position > 0:
        cash = position * price
        cash -= cash * COMMISSION_RATE
        position = 0
    
    total_value = cash + position * price
    df.at[i, 'executed_cash'] = cash
    df.at[i, 'executed_position'] = position
    df.at[i, 'total_value'] = total_value

# -----------------------------
# Сохраняем execution отчёт
# -----------------------------
df.to_csv(EXECUTION_FILE, index=False)
print(f"Execution завершён. Отчёт сохранён: {EXECUTION_FILE}")
print(df.tail(10))

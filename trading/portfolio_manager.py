#!/usr/bin/env python3
import os

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MEMORY_DIR = os.path.join(BASE_DIR, "..", "memory")

EXECUTION_FILE = os.path.join(MEMORY_DIR, "execution_report.csv")
PORTFOLIO_FILE = os.path.join(MEMORY_DIR, "portfolio_summary.csv")
PORTFOLIO_PLOT = os.path.join(MEMORY_DIR, "portfolio_value.png")

# -----------------------------
# Проверяем наличие execution отчёта
# -----------------------------
if not os.path.exists(EXECUTION_FILE):
    print("Файл execution_report.csv не найден! Сначала запустите execution.py")
    exit(1)

df = pd.read_csv(EXECUTION_FILE)

# -----------------------------
# Расчёт PnL и кумулятивной доходности
# -----------------------------
df["daily_return"] = df["total_value"].pct_change().fillna(0)
df["cumulative_return"] = (1 + df["daily_return"]).cumprod() - 1

total_return = df["cumulative_return"].iloc[-1]
volatility = df["daily_return"].std()
sharpe_ratio = df["daily_return"].mean() / (volatility + 1e-9) * \
                                       np.sqrt(252)  # годовой Sharpe

print("----- Портфельная статистика -----")
print(f"Итоговый капитал: {df['total_value'].iloc[-1]:.2f}")
print(f"Общая доходность: {total_return * 100:.2f}%")
print(f"Ежедневная волатильность: {volatility * 100:.2f}%")
print(f"Годовой Sharpe ratio: {sharpe_ratio:.2f}")

# -----------------------------
# Сохраняем сводный отчёт
# -----------------------------
df.to_csv(PORTFOLIO_FILE, index=False)
print(f"Сводный отчёт портфеля сохранён: {PORTFOLIO_FILE}")

# -----------------------------
# Строим график капитала
# -----------------------------
plt.figure(figsize=(10, 6))
plt.plot(df["total_value"], label="Капитал портфеля")
plt.title("Эволюция капитала портфеля")
plt.xlabel("Шаги")
plt.ylabel("Капитал")
plt.legend()
plt.grid(True)
plt.tight_layout()
plt.savefig(PORTFOLIO_PLOT)
plt.show()
print(f"График портфеля сохранён: {PORTFOLIO_PLOT}")

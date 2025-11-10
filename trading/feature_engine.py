#!/usr/bin/env python3
import os

import numpy as np
import pandas as pd

DATA_CSV = os.path.expanduser("~/nomis_project/memory/trading_data.csv")
FEATURES_CSV = os.path.expanduser(
    "~/nomis_project/memory/trading_features.csv")


def load_data():
    df = pd.read_csv(DATA_CSV, parse_dates=["timestamp"])
    return df


def add_features(df):
    df = df.copy()
    df["ma5"] = df["close"].rolling(5).mean()
    df["ma10"] = df["close"].rolling(10).mean()
    df["returns"] = df["close"].pct_change()
    df["volatility"] = df["returns"].rolling(5).std()
    # Исправляем NaN и inf
    df.replace([np.inf, -np.inf], 0, inplace=True)
    df.fillna(0, inplace=True)
    return df


def save_features(df):
    df.to_csv(FEATURES_CSV, index=False)
    print(f"Фичи сохранены в {FEATURES_CSV}")


if __name__ == "__main__":
    df = load_data()
    df_features = add_features(df)
    save_features(df_features)

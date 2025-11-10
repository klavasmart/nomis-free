#!/usr/bin/env python3
import os

import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report
from sklearn.model_selection import train_test_split

FEATURES_CSV = os.path.expanduser(
    "~/nomis_project/memory/trading_features.csv")


def load_features():
    df = pd.read_csv(FEATURES_CSV)
    return df


def prepare_data(df):
    # Целевая переменная: тренд следующего часа
    df["target"] = (df["close"].shift(-1) > df["close"]).astype(int)
    df.fillna(0, inplace=True)
    X = df[["ma5", "ma10", "returns", "volatility"]]
    y = df["target"]
    return train_test_split(X, y, test_size=0.2, random_state=42)


def train_model(X_train, y_train):
    model = RandomForestClassifier(n_estimators=100, random_state=42)
    model.fit(X_train, y_train)
    return model


def evaluate_model(model, X_test, y_test):
    y_pred = model.predict(X_test)
    print(classification_report(y_test, y_pred))


if __name__ == "__main__":
    df = load_features()
    X_train, X_test, y_train, y_test = prepare_data(df)
    model = train_model(X_train, y_train)
    evaluate_model(model, X_test, y_test)

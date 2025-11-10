# make_features.py
import json

import pandas as pd
import pandas_ta as ta

# 1) где данные и какие колонки
DATA = "prices.csv"  # поправь под себя
DT, O, H, L, C, V = "datetime", "open", "high", "low", "close", "volume"

# 2) берём лучшие гиперпараметры (или зашить руками)
params = json.load(open("best_params.json"))  # h, ef, es, rsi, mf, ms, sig, bb

df = pd.read_csv(DATA)
df[DT] = pd.to_datetime(df[DT])
df = df.sort_values(DT).reset_index(drop=True)

# 3) индикаторы
df[f"ema_f_{params['ef']}"] = ta.ema(df[C], length=params["ef"])
df[f"ema_s_{params['es']}"] = ta.ema(df[C], length=params["es"])
df[f"rsi_{params['rsi']}"] = ta.rsi(df[C], length=params["rsi"])

macd = ta.macd(df[C], fast=params["mf"],
               slow=params["ms"], signal=params["sig"])
df["macd"], df["macd_signal"], df["macd_hist"] = (
    macd["MACD_12_26_9"],
    macd["MACDs_12_26_9"],
    macd["MACDh_12_26_9"],
)

bb = ta.bbands(df[C], length=params["bb"])
df["bb_low"], df["bb_mid"], df["bb_high"], df["bb_width"], df["bb_pct"] = (
    bb.iloc[:, 0],
    bb.iloc[:, 1],
    bb.iloc[:, 2],
    bb.iloc[:, 3],
    bb.iloc[:, 4],
)

# 4) цель: направление через h шагов
h = int(params["h"])
df["future"] = df[C].shift(-h)
df["ret_h"] = df["future"] / df[C] - 1.0
df["target"] = (df["ret_h"] > 0).astype(int)

# 5) выбрасываем строки с NaN после индикаторов и сдвигов
feat_cols = [c for c in df.columns if c not in {O, H, L, V, "future", "ret_h"}]
df = df.dropna(subset=feat_cols + ["target"]).reset_index(drop=True)

# 6) итоговый набор
cols = [DT, "target"] + [
    c for c in df.columns if c not in [DT, O, H, L, V, "future", "ret_h", "target"]
]
out = df[cols].sort_values(DT)
out.to_csv("features.csv", index=False)
print("Saved features.csv", out.shape)

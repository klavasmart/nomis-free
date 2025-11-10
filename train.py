import numpy as np
import pandas as pd
from joblib import dump
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, mean_absolute_error, roc_auc_score
from sklearn.model_selection import TimeSeriesSplit

from features import load_ohlcv
from indicators import add_ta
from target import add_target

PATH = "data/ohlcv.csv"

df = load_ohlcv(PATH)
df = add_ta(df)
df = add_target(df, horizon=3, thr=0.002)

# 1) фичи
feature_cols = [c for c in df.columns if c not in ["y_reg", "y_cls"]]
Xdf = df[feature_cols].replace(
    [np.inf, -np.inf], np.nan).dropna().astype("float32")

# 2) таргеты, синхронные X и без NaN
y_cls = df.loc[Xdf.index, "y_cls"]
y_reg = df.loc[Xdf.index, "y_reg"]
mask = y_cls.notna() & y_reg.notna()
Xdf = Xdf.loc[mask]
y_cls = y_cls.loc[mask].astype("int8")
y_reg = y_reg.loc[mask].astype("float32")

n = len(Xdf)
if n < 20:
    raise SystemExit(
        f"Слишком мало строк для обучения: {n}. Нужны данные (>=50 строк).")


def as_np(a_df: pd.DataFrame) -> np.ndarray:
    return np.ascontiguousarray(a_df.to_numpy(dtype=np.float32))


# Классификатор — логистическая регрессия (стабильный predict_proba)
clf = LogisticRegression(max_iter=1000, n_jobs=1, random_state=42)
# Регрессор — устойчивый к нашей сборке
reg = HistGradientBoostingRegressor(
    max_depth=6, learning_rate=0.05, max_iter=500, random_state=42)

if n >= 200:
    n_splits = min(5, max(2, n // 200))
    tscv = TimeSeriesSplit(n_splits=n_splits)
    auc_scores, mae_scores, acc_scores = [], [], []
    for tr, va in tscv.split(Xdf):
        Xtr_np, Xv_np = as_np(Xdf.iloc[tr]), as_np(Xdf.iloc[va])
        ytr_c, yv_c = y_cls.iloc[tr], y_cls.iloc[va]
        ytr_r, yv_r = y_reg.iloc[tr], y_reg.iloc[va]

        clf.fit(Xtr_np, ytr_c)
        reg.fit(Xtr_np, ytr_r)

        p = clf.predict_proba(Xv_np)[:, 1]
        yhat_c = (p >= 0.5).astype(int)
        yhat_r = reg.predict(Xv_np)

        if len(np.unique(yv_c)) > 1:
            auc_scores.append(roc_auc_score(yv_c, p))
        acc_scores.append(accuracy_score(yv_c, yhat_c))
        mae_scores.append(mean_absolute_error(yv_r, yhat_r))

    auc_med = float(np.nanmedian(auc_scores)) if len(
        auc_scores) else float("nan")
    acc_med = float(np.median(acc_scores)) if acc_scores else float("nan")
    mae_med = float(np.median(mae_scores)) if mae_scores else float("nan")
    print(
        f"AUC median={auc_med:.3f}  ACC median={acc_med:.3f}  MAE median={mae_med:.5f}"
    )

else:
    split_idx = int(n * 0.8)
    Xtr_np, Xv_np = as_np(Xdf.iloc[:split_idx]), as_np(Xdf.iloc[split_idx:])
    ytr_c, yv_c = y_cls.iloc[:split_idx], y_cls.iloc[split_idx:]
    ytr_r, yv_r = y_reg.iloc[:split_idx], y_reg.iloc[split_idx:]

    clf.fit(Xtr_np, ytr_c)
    reg.fit(Xtr_np, ytr_r)

    if len(Xv_np):
        p = clf.predict_proba(Xv_np)[:, 1]
        yhat_c = (p >= 0.5).astype(int)
        yhat_r = reg.predict(Xv_np)
        if len(np.unique(yv_c)) > 1:
            auc_holdout = roc_auc_score(yv_c, p)
            acc_holdout = accuracy_score(yv_c, yhat_c)
            mae_holdout = mean_absolute_error(yv_r, yhat_r)
            print(
                f"AUC holdout={auc_holdout:.3f}  "
                f"ACC holdout={acc_holdout:.3f}  "
                f"MAE holdout={mae_holdout:.5f}"
            )
        else:
            print("Holdout без AUC (один класс).")
    else:
        print("Нет валидации, обучили без метрик.")

# финальный фит на всей выборке
X_all = as_np(Xdf)
clf.fit(X_all, y_cls)
reg.fit(X_all, y_reg)
dump({"features": feature_cols, "clf": clf, "reg": reg}, "model.joblib")
print("Saved model.joblib")

import itertools as it

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import mean_absolute_error, roc_auc_score
from sklearn.model_selection import TimeSeriesSplit

from features import load_ohlcv
from indicators import add_ta
from target import add_target


def as_np(a_df: pd.DataFrame) -> np.ndarray:
    return np.ascontiguousarray(a_df.to_numpy(dtype=np.float32))


def evaluate(df, horizon, ema_fast, ema_slow, rsi_len, mf, ms, msig, bb_len):
    # индикаторы и цель
    df = add_ta(
        df,
        ema_fast=ema_fast,
        ema_slow=ema_slow,
        rsi_len=rsi_len,
        macd_fast=mf,
        macd_slow=ms,
        macd_sig=msig,
        bb_len=bb_len,
    )
    df = add_target(df, horizon=horizon, thr=0.002)

    # фичи
    feature_cols = [c for c in df.columns if c not in ["y_reg", "y_cls"]]
    Xdf = df[feature_cols].replace(
        [np.inf, -np.inf], np.nan).dropna().astype("float32")

    # таргеты, синхронные X и без NaN
    y_cls = df.loc[Xdf.index, "y_cls"]
    y_reg = df.loc[Xdf.index, "y_reg"]
    mask = y_cls.notna() & y_reg.notna()
    Xdf, y_cls, y_reg = (
        Xdf.loc[mask],
        y_cls.loc[mask].astype("int8"),
        y_reg.loc[mask].astype("float32"),
    )

    n = len(Xdf)
    if n < 100:
        return np.nan, np.nan, np.nan, n

    clf = LogisticRegression(max_iter=1000, n_jobs=1, random_state=42)
    reg = HistGradientBoostingRegressor(
        max_depth=6, learning_rate=0.05, max_iter=500, random_state=42
    )

    tscv = TimeSeriesSplit(n_splits=5)
    aucs, accs, maes = [], [], []
    for tr, va in tscv.split(Xdf):
        Xtr, Xv = as_np(Xdf.iloc[tr]), as_np(Xdf.iloc[va])
        ytr_c, yv_c = y_cls.iloc[tr], y_cls.iloc[va]
        ytr_r, yv_r = y_reg.iloc[tr], y_reg.iloc[va]

        clf.fit(Xtr, ytr_c)
        reg.fit(Xtr, ytr_r)

        p = clf.predict_proba(Xv)[:, 1]
        yhat = reg.predict(Xv)

        if len(np.unique(yv_c)) > 1:
            aucs.append(roc_auc_score(yv_c, p))
        accs.append(((p >= 0.5).astype(int) == yv_c.to_numpy()).mean())
        maes.append(mean_absolute_error(yv_r.to_numpy(), yhat))

    auc = np.nanmedian(aucs) if aucs else np.nan
    acc = np.median(accs) if accs else np.nan
    mae = np.median(maes) if maes else np.nan
    return auc, acc, mae, n


if __name__ == "__main__":
    df = load_ohlcv("data/ohlcv.csv")
    horizons = [1, 3, 5]
    ema_fasts = [5, 10, 20]
    ema_slows = [10, 20, 50]
    rsi_lens = [7, 14]
    macd_fast = [6, 12]
    macd_slow = [13, 26]
    macd_sig = [4, 9]
    bb_lens = [10, 20]

    rows = []
    for h, ef, es, rl, mf, ms, msig, bb in it.product(
        horizons, ema_fasts, ema_slows, rsi_lens, macd_fast, macd_slow, macd_sig, bb_lens
    ):
        auc, acc, mae, n = evaluate(df.copy(), h, ef, es, rl, mf, ms, msig, bb)
        rows.append(
            dict(
                h=h,
                ema_fast=ef,
                ema_slow=es,
                rsi=rl,
                macd_fast=mf,
                macd_slow=ms,
                macd_sig=msig,
                bb_len=bb,
                n=n,
                auc=auc,
                acc=acc,
                mae=mae,
            )
        )
        print(
            f"done: h={h}, ef={ef}, es={es}, rsi={rl}, mf={mf}, ms={ms}, sig={msig}, bb={bb} -> "
            f"AUC={auc if not np.isnan(auc) else float('nan'):.3f} "
            f"ACC={acc if not np.isnan(acc) else float('nan'):.3f} "
            f"MAE={mae if not np.isnan(mae) else float('nan'):.5f} n={n}"
        )
    pd.DataFrame(rows).sort_values(["auc", "acc"], ascending=[False, False]).to_csv(
        "grid_results.csv", index=False
    )
    print("Saved grid_results.csv")

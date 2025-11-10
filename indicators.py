import numpy as np
import pandas as pd
import pandas_ta as ta


def add_ta(
    df: pd.DataFrame,
    ema_fast: int = 5,
    ema_slow: int = 10,
    rsi_len: int = 7,
    macd_fast: int = 6,
    macd_slow: int = 13,
    macd_sig: int = 4,
    bb_len: int = 10,
    bb_std: int = 2,
) -> pd.DataFrame:
    out = df.copy()

    # базовые признаки
    out["logret"] = np.log1p(out["close"].pct_change())

    # укороченные окна — работают даже на малых выборках
    out["ema_fast"] = ta.ema(out["close"], length=ema_fast)
    out["ema_slow"] = ta.ema(out["close"], length=ema_slow)
    out["rsi"] = ta.rsi(out["close"], length=rsi_len)

    # MACD и Боллинджер
    macd = ta.macd(out["close"], fast=macd_fast,
                   slow=macd_slow, signal=macd_sig)
    bb = ta.bbands(out["close"], length=bb_len, std=bb_std)

    # аккуратно склеиваем и возвращаем
    out = pd.concat([out, macd, bb], axis=1)
    return out

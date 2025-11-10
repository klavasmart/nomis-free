import pandas as pd


def add_target(df: pd.DataFrame, horizon=1, thr=0.002) -> pd.DataFrame:
    out = df.copy()
    f_ret = out["close"].pct_change(periods=horizon).shift(-horizon)
    out["y_reg"] = f_ret
    out["y_cls"] = (f_ret > thr).astype("int8")
    return out

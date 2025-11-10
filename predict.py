import numpy as np
import pandas as pd
from joblib import load

from indicators import add_ta

ART = load("model.joblib")


def predict_on_df(df: pd.DataFrame) -> pd.DataFrame:
    df = add_ta(df).replace([np.inf, -np.inf], np.nan).dropna()
    X = df[ART["features"]].astype("float32")
    Xn = np.ascontiguousarray(X.to_numpy(dtype=np.float32))
    proba = ART["clf"].predict_proba(Xn)[:, 1]
    yhat = ART["reg"].predict(Xn)
    return df.assign(p_up=proba, ret_pred=yhat)[["p_up", "ret_pred"]]

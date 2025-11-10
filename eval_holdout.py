# eval_holdout.py
import json

import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.preprocessing import StandardScaler

# 1) грузим лучшие гиперпараметры (если они влияют на генерацию признаков — применяй их при сборке X)
cfg = json.load(open("best_params.json"))

# 2) грузим фичи и цель с датой; сортируем по времени
df = pd.read_csv("features.csv")  # столбцы: datetime, target, <features...>
df["datetime"] = pd.to_datetime(df["datetime"])
df = df.sort_values("datetime")

# 3) time-based split
split_time = df["datetime"].quantile(0.8)
train, test = df[df["datetime"] < split_time], df[df["datetime"] >= split_time]

Xtr = train.drop(columns=["datetime", "target"]).values
ytr = train["target"].values
Xte = test.drop(columns=["datetime", "target"]).values
yte = test["target"].values

sc = StandardScaler().fit(Xtr)
Xtr, Xte = sc.transform(Xtr), sc.transform(Xte)

clf = LogisticRegression(max_iter=500, n_jobs=1).fit(Xtr, ytr)
p = clf.predict_proba(Xte)[:, 1]  # ВАЖНО: не классы

auc = roc_auc_score(yte, p)
acc = accuracy_score(yte, (p >= 0.5).astype(int))
print(f"AUC={auc:.6f} ACC={acc:.6f} n={len(yte)}")

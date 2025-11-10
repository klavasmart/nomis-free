import sqlite3
from datetime import datetime

import faiss
import numpy as np
from data_ingest import DataIngest
from execution import Execution
from feature_engine import FeatureEngine
from ml_models import MLModels
from portfolio_manager import PortfolioManager
from sentence_transformers import SentenceTransformer

from backtesting import Backtesting

embed_model = SentenceTransformer("all-MiniLM-L6-v2")


def save_to_memory(df):
    conn = sqlite3.connect("/root/nomis_project/memory/trading_entries.db")
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS trading_history (
            timestamp TEXT,
            symbol TEXT,
            signal TEXT,
            strategy_return REAL
        )
    """)
    for idx, row in df.iterrows():
        ts = datetime.now().isoformat()
        symbol = row.get("symbol", "BTCUSDT")
        signal = row["signal"]
        strategy_return = row.get("strategy_return", 0.0)
        c.execute(
            (
                "INSERT INTO trading_history (timestamp, symbol, signal, strategy_return) "
                "VALUES (?, ?, ?, ?)"
            ),
            (ts, symbol, signal, strategy_return),
        )
    conn.commit()
    conn.close()
    print("Сигналы и результаты сохранены в memory/trading_entries.db")


def save_to_chronicles(df):
    with open("/root/nomis_project/chronicles/trading_audit.md", "a") as f:
        f.write(f"=== {datetime.now().isoformat()} ===\n")
        for idx, row in df.iterrows():
            symbol = row.get("symbol", "BTCUSDT")
            strategy = row.get("strategy_return", 0.0)
            f.write(
                f"{symbol}: signal={row['signal']}, strategy_return={strategy:.4f}\n"
            )
        f.write("\n")
    print("Хроника обновлена в chronicles/trading_audit.md")


def update_faiss_index(df):
    try:
        index = faiss.read_index(
            "/root/nomis_project/memory/trading_index.faiss")
        print("FAISS индекс загружен")
    except Exception:
        dim = 384
        index = faiss.IndexFlatL2(dim)
        print("Создан новый FAISS индекс")

    embeddings = []
    for idx, row in df.iterrows():
        text = f"{row.get('symbol', 'BTCUSDT')} signal:{row['signal']}"
        emb = embed_model.encode([text])[0]
        embeddings.append(emb)
    embeddings_np = np.array(embeddings).astype("float32")
    index.add(embeddings_np)
    faiss.write_index(index, "/root/nomis_project/memory/trading_index.faiss")
    print(f"FAISS индекс обновлён, всего элементов: {index.ntotal}")


def main():
    print("=== Nomis AI-Trading MVP Pipeline ===")

    # 1. Сбор данных
    print("[1/6] Сбор исторических данных с Binance...")
    ingest = DataIngest()
    df = ingest.fetch_binance_klines()
    ingest.save_to_db(df)

    # 2. Генерация признаков
    print("[2/6] Генерация признаков...")
    fe = FeatureEngine()
    df = fe.add_features(df)

    # 3. Обучение ML модели
    print("[3/6] Обучение ML модели...")
    ml = MLModels()
    ml.train_model()
    df["signal"] = ml.predict_signal(df[["ma5", "ma10"]])

    # 4. Backtesting
    print("[4/6] Запуск backtesting...")
    bt = Backtesting()
    df["strategy_return"] = bt.run(df)

    # 5. Paper trading
    print("[5/6] Paper trading и обновление портфеля...")
    ex = Execution()
    pm = PortfolioManager()
    for idx, row in df.iterrows():
        ex.execute_trade(row["signal"])
        pm.update_position(row.get("symbol", "BTCUSDT"), row["signal"])
    print("Текущий портфель:", pm.get_portfolio())

    # 6. Сохранение и индексация
    print("[6/6] Сохранение сигналов, хроники и FAISS индекса...")
    save_to_memory(df)
    save_to_chronicles(df)
    update_faiss_index(df)

    print("=== Pipeline завершён! ===")


if __name__ == "__main__":
    main()

from __future__ import annotations

import argparse
import logging
import signal
import threading
import time

from core.memory_maintainer import MemoryMaintainer

try:
    from observability.metrics_exporter import FAISS_LAG_GAUGE, FAISS_REBUILD_SECONDS
except Exception:
    FAISS_LAG_GAUGE = None
    FAISS_REBUILD_SECONDS = None

logger = logging.getLogger(__name__)


class FaissLagWorker(threading.Thread):
    def __init__(
        self,
        memory: MemoryMaintainer,
        *,
        interval: float = 1.0,
        batch_size: int = 128,
    ) -> None:
        super().__init__(daemon=True)
        self.memory = memory
        self.interval = max(interval, 0.5)
        self.batch_size = max(batch_size, 32)
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        self.run_forever()

    def run_forever(self) -> None:
        # Универсальная проверка поддержки FAISS
        faiss_ok = getattr(self.memory, "faiss_supported", lambda: True)()
        if not faiss_ok:
            logger.warning(
                "⚠️ FAISS не поддерживается в текущем окружении. Воркер остановлен.")
            _set_faiss_lag(-1)
            return

        logger.info("FAISS worker started")

        while not self._stop_event.is_set():
            try:
                processed = self._cycle()
            except Exception as e:
                logger.exception("FAISS worker cycle failed: %s", e)
                processed = False
                time.sleep(2.0)

            if not processed:
                self._stop_event.wait(self.interval)

        logger.info("FAISS worker stopped")

    def _cycle(self) -> bool:
        processed_any = False

        while not self._stop_event.is_set():
            try:
                index, ids, meta = self.memory.load_faiss_state()
            except Exception as e:
                logger.warning("Ошибка чтения состояния FAISS: %s", e)
                self.memory._write_faiss_state(None, [], 0)
                return False

            total = self.memory.count_indexable_entries()
            last_rowid = int(meta.get("last_rowid", 0) or 0)
            lag = max(total - len(ids), 0)
            _set_faiss_lag(lag)

            if lag <= 0:
                break

            batch = self.memory.fetch_entries_since_rowid(
                last_rowid, self.batch_size)
            if not batch:
                break

            texts = [item["text"] for item in batch]
            ids_batch = [item["id"] for item in batch]
            last_rowid = batch[-1]["rowid"]

            try:
                embs = self.memory._embed(texts)
            except Exception as e:
                logger.warning(
                    "Не удалось сгенерировать эмбеддинги (%s), использую hash.", e)
                embs = None

            if index is None:
                rebuild_started = time.perf_counter()
                try:
                    self.memory.reindex_faiss()
                except Exception as e:
                    logger.error("Ошибка при reindex_faiss: %s", e)
                _observe_faiss_rebuild(time.perf_counter() - rebuild_started)
                continue

            try:
                if embs is not None:
                    index.add(embs)
            except Exception as e:
                logger.error("Ошибка при добавлении в индекс: %s", e)
                rebuild_started = time.perf_counter()
                self.memory.reindex_faiss()
                _observe_faiss_rebuild(time.perf_counter() - rebuild_started)
                continue

            ids.extend(ids_batch)
            self.memory._write_faiss_state(
                index, ids, last_rowid, total_indexable=total)
            processed_any = True

        return processed_any


def _set_faiss_lag(value: int | None) -> None:
    if FAISS_LAG_GAUGE is None:
        return
    try:
        if value is None:
            FAISS_LAG_GAUGE.set(float("nan"))
        else:
            FAISS_LAG_GAUGE.set(value)
    except Exception:
        pass


def _observe_faiss_rebuild(duration: float) -> None:
    if FAISS_REBUILD_SECONDS is None:
        return
    try:
        FAISS_REBUILD_SECONDS.observe(max(duration, 0.0))
    except Exception:
        pass


def start_faiss_worker(memory: MemoryMaintainer, *, interval: float = 1.0) -> FaissLagWorker | None:
    worker = FaissLagWorker(memory, interval=interval)
    worker.start()
    return worker


def serve(interval: float = 1.0, batch_size: int = 128) -> None:
    memory = MemoryMaintainer()
    worker = FaissLagWorker(memory, interval=interval, batch_size=batch_size)

    def _handle_signal(signum, frame):
        logger.info("Received signal %s, stopping FAISS worker", signum)
        worker.stop()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    try:
        worker.run_forever()
    finally:
        worker.stop()


def main() -> None:
    parser = argparse.ArgumentParser(description="Nomis FAISS lag worker")
    parser.add_argument("--interval", type=float, default=1.0,
                        help="Polling interval in seconds")
    parser.add_argument(
        "--batch-size", type=int, default=128, help="Max entries per indexing batch"
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO, format="[%(asctime)s] %(levelname)s %(name)s: %(message)s"
    )
    serve(interval=args.interval, batch_size=args.batch_size)


if __name__ == "__main__":
    main()

"""Background worker that ships EventBus events into Continuum DB and snapshots state.

Design goals:
- Best-effort writes: never break the main event loop if DB write fails.
- Timezone-aware timestamps (UTC).
- Snapshots can be disabled via SNAPSHOTS_DISABLED=1 (useful for CI/tests).
- Snapshots happen either by event threshold or by time interval (tick task).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict
from uuid import uuid4

from apps.api.app.db.repos import continuum_repo
from apps.api.app.db.session import get_session
from memory import continuum_db
from memory.continuum_v0_1 import utc_ts
from service import event_bus

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_event(event: dict) -> dict:
    normalized = dict(event)
    normalized.setdefault("id", str(uuid4()))
    normalized.setdefault("ts", utc_ts())
    normalized.setdefault("data", {})
    normalized.setdefault("meta", {})
    return normalized


def _load_house_snapshot() -> dict[str, Any]:
    # Lazy import to avoid hard failures during tooling/CI where engine may be absent.
    from service.conversation_engine import get_house_snapshot  # type: ignore

    return get_house_snapshot()


class SnapshotScheduler:
    def __init__(
        self,
        *,
        event_threshold: int | None = None,
        interval_seconds: int | None = None,
        watermark_path: Path | None = None,
    ) -> None:
        threshold = event_threshold or int(os.getenv("SNAPSHOT_EVENT_THRESHOLD", "20"))
        interval = interval_seconds or int(os.getenv("SNAPSHOT_INTERVAL_SECONDS", "300"))

        self._event_threshold = max(1, threshold)
        self._interval = timedelta(seconds=max(60, interval))

        self._watermark_path = watermark_path or Path("storage/state_snapshot_watermark.json")
        self._watermark_path.parent.mkdir(parents=True, exist_ok=True)

        self._events_since_snapshot = 0
        self._last_snapshot_ts = self._load_watermark()
        self._lock = asyncio.Lock()

    def _load_watermark(self) -> datetime:
        try:
            payload = json.loads(self._watermark_path.read_text(encoding="utf-8"))
            raw = payload.get("ts")
            if not raw:
                raise ValueError("missing ts")
            ts = datetime.fromisoformat(raw)
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            return ts
        except Exception:
            return _utcnow() - self._interval

    def _save_watermark(self, timestamp: datetime) -> None:
        tmp_path = self._watermark_path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps({"ts": timestamp.isoformat()}), encoding="utf-8")
        tmp_path.replace(self._watermark_path)

    async def handle_event(self, event: Dict[str, Any]) -> None:
        # ignore synthetic house snapshots to avoid recursive triggers
        if event.get("event") == "house.snapshot":
            return

        # allow disabling snapshots completely (CI/tests)
        if os.getenv("SNAPSHOTS_DISABLED", "0") == "1":
            return

        self._events_since_snapshot += 1
        now = _utcnow()

        # fast-path: no need to lock if thresholds not reached
        if self._events_since_snapshot < self._event_threshold and (now - self._last_snapshot_ts) < self._interval:
            return

        async with self._lock:
            now = _utcnow()
            if self._events_since_snapshot < self._event_threshold and (now - self._last_snapshot_ts) < self._interval:
                return

            try:
                snapshot = await asyncio.to_thread(_load_house_snapshot)
                await asyncio.to_thread(self._persist_snapshot, snapshot)

                self._events_since_snapshot = 0
                self._last_snapshot_ts = _utcnow()
                self._save_watermark(self._last_snapshot_ts)

                logger.info("state_snapshot persisted", extra={"ts": self._last_snapshot_ts.isoformat()})
            except Exception:
                # best-effort; never crash the daemon
                logger.exception("Failed to capture state snapshot")

    @staticmethod
    def _persist_snapshot(snapshot: dict[str, Any]) -> None:
        with get_session() as session:
            continuum_repo.safe_add_snapshot(
                session,
                conversation_id=None,  # global snapshot (not per-chat)
                state=snapshot,
                note="auto",
            )
            session.commit()


async def run_daemon() -> None:
    continuum_db.init_db()
    scheduler = SnapshotScheduler()

    async def _snapshot_tick() -> None:
        while True:
            await asyncio.sleep(scheduler._interval.total_seconds())
            try:
                await scheduler.handle_event({"event": "tick"})
            except Exception:
                logger.exception("snapshot tick failed")

    asyncio.create_task(_snapshot_tick())

    async for event in event_bus.consume():
        normalized = _normalize_event(event)
        continuum_db.append_event(normalized)
        await scheduler.handle_event(normalized)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_daemon())


if __name__ == "__main__":  # pragma: no cover
    main()

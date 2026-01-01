"""Lightweight telemetry tracker for HTTP and SSE streams."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class StreamRecord:
    stream_id: str
    channel: str
    stream_type: str
    naura_mode: Optional[str]
    started_at: float = field(default_factory=time.time)
    finished_at: Optional[float] = None
    status: Optional[str] = None
    chunk_samples: List[str] = field(default_factory=list)

    def to_snapshot(self) -> Dict[str, object]:
        return {
            "stream_id": self.stream_id,
            "channel": self.channel,
            "stream_type": self.stream_type,
            "naura_mode": self.naura_mode,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "status": self.status,
            "chunks": len(self.chunk_samples),
        }


_RECORDS: Dict[str, StreamRecord] = {}


def reset() -> None:
    _RECORDS.clear()


def stream_started(
    stream_id: str,
    *,
    channel: str,
    stream_type: str,
    naura_mode: str | None = None,
) -> None:
    _RECORDS[stream_id] = StreamRecord(
        stream_id=stream_id,
        channel=channel,
        stream_type=stream_type,
        naura_mode=naura_mode,
    )


def record_chunk(stream_id: str, sample: str) -> None:
    record = _RECORDS.get(stream_id)
    if not record:
        return
    record.chunk_samples.append(sample)


def stream_finished(stream_id: str, status: str) -> None:
    record = _RECORDS.get(stream_id)
    if not record:
        return
    record.status = status
    record.finished_at = time.time()


def snapshot(limit: int = 20) -> List[Dict[str, object]]:
    records = sorted(_RECORDS.values(), key=lambda rec: rec.started_at, reverse=True)
    return [rec.to_snapshot() for rec in records[:limit]]


__all__ = [
    "reset",
    "stream_started",
    "stream_finished",
    "record_chunk",
    "snapshot",
]

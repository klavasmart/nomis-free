"""In-memory metrics buffer for Nomis Web."""

from __future__ import annotations

import collections
from typing import Deque, Dict, List

_METRICS: Deque[Dict[str, float | str | int]] = collections.deque(maxlen=200)


def record(entry: Dict[str, float | str | int]) -> None:
    _METRICS.append(entry)


def snapshot(limit: int = 50) -> List[Dict[str, float | str | int]]:
    return list(_METRICS)[-limit:]

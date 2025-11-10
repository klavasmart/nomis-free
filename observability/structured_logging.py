from __future__ import annotations

import json
import logging
import time
from typing import Any

_LOGGER = logging.getLogger("structured")


def log_event(event: str, **fields: Any) -> None:
    """Emit a structured log line with consistent keys.

    Args:
        event: short event name, e.g. "process_complete".
        **fields: additional structured fields.
    """
    payload: dict[str, Any] = {"event": event, "ts": time.time()}
    payload.update({k: v for k, v in fields.items() if v is not None})
    try:
        _LOGGER.info(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    except Exception:  # pragma: no cover - logging must not break flow
        _LOGGER.info("%s %s", event, payload)

"""Helpers for aggregating mind-loop telemetry for Nomis House."""

from __future__ import annotations

from typing import Any, Dict


def compute_mind_loop_overview(conn: Any) -> Dict[str, Any]:
    """Return a lightweight placeholder overview when no stats pipeline is running."""

    return {
        "latest": {
            "frame_name": None,
            "tone": None,
            "density": None,
            "scroll": None,
        },
        "stats": {
            "frames_last_200": {},
            "patches_last_200": {},
        },
    }


__all__ = ["compute_mind_loop_overview"]

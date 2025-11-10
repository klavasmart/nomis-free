"""Compat entrypoint that now delegates to the unified chat console."""

from __future__ import annotations

from boot.chat_console import run_console


def run() -> int:
    """Launch the chat console (kept for legacy scripts)."""

    return run_console()


if __name__ == "__main__":  # pragma: no cover - manual execution path
    raise SystemExit(run())

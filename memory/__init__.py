"""Memory package exposing persistence helpers for Nomis."""

from __future__ import annotations

import importlib
from types import ModuleType

__all__ = ["store"]


def __getattr__(name: str) -> ModuleType:
    if name == "store":
        module = importlib.import_module("memory.store")
        globals()[name] = module
        return module  # type: ignore[return-value]
    raise AttributeError(name)

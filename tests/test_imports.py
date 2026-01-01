from __future__ import annotations

import importlib


def test_llm_services_importable() -> None:
    module = importlib.import_module("apps.api.app.services.llm")
    assert hasattr(module, "safe_attach_mind_loop_to_metadata")

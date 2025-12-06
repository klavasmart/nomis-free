import importlib

import pytest


@pytest.fixture()
def engine(monkeypatch, tmp_path):
    monkeypatch.setenv("NOMIC_MEMORY_DIR", str(tmp_path))
    module = importlib.import_module("service.conversation_engine")
    return importlib.reload(module)


def test_backend_profile_defaults_to_fast(engine):
    profile = engine.select_backend_profile(None, None, None)
    assert profile == engine.BACKEND_PROFILE_FAST


def test_backend_profile_deep_for_focus_depth(engine):
    profile = engine.select_backend_profile("F", "DEEP_ANALYSIS", [])
    assert profile == engine.BACKEND_PROFILE_DEEP


def test_backend_profile_safe_on_hard_flags(engine):
    profile = engine.select_backend_profile("F", "DEEP_ANALYSIS", ["overheat"])
    assert profile == engine.BACKEND_PROFILE_SAFE

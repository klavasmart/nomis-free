import importlib
import sys
import types

import pytest

import llm_engine.runner as runner


def _install_dummy_backend(monkeypatch, *, env_var: str | None = "NOMIS_LLM_BACKEND"):
    module = types.ModuleType("tests.dummy_backend")

    class DummyBackend:
        def __init__(self):
            self.seen = []

        def generate(self, prompt: str) -> str:
            self.seen.append(prompt)
            return "dummy-response"

        def stream(self, prompt: str):
            yield prompt[:5]
            yield prompt[5:]

    module.DummyBackend = DummyBackend
    sys.modules[module.__name__] = module
    if env_var:
        monkeypatch.setenv(env_var, "tests.dummy_backend.DummyBackend")
    importlib.reload(runner)


def test_runner_uses_custom_backend(monkeypatch):
    _install_dummy_backend(monkeypatch)
    text = runner.generate("sys", "user", "memo")
    assert text == "dummy-response"
    assert runner.current_backend_label() == "dummybackend"
    assert runner.current_backend_path().endswith("DummyBackend")
    runner._reset_backend_for_tests()
    del sys.modules["tests.dummy_backend"]
    monkeypatch.delenv("NOMIS_LLM_BACKEND", raising=False)


def test_runner_stream_falls_back(monkeypatch):
    runner._reset_backend_for_tests()
    monkeypatch.delenv("NOMIS_LLM_BACKEND", raising=False)
    monkeypatch.setenv("MODE", "embedded")
    chunks = list(runner.stream("sys", "ping", "memo"))
    assert chunks
    assert "Nomis" in "".join(chunks)
    runner._reset_backend_for_tests()


def test_backend_profile_override(monkeypatch):
    monkeypatch.delenv("NOMIS_LLM_BACKEND", raising=False)
    _install_dummy_backend(monkeypatch, env_var="NOMIS_LLM_BACKEND_DEEP")
    runner._reset_backend_for_tests()
    text = runner.generate("sys", "user", "memo", backend_profile="deep")
    assert text == "dummy-response"
    assert runner.current_backend_label() == "dummybackend"
    runner._reset_backend_for_tests()
    del sys.modules["tests.dummy_backend"]
    monkeypatch.delenv("NOMIS_LLM_BACKEND_DEEP", raising=False)


def test_backend_argument_overrides_selector(monkeypatch):
    monkeypatch.delenv("NOMIS_LLM_BACKEND", raising=False)
    monkeypatch.delenv("NOMIS_LLM_BACKEND_DEEP", raising=False)
    _install_dummy_backend(monkeypatch, env_var=None)
    runner._reset_backend_for_tests()

    text = runner.generate(
        "sys",
        "user",
        "memo",
        backend="tests.dummy_backend.DummyBackend",
    )
    assert text == "dummy-response"
    assert runner.current_backend_label() == "dummybackend"

    runner._reset_backend_for_tests()
    del sys.modules["tests.dummy_backend"]

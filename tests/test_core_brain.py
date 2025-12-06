import pytest

from core.brain import Brain


class _DummyMemory:
    def __init__(self):
        self.added = []

    def add(self, role, text, meta=None):
        self.added.append((role, text, meta))

    def search(self, query, top_k=5):
        return []


class _StubLLM:
    def __init__(self, reply: str):
        self.reply = reply
        self.calls = []

    def create_chat_completion(self, *, messages, temperature, max_tokens, stream=False):
        self.calls.append(
            {
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": stream,
            }
        )
        return {"choices": [{"message": {"content": self.reply}}]}


def test_brain_generates_reply(monkeypatch):
    mem = _DummyMemory()
    brain = Brain(memory=mem)
    monkeypatch.setattr(brain, "_llm", _StubLLM("привет"))

    reply = brain.ask("Привет, Nomis")

    assert reply == "привет"
    assert mem.added[0][0] == "user"
    assert mem.added[-1][0] == "assistant"


def test_brain_stream_fallback(monkeypatch):
    mem = _DummyMemory()
    brain = Brain(memory=mem)

    class _ErrorLLM(_StubLLM):
        def create_chat_completion(self, *_, **__):
            raise RuntimeError("fail")

    monkeypatch.setattr(brain, "_llm", _ErrorLLM(""))
    chunks = list(brain.stream("test"))

    assert chunks  # fallback path produces text

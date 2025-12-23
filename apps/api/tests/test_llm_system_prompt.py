from apps.api.app.services.llm import _build_payload


def test_build_payload_adds_system_prompt() -> None:
    payload = _build_payload(
        "who are you?",
        {"messages": []},
        system_prompt="You are Nomis",
    )
    first = payload["messages"][0]
    assert first["role"] == "system"
    assert first["content"].startswith("You are Nomis")
    assert payload["messages"][1]["role"] == "user"


def test_build_payload_merges_existing_system() -> None:
    payload = _build_payload(
        "ping",
        {
            "messages": [
                {"role": "system", "content": "Base context"},
            ]
        },
        system_prompt="Chat prompt",
    )
    first = payload["messages"][0]
    assert "Chat prompt" in first["content"]
    assert "Base context" in first["content"]
    assert first["content"].startswith("Chat prompt")

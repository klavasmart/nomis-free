"""Console chat entrypoint that bridges the Architect and Nomis through chat_api."""

from __future__ import annotations

from typing import Any

from service import chat_api

try:  # pragma: no cover - voice layer may be absent in tests
    from voice.speech_out import speak_text
except Exception:  # pragma: no cover - graceful fallback when voice absent

    # type: ignore[redef]
    def speak_text(text: str, privacy_mode: bool = False) -> None:
        mode_tag = "PRIV" if privacy_mode else "VOICE"
        print(f"[{mode_tag}] {text}")


PROMPT = "Архитектор> "
NOMIS_LABEL = "Nomis>"


def _emit_response(payload: dict[str, Any]) -> None:
    text = payload.get("text_for_architect") or ""
    if text:
        print(f"{NOMIS_LABEL} {text}")

    voice_text = payload.get("voice_text") or ""
    voice_privacy = bool(payload.get("voice_privacy"))
    extras = payload.get("extras") or {}
    voice_already_played = extras.get("voice_emitted") is True
    if voice_text and not voice_already_played:
        speak_text(voice_text, privacy_mode=voice_privacy)


def run_console() -> int:
    """Run a blocking console loop that proxies IO to the chat API."""

    session_start = chat_api.start_session()
    session_id = session_start["session_id"]
    _emit_response(session_start["reply"])

    active = True
    while active:
        try:
            user_text = input(PROMPT)
        except EOFError:
            print()
            farewell = chat_api.end_session(session_id, reason="eof")
            _emit_response(farewell)
            break
        except KeyboardInterrupt:
            print()
            farewell = chat_api.end_session(session_id, reason="interrupt")
            _emit_response(farewell)
            break

        stripped = user_text.strip()
        if not stripped:
            continue

        response = chat_api.send_message(session_id, stripped)
        _emit_response(response)

        if response.get("type") == "exit":
            farewell = chat_api.end_session(session_id)
            _emit_response(farewell)
            active = False

    return 0


def main() -> int:
    """CLI entrypoint wrapper."""

    return run_console()


if __name__ == "__main__":  # pragma: no cover - manual execution path
    raise SystemExit(run_console())

"""Speech output stub for future text-to-speech integration."""

from __future__ import annotations


def speak_text(text: str, privacy_mode: bool = False) -> None:
    """Render Nomis response with a placeholder voice output.

    Parameters
    ----------
    text:
        Phrase that Nomis should pronounce.
    privacy_mode:
        When ``True`` the utterance represents a concise, service-level
        confirmation (backup, status, debug toggles). Real TTS integration will
        use this flag to switch to a more discreet tone or audio device. Normal
        dialogue keeps ``privacy_mode`` set to ``False`` for warm, conversational
        speech.

    Notes
    -----
    In the current stub the message is printed to stdout. A future TTS backend
    should be wired here without touching the rest of the system.
    """

    mode_tag = "PRIV" if privacy_mode else "VOICE"
    print(f"[{mode_tag}] {text}")

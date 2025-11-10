"""Speech input stub for future audio transcription."""

from __future__ import annotations


def transcribe_audio(bytes_data: bytes) -> str:
    """Convert incoming audio to text (stub implementation)."""

    # Placeholder for ASR integration; keeps API stable while voice is evolving.
    return "speech input not yet implemented"


def capture_and_transcribe() -> str:
    """Capture live audio from the Architect and return recognised text.

    The current implementation is a placeholder: REPL still reads from stdin.
    When automatic speech recognition lands, this function will route the
    Architect's microphone stream through an ASR backend and return the same
    textual commands Nomis already understands. Voice input and typed commands
    share a single line of intent from одного и того же Архитектора — нет
    второго пользователя.
    """

    return "speech capture not yet implemented"

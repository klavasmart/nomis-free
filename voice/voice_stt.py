#!/usr/bin/env python3
# tiny placeholder for STT integration


def listen_once():
    """Replace this with real STT (Vosk) capture. For now read from stdin."""
    try:
        return input("[STT placeholder] Type text and press Enter: ")
    except EOFError:
        return ""


if __name__ == "__main__":
    print("Test listen_once():", listen_once())

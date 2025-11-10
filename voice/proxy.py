#!/usr/bin/env python3
import requests

from voice.voice_stt import listen_once
from voice.voice_tts import speak

AGENT = "http://127.0.0.1:8002/ask"

if __name__ == "__main__":
    while True:
        text = listen_once()
        if not text:
            continue
        try:
            r = requests.post(AGENT, json={"text": text}, timeout=10).json()
            ans = r.get("answer", "")
        except Exception as e:
            ans = f"[agent error] {e}"
        speak(ans)

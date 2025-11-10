#!/usr/bin/env python3
# tiny placeholder for TTS integration


def speak(text):
    try:
        import pyttsx3

        engine = pyttsx3.init()
        engine.say(text)
        engine.runAndWait()
    except Exception:
        print("[TTS placeholder] ", text)


if __name__ == "__main__":
    speak("Привет от Nomis (TTS test)")

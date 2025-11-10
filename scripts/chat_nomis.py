#!/usr/bin/env python3
import json
import os

import requests

NOMIS_URL = os.getenv("NOMIS_URL", "http://127.0.0.1:8090/process")


def chat():
    print("🧠 Nomis CLI — напиши что-нибудь (или 'exit' для выхода)\n")
    session_id = None
    headers = {"Content-Type": "application/json"}

    while True:
        try:
            user_input = input("Ты: ").strip()
            if not user_input:
                continue
            if user_input.lower() in {"exit", "quit"}:
                print("👋 Завершено.")
                break

            payload = {"text": user_input}
            if session_id:
                payload["session_id"] = session_id

            r = requests.post(NOMIS_URL, headers=headers,
                              data=json.dumps(payload), timeout=60)
            if r.status_code != 200:
                print(f"⚠️ Ошибка HTTP {r.status_code}: {r.text}")
                continue

            data = r.json()
            text = data.get("text") or data.get("final") or "[нет текста]"
            session_id = data.get("session_id", session_id)
            print(f"Nomis: {text}\n")

        except KeyboardInterrupt:
            print("\n👋 Прервано пользователем.")
            break
        except Exception as e:
            print(f"⚠️ Ошибка: {e}")


if __name__ == "__main__":
    chat()

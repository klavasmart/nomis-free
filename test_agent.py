import requests

r = requests.post(
    "http://127.0.0.1:8002/ask",
    json={"text": "Привет, Nomis"}
)
print(r.json())

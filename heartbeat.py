import time, json
while True:
    with open("continuum.json") as f:
        data = json.load(f)
    print(f"[{time.strftime('%H:%M:%S')}] Пульс континуума: {data['status']}")
    time.sleep(86400)  # раз в сутки

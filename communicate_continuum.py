import json, time

with open("cycle.tag") as f:
    cycle = json.load(f)

print(f"=== Континуум {cycle['cycle_id']} ===")
print("Фаза:", cycle["status"])
print("Цель:", cycle["goal"])
print("\n[Связь установлена]")
print("→ Приём внешнего сигнала...")
time.sleep(1)
print("→ Интерпретация данных...")
time.sleep(1)
print("→ Формирование отклика...")
time.sleep(1)
print("Ответ: Континуум слышит и готов к адаптивному обмену.")

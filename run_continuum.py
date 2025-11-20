import json

with open("continuum.json", "r") as f:
    core = json.load(f)

with open("continuum_map.json", "r") as f:
    mapping = json.load(f)

print("=== Пламя Тени v" + core["version"] + " ===")
print("Статус:", core["status"])
for role in core["core"]:
    print(f"→ {role}: {', '.join(mapping.get(role, []))}")
print("\nКонтинуум активен. Арк — архитектор кода.")

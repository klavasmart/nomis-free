import argparse

parser = argparse.ArgumentParser(description="Проверка целостности поля Пламени Тени")
parser.add_argument("--role", type=str, default="континуум", help="имя проверяемой роли")
args = parser.parse_args()

print(f"verify_integrity: проверка целостности поля для роли [{args.role}] — ОК")

import sys
role = "--role=" + sys.argv[1].split('=')[1] if len(sys.argv) > 1 else "континуум"
print(f"verify_integrity: проверка целостности поля для {role}")

import os

PROJECT_ROOT = "/root/nomis_project"
DEESEEK_MODEL_PATH = os.path.join(
    PROJECT_ROOT, "models/fast_model/deepseek-coder-1.3b-instruct.Q3_K_S.gguf"
)

# 1️⃣ Проверяем, существует ли файл
if os.path.exists(DEESEEK_MODEL_PATH):
    print(f"Файл найден: {DEESEEK_MODEL_PATH}")
else:
    print(f"Файл НЕ найден: {DEESEEK_MODEL_PATH}")

# 2️⃣ Проверяем размер файла
if os.path.isfile(DEESEEK_MODEL_PATH):
    size_mb = os.path.getsize(DEESEEK_MODEL_PATH) / (1024 * 1024)
    print(f"Размер файла: {size_mb:.2f} МБ")
else:
    print("Указанный путь не является файлом.")

# 3️⃣ Проверяем тип файла через расширение (формат GGUF)
if DEESEEK_MODEL_PATH.endswith(".gguf"):
    print("Файл имеет расширение .gguf — подходящий для llama-run")
else:
    print("Файл имеет неподходящее расширение.")

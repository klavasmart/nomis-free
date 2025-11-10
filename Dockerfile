FROM ubuntu:22.04

# базовые утилиты
RUN apt-get update && apt-get install -y \
    build-essential cmake git python3 python3-pip

# рабочая директория
WORKDIR /work/llama.cpp

# копируем проект внутрь контейнера
COPY ./llama.cpp /work/llama.cpp

# сборка llama-run
RUN mkdir -p build && cd build && cmake .. && make -j$(nproc)

# рабочая директория проекта
WORKDIR /work

# Python зависимости
COPY requirements.txt /work/
RUN pip install --no-cache-dir -r requirements.txt

# команда по умолчанию
CMD ["bash"]

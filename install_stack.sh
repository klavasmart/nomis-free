#!/bin/bash

# ---------------------------------
# Установка стека и зависимостей Nomis / Naura
# ---------------------------------

# 1️⃣ Обновление системы
sudo apt update && sudo apt upgrade -y

# 2️⃣ Установка необходимых OS-пакетов
sudo apt install -y \
    ffmpeg \
    sox \
    tesseract-ocr \
    redis-server \
    build-essential \
    python3-venv \
    python3-pip \
    git \
    libsndfile1

# 3️⃣ Создание виртуального окружения (venv)
BASE_DIR=~/nomis_project
VENV_DIR=$BASE_DIR/venv

python3 -m venv $VENV_DIR
source $VENV_DIR/bin/activate

# 4️⃣ Обновление pip и setuptools
pip install --upgrade pip setuptools wheel

# 5️⃣ Установка Python-зависимостей
pip install --upgrade \
    whisper \
    whisperx \
    transformers \
    sentence-transformers \
    faiss-cpu \
    torch \
    accelerate \
    peft \
    bitsandbytes \
    TTS \
    sounddevice \
    soundfile \
    pydub \
    ffmpeg-python \
    fastapi \
    "uvicorn[standard]" \
    python-multipart \
    python-telegram-bot \
    rq \
    redis \
    sqlalchemy \
    alembic \
    tqdm \
    pytesseract \
    pypdf \
    ebooklib

# 6️⃣ Проверка установки Redis
sudo systemctl enable redis-server
sudo systemctl start redis-server
redis-cli ping

echo "✅ Стек и все зависимости установлены успешно!"
echo "Активируйте окружение перед работой: source $VENV_DIR/bin/activate"

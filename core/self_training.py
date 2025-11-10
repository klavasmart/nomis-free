def train_model(data=None):
    print("Запуск self-training...")
    if data:
        print(f"Обучаем на {len(data)} примерах")
    else:
        print("Нет данных для обучения")


if __name__ == "__main__":
    train_model([{"x": 1, "y": 1}])

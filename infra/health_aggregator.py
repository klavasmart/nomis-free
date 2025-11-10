def aggregate_metrics(metrics):
    print("Агрегация метрик:", metrics)
    return sum(metrics) / len(metrics) if metrics else 0


if __name__ == "__main__":
    print(aggregate_metrics([0.9, 0.95, 0.85]))

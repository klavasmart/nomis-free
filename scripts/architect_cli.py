#!/usr/bin/env python3
import argparse

from architect.deepseek_engine import DeepseekEngine


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt", help="Отправить запрос Архитектору")
    parser.add_argument("--search", help="Искать в памяти Архитектора")
    args = parser.parse_args()

    engine = DeepseekEngine("memory/architect")

    if args.prompt:
        print(engine.ask(args.prompt))
    elif args.search:
        results = engine.search_history(args.search)
        if not results:
            print("Ничего не найдено.")
        else:
            for row in results:
                print(f"[{row[0]}] {row[1]} → {row[2]}")


if __name__ == "__main__":
    main()

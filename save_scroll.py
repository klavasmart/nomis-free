#!/usr/bin/env python3
import datetime
import os
import re
import sys

BASE_DIR = os.path.join(os.path.dirname(__file__), "memory", "continuum")


def slugify(text):
    text = text.lower()
    text = re.sub(r"[^a-z0-9а-яё№]+", "_", text)
    return text.strip("_")


def save_scroll(title, content):
    os.makedirs(BASE_DIR, exist_ok=True)
    today = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = slugify(title)[:60]
    filename = f"svitok_{today}__{slug}.md"
    path = os.path.join(BASE_DIR, filename)
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"# {title}\n\n")
        f.write(content.strip() + "\n")
    print(f"✅ Свиток сохранён: {path}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print('Использование: python3 save_scroll.py "Заголовок" "Текст"')
        sys.exit(1)
    title = sys.argv[1]
    content = sys.argv[2]
    save_scroll(title, content)

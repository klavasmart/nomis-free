# Translation Engine API stub
import sqlite3
from translation_engine.src.translate import translate_text
DB_PATH = "translation_engine/db/nomis_translation.sqlite"
def api_translate(text):
    print(f"Translating via stub API: {text}")
    return translate_text(text)
if __name__ == "__main__":
    print(api_translate("Hello"))

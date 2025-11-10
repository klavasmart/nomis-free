# Telegram Adapter stub
from core.response_scheduler import schedule_response

RESULT_FILE = "results/adapter_telegram_result.txt"


def handle_message(message):
    schedule_response(message)
    msg = "Telegram stub processed message"
    print(msg)
    with open(RESULT_FILE, "w") as f:
        f.write(msg)


if __name__ == "__main__":
    handle_message("Test Telegram message")

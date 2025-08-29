# Webhook Adapter stub
from core.response_scheduler import schedule_response
RESULT_FILE = "results/adapter_webhook_result.txt"

def handle_webhook(payload):
    schedule_response(str(payload))
    msg = "Webhook stub executed"
    print(msg)
    with open(RESULT_FILE, "w") as f:
        f.write(msg)

if __name__ == "__main__":
    handle_webhook({"event":"test"})

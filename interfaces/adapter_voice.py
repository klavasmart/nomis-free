# Voice Adapter stub
from core.response_scheduler import schedule_response

RESULT_FILE = "results/adapter_voice_result.txt"


def handle_voice(input_audio):
    schedule_response("voice_input_stub")
    msg = "Voice stub processed audio"
    print(msg)
    with open(RESULT_FILE, "w") as f:
        f.write(msg)


if __name__ == "__main__":
    handle_voice("audio_stub")

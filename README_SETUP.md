# Nomis - Quick Setup

1. Place quantized model at: models/mistral-7b/mistral-7b-q4_K_M.gguf
2. Build llama.cpp: ./scripts/build_llama.sh
3. Create virtualenvs and install requirements for memory_engine, agent, jan, voice
   python3 -m venv memory_engine/venv && memory_engine/venv/bin/pip install fastapi uvicorn
   python3 -m venv agent/venv && agent/venv/bin/pip install fastapi uvicorn requests
   (voice: pyttsx3, vosk if desired)
4. Start services (dev): python3 bin/nomisctl start

See services/supervisord_nomis.conf for production-style autostart under supervisord.

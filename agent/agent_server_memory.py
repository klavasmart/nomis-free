import uvicorn
from fastapi import FastAPI, Request
import httpx

app = FastAPI()
MEMORY_URL = "http://127.0.0.1:8001"
LLAMA_URL = "http://127.0.0.1:9000/v1/completions"
MODEL_NAME = "deepseek-llm-7b-base.Q4_K_M.gguf"

@app.post("/ask")
async def ask(request: Request):
    data = await request.json()
    text = data.get("text", "")
    
    # Получаем контекст из памяти
    async with httpx.AsyncClient() as client:
        mem_resp = await client.post(f"{MEMORY_URL}/recall", json={"query": text})
        memory_context = mem_resp.json().get("context", "")
    
    # Формируем промпт с контекстом
    prompt = f"{memory_context}\nПользователь: {text}\nNomis:"
    
    # Отправляем на LLaMA-сервер
    async with httpx.AsyncClient() as client:
        llm_resp = await client.post(
            LLAMA_URL,
            json={"model": MODEL_NAME, "prompt": prompt, "max_tokens": 200}
        )
        answer = llm_resp.json()["choices"][0]["text"]
    
    # Сохраняем ответ в память
    async with httpx.AsyncClient() as client:
        await client.post(f"{MEMORY_URL}/remember", json={"text": f"User: {text}\nNomis: {answer}"})
    
    return {"answer": answer}

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=9002)

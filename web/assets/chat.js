const statusEl = document.getElementById('status-indicator');
const messagesEl = document.getElementById('messages');
const formEl = document.getElementById('chat-form');
const inputEl = document.getElementById('chat-input');

let busy = false;

function addMessage(role, text, {streaming = false} = {}) {
  const message = document.createElement('article');
  message.className = `message ${role}`;
  const meta = document.createElement('div');
  meta.className = 'meta';
  meta.textContent = role === 'user' ? 'Пользователь' : 'Nomis';
  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  bubble.textContent = text;
  message.appendChild(meta);
  message.appendChild(bubble);
  if (streaming) {
    bubble.dataset.streaming = 'true';
  }
  messagesEl.appendChild(message);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return bubble;
}

async function sendMessage(event) {
  event.preventDefault();
  if (busy) return;
  const text = inputEl.value.trim();
  if (!text) return;

  addMessage('user', text);
  inputEl.value = '';
  inputEl.focus();
  setBusy(true);

  try {
    const bubble = addMessage('assistant', '…', {streaming: true});
    await streamResponse(text, bubble);
  } catch (err) {
    console.error(err);
    addMessage('assistant', 'Не удалось получить ответ. Попробуйте ещё раз.');
  } finally {
    setBusy(false);
  }
}

async function streamResponse(text, bubbleEl) {
  const payload = {
    text,
    meta: { surface: 'web-chat', timestamp: new Date().toISOString() }
  };

  const response = await fetch('/process/sse', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  if (!response.ok || !response.body) {
    const fallback = await fallbackCall(payload);
    bubbleEl.textContent = fallback;
    return;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let streamBuffer = '';
  let messageBuffer = '';

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    streamBuffer += decoder.decode(value, { stream: true });

    let boundary;
    while ((boundary = streamBuffer.indexOf('\n\n')) !== -1) {
      const rawEvent = streamBuffer.slice(0, boundary);
      streamBuffer = streamBuffer.slice(boundary + 2);

      let eventType = 'message';
      const dataLines = [];
      for (const line of rawEvent.split('\n')) {
        if (line.startsWith('event:')) {
          eventType = line.slice(6).trim();
        } else if (line.startsWith('data:')) {
          dataLines.push(line.slice(5).trimStart());
        }
      }

      if (!dataLines.length) continue;
      const payloadText = dataLines.join('\n');
      if (payloadText === '[DONE]') {
        streamBuffer = '';
        reader.cancel().catch(() => {});
        return;
      }

      if (eventType === 'nomis') {
        // служебные события, просто пропускаем
        continue;
      }

      messageBuffer += payloadText;
      bubbleEl.textContent = messageBuffer;
      messagesEl.scrollTop = messagesEl.scrollHeight;
    }
  }

  if (streamBuffer.trim().length) {
    messageBuffer += streamBuffer.trim();
    bubbleEl.textContent = messageBuffer;
  }
}

async function fallbackCall(payload) {
  const res = await fetch('/process', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  if (!res.ok) throw new Error('process failed');
  const data = await res.json();
  return data.text || 'Нет ответа';
}

function setBusy(state) {
  busy = state;
  formEl.querySelector('button').disabled = state;
  statusEl.textContent = state ? 'обработка…' : 'на связи';
}

formEl.addEventListener('submit', sendMessage);

async function initialise() {
  try {
    const res = await fetch('/models/health');
    const data = await res.json();
    statusEl.textContent = data.ok ? 'на связи' : 'LLM не отвечает';
  } catch (_) {
    statusEl.textContent = 'ошибка подключения';
  }
}

initialise();

/* === nomis session hook (auto) === */
(function(){
  try{
    if (window._nomisFetchWrapped) return;
    window._nomisFetchWrapped = true;
    const origFetch = window.fetch;
    const getSID = () => localStorage.getItem("nomis.sid");
    const setSID = (v) => { if (v && !getSID()) { localStorage.setItem("nomis.sid", v); } };
    window.fetch = async function(input, init){
      try{
        const url = (typeof input==="string" ? input : (input && input.url) || "") + "";
        if (init && (init.method||"").toUpperCase()==="POST" && /\/process$/.test(url) && !(init.headers||{})["Accept"]?.includes("text/event-stream")) {
          if (init.body && typeof init.body==="string" && init.body.trim().startsWith("{")){
            try{
              const obj = JSON.parse(init.body);
              if (!obj.session_id) { const sid = getSID(); if (sid) obj.session_id = sid; }
              init.body = JSON.stringify(obj);
            }catch(e){}
          }
          const resp = await origFetch(input, init);
          try{
            const clone = resp.clone();
            const ct = (clone.headers.get("content-type")||"");
            if (ct.includes("application/json")){
              const j = await clone.json();
              if (j && j.session_id) setSID(j.session_id);
            }
          }catch(e){}
          return resp;
        }
        return origFetch(input, init);
      }catch(e){
        return origFetch(input, init);
      }
    };
    window.nomisGetSID = getSID;
  }catch(e){}
})();

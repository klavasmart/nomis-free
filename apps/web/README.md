# Nomis Web (Next.js) skeleton

Next.js 14 + Tailwind + Zustand scaffold for the GPTChat-style UI. The current iteration
implements:

* Left sidebar with chat list (wired to `/api/chats`)
* Center message column with placeholder data
* Composer with Shift+Enter support

## Development

```bash
cd apps/web
npm install
npm run dev
```

By default the app talks to `http://wsl.localhost:8081` (set via `.env.local`).
Override by editing `apps/web/.env.local` and/or exporting `NEXT_PUBLIC_NOMIS_API`.

## Connecting from Windows ↔ WSL

1. **Bind FastAPI to all interfaces.** `./bin/api-up` now auto-uses `0.0.0.0` inside WSL.
2. **Allow the browser origin.** `apps/api/.env` already whitelists `http://wsl.localhost:3000`.
3. **Share the API base with Next.** `.env.local` ships with `NEXT_PUBLIC_NOMIS_API=http://wsl.localhost:8081`.

If you prefer a dev proxy, add to `vite.config.ts`/`next.config.js`:

```ts
export default defineConfig({
  server: {
    proxy: {
      '/v1': {
        target: 'http://wsl.localhost:8081',
        changeOrigin: true,
        ws: true,
      },
    },
  },
})
```

## Streaming (SSE) в браузере

`useChatStore` уже использует `fetch()` + `ReadableStream` (`app/lib/sse.ts`).
Минимальный пример для произвольного вызова:

```ts
const resp = await fetch(`${API}/v1/chat/completions`, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ messages, stream: true }),
})
const reader = resp.body!.getReader()
const decoder = new TextDecoder()
while (true) {
  const { value, done } = await reader.read()
  if (done) break
  const chunk = decoder.decode(value, { stream: true })
  // parse "data: {...}\n\n"
}
```

## Быстрая диагностика

* **CORS/blocked:** Network → запрос красный, статус пустой → перезагрузить c Ctrl+F5, проверить `NOMIS_WEB_CORS_ORIGINS` (JSON-массив Origins).
* **404/500:** Wrong base URL → сравнить `NEXT_PUBLIC_NOMIS_API` и `curl http://wsl.localhost:8081/api/health/ready`.
* **(failed):** API не доступен из Windows → `API_HOST` должен быть `0.0.0.0`, проверка `http://wsl.localhost:8081/api/health/ready` в Edge/Chrome.

## Next steps

* Wire real messages + SSE stream (React Query / EventSource)
* Markdown + code block renderer
* Drag & drop attachments + previews
* Session settings + theming + hotkeys

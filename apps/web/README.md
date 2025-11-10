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
npm run dev # assumes API at http://127.0.0.1:8081
```

Set `NEXT_PUBLIC_NOMIS_API` to point at the FastAPI service.

## Next steps

* Wire real messages + SSE stream (React Query / EventSource)
* Markdown + code block renderer
* Drag & drop attachments + previews
* Session settings + theming + hotkeys

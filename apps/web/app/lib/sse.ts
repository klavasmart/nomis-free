export type SSEStartEvent = {
  message_id: string
  request_id?: string
  parent_id?: string | null
  supersedes_id?: string | null
  regen_of?: string | null
}

export type SSEHandlers = {
  onStart?: (payload: SSEStartEvent) => void
  onChunk?: (delta: string) => void
  onDone?: (payload?: unknown) => void
  onError?: (err: unknown) => void
  onReused?: (payload: unknown) => void
}

export async function ssePost(
  url: string,
  payload: Record<string, unknown>,
  handlers: SSEHandlers,
  signal?: AbortSignal
) {
  const onError = handlers.onError ?? ((message: unknown, err?: unknown) => {
    console.error('[sse]', message, err)
  })
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify(payload),
    signal,
  })
  if (!res.body) {
    onError('No response body')
    return
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      let idx
      while ((idx = buffer.indexOf('\n\n')) !== -1) {
        const block = buffer.slice(0, idx)
        buffer = buffer.slice(idx + 2)
        const lines = block.split('\n')
        let event = 'message'
        let data = ''
        for (const line of lines) {
          if (line.startsWith('event: ')) event = line.slice(7).trim()
          else if (line.startsWith('data: ')) data += line.slice(6)
        }
        if (!data) continue
        try {
          const parsed = JSON.parse(data)
          if (event === 'start' && handlers.onStart) {
            handlers.onStart(parsed)
          } else if (event === 'chunk' && typeof parsed.delta === 'string') {
            handlers.onChunk?.(parsed.delta)
          } else if (event === 'reused' && handlers.onReused) {
            handlers.onReused(parsed)
          } else if (event === 'done') {
            handlers.onDone?.(parsed)
          } else if (event === 'error') {
            onError(parsed)
          }
        } catch (err) {
          onError('Failed to process SSE block', err)
        }
      }
    }
  } catch (err) {
    if (!(signal && (err as Error).name === 'AbortError')) {
      onError('SSE transport error', err)
    }
  }
}

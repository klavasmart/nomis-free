import type { Message } from './api'

const warnedContexts = new Set<string>()

function devWarn(context: string, payload: unknown) {
  if (process.env.NODE_ENV === 'production') return
  const key =
    context +
    (payload && typeof payload === 'object'
      ? `:${Object.keys(payload as Record<string, unknown>).sort().join(',')}`
      : ':primitive')
  if (warnedContexts.has(key)) return
  warnedContexts.add(key)
  console.warn(`[${context}] unexpected messages payload`, payload)
}

const toMessageArray = (value: unknown[]): Message[] => {
  return value.filter((item): item is Message => {
    return Boolean(
      item &&
        typeof item === 'object' &&
        'id' in item &&
        'role' in item &&
        'content' in item
    )
  })
}

export function normalizeMessageList(input: unknown, context = 'messages'): Message[] {
  if (
    input &&
    typeof input === 'object' &&
    Array.isArray((input as { messages?: unknown }).messages)
  ) {
    return toMessageArray((input as { messages: unknown[] }).messages)
  }

  if (Array.isArray(input)) {
    return toMessageArray(input)
  }

  if (
    input &&
    typeof input === 'object' &&
    Array.isArray((input as { items?: unknown }).items)
  ) {
    return toMessageArray((input as { items: unknown[] }).items)
  }

  if (input && typeof input === 'object') {
    const values = Object.values(input as Record<string, unknown>)
    const filtered = toMessageArray(values)
    if (filtered.length) {
      return filtered.sort((a, b) => {
        const aTime = a.created_at ? Date.parse(a.created_at) : 0
        const bTime = b.created_at ? Date.parse(b.created_at) : 0
        return aTime - bTime
      })
    }
  }

  if (input) {
    devWarn(context, input)
  }
  return []
}

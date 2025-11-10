'use client'

export type Chat = {
  id: string
  title: string
  archived: boolean
  updated_at: string
  system_prompt?: string | null
}

export const API_BASE = process.env.NEXT_PUBLIC_NOMIS_API ?? 'http://127.0.0.1:8081'

export async function fetchChats(): Promise<Chat[]> {
  const res = await fetch(`${API_BASE}/api/chats`, { cache: 'no-store' })
  if (!res.ok) throw new Error('Failed to load chats')
  return res.json()
}

export async function createChat(title?: string) {
  const res = await fetch(`${API_BASE}/api/chats`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title })
  })
  if (!res.ok) throw new Error('Failed to create chat')
  return res.json()
}

export async function updateChat(chatId: string, payload: { title?: string; archived?: boolean; system_prompt?: string | null }) {
  const res = await fetch(`${API_BASE}/api/chats/${chatId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })
  if (!res.ok) throw new Error('Failed to update chat')
  return res.json()
}

export type Attachment = {
  id: string
  filename: string
  mimetype: string
  size?: number
}

export type Citation = {
  chunk_id: string
  file_id: string
  filename?: string
  highlight?: string
  start?: number
  end?: number
  score?: number
}

export type MessageMetadata = {
  citations?: Citation[]
}

export type Message = {
  id: string
  parent_id?: string | null
  supersedes_id?: string | null
  superseded_by_id?: string | null
  role: string
  status: string
  content: string
  created_at: string
  attachments?: Attachment[]
  metadata?: MessageMetadata
  request_id?: string | null
  params?: Record<string, unknown> | null
}

export type SearchHit = {
  message_id: string
  highlight: string
  score: number
}

export async function fetchMessages(chatId: string): Promise<Message[]> {
  const res = await fetch(`${API_BASE}/api/chats/${chatId}/messages`, { cache: 'no-store' })
  if (!res.ok) throw new Error('Failed to load messages')
  return res.json()
}

export async function postMessage(chatId: string, content: string, attachments?: Attachment[]) {
  const res = await fetch(`${API_BASE}/api/chats/${chatId}/messages?sync=1`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ content, attachments })
  })
  if (!res.ok) throw new Error('Failed to send message')
  return res.json()
}

export async function uploadFile(file: File) {
  const form = new FormData()
  form.append('file', file)
  const res = await fetch(`${API_BASE}/api/files`, {
    method: 'POST',
    body: form
  })
  if (!res.ok) throw new Error('Не удалось загрузить файл')
  const data = await res.json()
  return {
    id: data.id,
    filename: data.filename,
    mimetype: data.mimetype,
    size: data.size,
    url: `${API_BASE}/api/files/${data.id}`
  }
}

export type ModelInfo = { id: string; name: string; max_tokens: number }

export async function fetchModels(): Promise<ModelInfo[]> {
  const res = await fetch(`${API_BASE}/api/models`)
  if (!res.ok) throw new Error('Failed to load models')
  return res.json()
}

export async function searchMessages(chatId: string, q: string): Promise<SearchHit[]> {
  const params = new URLSearchParams({ q })
  const res = await fetch(`${API_BASE}/api/chats/${chatId}/search?${params.toString()}`)
  if (!res.ok) throw new Error('Failed to search')
  return res.json()
}

export type FileChunk = {
  file_id: string
  filename: string
  mimetype?: string
  start: number
  end: number
  text: string
}

export async function readFiles(chatId: string, fileIds: string[]): Promise<FileChunk[]> {
  const res = await fetch(`${API_BASE}/api/tools/files.read`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ chat_id: chatId, file_ids: fileIds }),
  })
  if (!res.ok) throw new Error('Failed to read files')
  const data = await res.json()
  return data.chunks || []
}

export type Prompt = {
  id: string
  title: string
  body: string
  tags?: string[]
  hotkey?: string
  created_at: string
  updated_at: string
}

export async function fetchPrompts(): Promise<Prompt[]> {
  const res = await fetch(`${API_BASE}/api/prompts`, { cache: 'no-store' })
  if (!res.ok) throw new Error('Failed to load prompts')
  return res.json()
}

export async function createPrompt(payload: { title: string; body: string; tags?: string[]; hotkey?: string }) {
  const res = await fetch(`${API_BASE}/api/prompts`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error('Failed to create prompt')
  return res.json()
}

export async function updatePrompt(promptId: string, payload: { title?: string; body?: string; tags?: string[]; hotkey?: string }) {
  const res = await fetch(`${API_BASE}/api/prompts/${promptId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error('Failed to update prompt')
  return res.json()
}

export async function deletePrompt(promptId: string) {
  const res = await fetch(`${API_BASE}/api/prompts/${promptId}`, { method: 'DELETE' })
  if (!res.ok) throw new Error('Failed to delete prompt')
  return res.json()
}

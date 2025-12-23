'use client'

import { create } from 'zustand'
import {
  Chat,
  Message,
  Attachment,
  fetchChats,
  createChat,
  fetchMessages,
  fetchModels,
  ModelInfo,
  updateChat,
  API_BASE,
  searchMessages,
  readFiles,
  SearchHit,
  FileChunk,
} from './api'
import { normalizeMessageList } from './messages'
import { ssePost } from './sse'

interface ChatState {
  chats: Chat[]
  loading: boolean
  error?: string
  activeChat?: string
  messages: Record<string, Message[]>
  models: ModelInfo[]
  session: {
    modelId: string
    temperature: number
    topP: number
    maxTokens: number
  }
  streaming?: {
    chatId: string
    text: string
    controller: AbortController
    messageId?: string
    requestId?: string
    mode: 'compose' | 'regen'
  }
  streamingError?: string
  searchQuery: string
  searchResults: SearchHit[]
  searchLoading: boolean
  fileChunks: FileChunk[]
  load: () => Promise<void>
  addChat: (title?: string) => Promise<void>
  setActive: (id: string) => void
  loadMessages: (chatId: string) => Promise<void>
  sendMessage: (chatId: string, content: string, attachments?: Attachment[]) => Promise<void>
  regenMessage: (chatId: string, assistantId: string) => Promise<void>
  loadModels: () => Promise<void>
  updateSession: (patch: Partial<ChatState['session']>) => void
  renameChat: (id: string, title: string) => Promise<void>
  updateSystemPrompt: (id: string, prompt: string | null) => Promise<void>
  stopStreaming: () => void
  runSearch: (q: string) => Promise<void>
  readAttachmentChunks: (chatId: string, fileIds: string[]) => Promise<void>
  clearFileChunks: () => void
}

export const useChatStore = create<ChatState>((set, get) => {
  const runStream = async (
    chatId: string,
    url: string,
    payload: Record<string, unknown>,
    mode: 'compose' | 'regen'
  ) => {
    const controller = new AbortController()
    set({ streaming: { chatId, text: '', controller, mode }, streamingError: undefined })
    await ssePost(
      url,
      payload,
      {
        onStart(data) {
          if (!data?.message_id) return
          set((state) =>
            state.streaming && state.streaming.chatId === chatId
              ? {
                  streaming: {
                    ...state.streaming,
                    messageId: data.message_id,
                    requestId: data.request_id,
                  },
                }
              : state
          )
        },
        onChunk(delta) {
          set((state) =>
            state.streaming && state.streaming.chatId === chatId
              ? { streaming: { ...state.streaming, text: state.streaming.text + delta } }
              : state
          )
        },
        async onDone() {
          await get().loadMessages(chatId)
          set({ streaming: undefined, fileChunks: [] })
        },
        onError(err) {
          const value =
            typeof err === 'string'
              ? err
              : (err as any)?.detail || (err as any)?.note || 'Ошибка'
          set({ streaming: undefined, streamingError: value })
        },
      },
      controller.signal
    )
  }

  return ({
  chats: [],
  loading: false,
  messages: {},
  models: [],
  session: {
    modelId: '',
    temperature: 0.7,
    topP: 0.9,
    maxTokens: 512,
  },
  searchQuery: '',
  searchResults: [],
  searchLoading: false,
  fileChunks: [],
  async load() {
    set({ loading: true, error: undefined })
    try {
      let data = await fetchChats()
      if (data.length === 0) {
        const bootstrap = await createChat('Новый диалог')
        data = [bootstrap]
      }
      const first = data[0]?.id
      set({ chats: data, loading: false, activeChat: first })
      if (first) {
        await get().loadMessages(first)
      }
      get().loadModels()
    } catch (err) {
      set({ error: (err as Error).message, loading: false })
    }
  },
  async addChat(title?: string) {
    const chat = await createChat(title)
    set((state) => ({ chats: [chat, ...state.chats], activeChat: chat.id }))
    await get().loadMessages(chat.id)
  },
  setActive(id: string) {
    set({ activeChat: id })
    get().loadMessages(id)
  },
  async loadMessages(chatId: string) {
    const data = await fetchMessages(chatId)
    const normalized = normalizeMessageList(data, 'chat-store')
    set((state) => ({ messages: { ...state.messages, [chatId]: normalized } }))
  },
  async sendMessage(chatId: string, content: string, attachments?: Attachment[]) {
    const { session } = get()
    const payload = {
      content,
      attachments,
      params: {
        model: session.modelId,
        temperature: session.temperature,
        top_p: session.topP,
        max_tokens: session.maxTokens,
      },
    }
    await runStream(chatId, `${API_BASE}/api/chats/${chatId}/messages`, payload, 'compose')
  },
  async regenMessage(chatId: string, assistantId: string) {
    const { session } = get()
    const payload = {
      params: {
        model: session.modelId,
        temperature: session.temperature,
        top_p: session.topP,
        max_tokens: session.maxTokens,
      },
      use_last_user: true,
    }
    await runStream(
      chatId,
      `${API_BASE}/api/chats/${chatId}/messages/${assistantId}/regen`,
      payload,
      'regen'
    )
  },
  async loadModels() {
    try {
      const data = await fetchModels()
      if (data.length) {
        set((state) => {
          const current = state.session.modelId
          const next = data.find((m) => m.id === current)?.id || data[0].id
          return {
            models: data,
            session: { ...state.session, modelId: next },
          }
        })
      }
    } catch (err) {
      console.warn('models load failed', err)
    }
  },
  updateSession(patch) {
    set((state) => ({ session: { ...state.session, ...patch } }))
  },
  async renameChat(id: string, title: string) {
    const updated = await updateChat(id, { title })
    set((state) => ({ chats: state.chats.map((chat) => (chat.id === id ? updated : chat)) }))
  },
  async updateSystemPrompt(id: string, prompt: string | null) {
    const updated = await updateChat(id, { system_prompt: prompt })
    set((state) => ({ chats: state.chats.map((chat) => (chat.id === id ? updated : chat)) }))
  },
  stopStreaming() {
    const streaming = get().streaming
    if (streaming) {
      streaming.controller.abort()
      if (streaming.messageId) {
        fetch(
          `${API_BASE}/api/chats/${streaming.chatId}/messages/${streaming.messageId}/cancel`,
          { method: 'POST' }
        ).catch(() => undefined)
      }
    }
    set({ streaming: undefined })
  },
  async runSearch(q: string) {
    const { activeChat } = get()
    if (!activeChat) return
    set({ searchQuery: q, searchLoading: true })
    try {
      const hits = await searchMessages(activeChat, q)
      set({ searchResults: hits, searchLoading: false })
    } catch (err) {
      console.error(err)
      set({ searchResults: [], searchLoading: false })
    }
  },
  async readAttachmentChunks(chatId: string, fileIds: string[]) {
    try {
      const chunks = await readFiles(chatId, fileIds)
      set({ fileChunks: chunks })
    } catch (err) {
      console.error(err)
      set({ fileChunks: [] })
    }
  },
  clearFileChunks() {
    set({ fileChunks: [] })
  },
  })
})

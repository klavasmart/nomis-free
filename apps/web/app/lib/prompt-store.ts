'use client'

import { create } from 'zustand'
import { Prompt, fetchPrompts, createPrompt as apiCreatePrompt, updatePrompt as apiUpdatePrompt, deletePrompt as apiDeletePrompt } from './api'

interface PromptState {
  prompts: Prompt[]
  loading: boolean
  loaded: boolean
  error?: string
  load: () => Promise<void>
  create: (payload: { title: string; body: string; tags?: string[]; hotkey?: string }) => Promise<void>
  update: (id: string, payload: { title?: string; body?: string; tags?: string[]; hotkey?: string }) => Promise<void>
  remove: (id: string) => Promise<void>
}

export const usePromptStore = create<PromptState>((set, get) => ({
  prompts: [],
  loading: false,
  loaded: false,
  error: undefined,
  async load() {
    if (get().loading) return
    set({ loading: true, error: undefined })
    try {
      const data = await fetchPrompts()
      set({ prompts: data, loading: false, loaded: true })
    } catch (err) {
      set({ loading: false, error: (err as Error).message })
    }
  },
  async create(payload) {
    const prompt = await apiCreatePrompt(payload)
    set((state) => ({ prompts: [prompt, ...state.prompts], loaded: true }))
  },
  async update(id, payload) {
    const prompt = await apiUpdatePrompt(id, payload)
    set((state) => ({
      prompts: state.prompts.map((item) => (item.id === id ? prompt : item)),
      loaded: true,
    }))
  },
  async remove(id) {
    await apiDeletePrompt(id)
    set((state) => ({ prompts: state.prompts.filter((item) => item.id !== id), loaded: true }))
  },
}))

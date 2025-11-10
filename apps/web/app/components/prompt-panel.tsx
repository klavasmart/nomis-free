'use client'

import { FormEvent, useEffect, useMemo, useState } from 'react'
import { Prompt } from '../lib/api'
import { usePromptStore } from '../lib/prompt-store'
import { useChatStore } from '../lib/store'

export function PromptPanel() {
  const { prompts, load, loaded, loading, create, update, remove } = usePromptStore()
  const { activeChat, chats, updateSystemPrompt } = useChatStore()
  const [search, setSearch] = useState('')
  const [editing, setEditing] = useState<Prompt | null>(null)
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [tags, setTags] = useState('')
  const [hotkey, setHotkey] = useState('')
  const [systemDraft, setSystemDraft] = useState('')

  useEffect(() => {
    if (!loaded && !loading) {
      load().catch(() => undefined)
    }
  }, [loaded, loading, load])

  useEffect(() => {
    if (!activeChat) {
      setSystemDraft('')
      return
    }
    const chat = chats.find((item) => item.id === activeChat)
    setSystemDraft(chat?.system_prompt || '')
  }, [activeChat, chats])

  const filtered = useMemo(() => {
    const query = search.trim().toLowerCase()
    if (!query) return prompts
    return prompts.filter((prompt) =>
      prompt.title.toLowerCase().includes(query) || prompt.body.toLowerCase().includes(query)
    )
  }, [prompts, search])

  const resetForm = () => {
    setEditing(null)
    setTitle('')
    setBody('')
    setTags('')
    setHotkey('')
  }

  const startEdit = (prompt: Prompt) => {
    setEditing(prompt)
    setTitle(prompt.title)
    setBody(prompt.body)
    setTags((prompt.tags || []).join(', '))
    setHotkey(prompt.hotkey || '')
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    const payload = {
      title: title.trim(),
      body: body.trim(),
      tags: tags
        .split(',')
        .map((tag) => tag.trim())
        .filter(Boolean),
      hotkey: hotkey.trim() || undefined,
    }
    if (!payload.title || !payload.body) return
    if (editing) {
      await update(editing.id, payload)
    } else {
      await create(payload)
    }
    resetForm()
    setSearch('')
  }

  const handleInsert = (prompt: Prompt) => {
    window.dispatchEvent(new CustomEvent('nomis-insert-prompt', { detail: prompt.body }))
  }

  const handleSystemPromptSave = async () => {
    if (!activeChat) return
    await updateSystemPrompt(activeChat, systemDraft.trim() || null)
  }

  return (
    <div className="px-4 pb-4 text-xs text-slate-400 space-y-3">
      <div className="flex items-center justify-between">
        <span className="uppercase tracking-wide">Prompts</span>
        <button
          className="text-emerald-300"
          onClick={() => {
            if (editing) {
              resetForm()
            } else {
              setEditing({} as Prompt)
            }
          }}
        >
          {editing ? 'Отмена' : '+ Новый'}
        </button>
      </div>
      <form onSubmit={handleSubmit} className="space-y-2 bg-slate-950/40 border border-slate-800 rounded-xl p-3">
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Название"
          className="w-full rounded bg-slate-950/60 border border-slate-800 px-3 py-1"
        />
        <textarea
          value={body}
          onChange={(e) => setBody(e.target.value)}
          placeholder="Текст"
          className="w-full rounded bg-slate-950/60 border border-slate-800 px-3 py-2 text-xs"
          rows={3}
        />
        <input
          value={tags}
          onChange={(e) => setTags(e.target.value)}
          placeholder="Теги (через запятую)"
          className="w-full rounded bg-slate-950/60 border border-slate-800 px-3 py-1"
        />
        <input
          value={hotkey}
          onChange={(e) => setHotkey(e.target.value)}
          placeholder="Горячая клавиша"
          className="w-full rounded bg-slate-950/60 border border-slate-800 px-3 py-1"
        />
        <button type="submit" className="w-full rounded bg-emerald-500 text-slate-950 py-1 font-semibold">
          {editing ? 'Сохранить' : 'Добавить'}
        </button>
      </form>
      <input
        value={search}
        onChange={(e) => setSearch(e.target.value)}
        placeholder="Поиск по промптам"
        className="w-full rounded bg-slate-950/50 border border-slate-700 px-3 py-1"
      />
      <div className="space-y-2 max-h-48 overflow-y-auto">
        {filtered.map((prompt) => (
          <div key={prompt.id} className="rounded border border-slate-800 bg-slate-950/50 p-2 space-y-2">
            <div className="flex justify-between text-emerald-300">
              <span className="font-semibold text-slate-200">{prompt.title}</span>
              <span>{prompt.hotkey}</span>
            </div>
            {prompt.tags?.length ? (
              <div className="text-[10px] uppercase tracking-wide text-slate-500">{prompt.tags.join(', ')}</div>
            ) : null}
            <p className="text-slate-100 text-xs whitespace-pre-line">{prompt.body}</p>
            <div className="flex gap-2 text-[11px] text-slate-400">
              <button className="text-emerald-300" onClick={() => handleInsert(prompt)}>Вставить</button>
              <button onClick={() => startEdit(prompt)}>Редактировать</button>
              <button className="text-red-400" onClick={() => remove(prompt.id)}>Удалить</button>
            </div>
          </div>
        ))}
        {!filtered.length && !loading ? <div className="text-slate-500">Нет промптов</div> : null}
      </div>
      {activeChat ? (
        <div className="space-y-2 border-t border-slate-800 pt-3">
          <div className="flex justify-between items-center">
            <span className="uppercase tracking-wide text-slate-400">System prompt</span>
            <button className="text-emerald-300" onClick={handleSystemPromptSave}>Сохранить</button>
          </div>
          <textarea
            value={systemDraft}
            onChange={(e) => setSystemDraft(e.target.value)}
            placeholder="Системный промпт для чата"
            className="w-full rounded bg-slate-950/50 border border-slate-700 px-3 py-2 text-xs"
            rows={3}
          />
        </div>
      ) : null}
    </div>
  )
}

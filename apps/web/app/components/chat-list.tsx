'use client'

import { useEffect, useState } from 'react'
import { useChatStore } from '../lib/store'
import { SearchResultsPanel } from './tool-panels'
import { PromptPanel } from './prompt-panel'

export function ChatList() {
  const { chats, load, loading, activeChat, setActive, addChat, renameChat } = useChatStore()
  const [search, setSearch] = useState('')

  useEffect(() => {
    load()
  }, [load])

  const filtered = chats.filter((chat) =>
    chat.title.toLowerCase().includes(search.toLowerCase())
  )

  return (
    <aside className="w-64 bg-slate-900 border-r border-slate-800 flex flex-col">
      <div className="p-4 flex flex-col gap-2">
        <div className="flex justify-between items-center">
          <h2 className="text-sm uppercase tracking-wide text-slate-400">Диалоги</h2>
          <button
            className="rounded bg-emerald-500/20 px-2 py-1 text-xs"
            onClick={() => addChat('Новый диалог')}
          >
            +
          </button>
        </div>
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Поиск"
          className="rounded bg-slate-950/50 border border-slate-700 px-3 py-1 text-xs"
        />
      </div>
      <SearchResultsPanel />
      <PromptPanel />
      <div className="flex-1 overflow-y-auto">
        {loading ? (
          <p className="px-4 text-sm text-slate-500">Загрузка…</p>
        ) : (
          filtered.map((chat) => (
            <button
              key={chat.id}
              className={`w-full text-left px-4 py-3 hover:bg-slate-800 ${activeChat === chat.id ? 'bg-slate-800' : ''}`}
              onClick={() => setActive(chat.id)}
            >
              <div className="text-sm font-semibold text-slate-100">{chat.title}</div>
              <div className="text-xs text-slate-500 flex justify-between items-center">
                <span>{new Date(chat.updated_at).toLocaleString()}</span>
                <span
                  className="text-emerald-300 cursor-pointer"
                  onClick={(e) => {
                    e.stopPropagation()
                    const next = prompt('Новое название', chat.title)
                    if (next && next !== chat.title) renameChat(chat.id, next)
                  }}
                >
                  ✎
                </span>
              </div>
            </button>
          ))
        )}
      </div>
    </aside>
  )
}

"use client";

import { useState } from 'react'
import { ChatList } from './components/chat-list'
import { Composer } from './components/composer'
import { MessageView } from './components/message-view'
import { SessionPanel } from './components/session-panel'
import { ArtifactsPanel, FileChunksPanel } from './components/tool-panels'
import { useTheme } from './lib/theme'

export default function Page() {
  const [panelOpen, setPanelOpen] = useState(false)
  const { theme, toggle } = useTheme()
  return (
    <div className="h-screen flex">
      <ChatList />
      <div className="flex-1 flex">
        <main className="flex-1 flex flex-col">
          <header className="border-b border-slate-800 px-8 py-3 flex items-center justify-between bg-slate-950">
            <div>
              <h1 className="text-lg font-semibold">Nomis · цифровой организм</h1>
              <p className="text-sm text-slate-400">GPTChat‑style интерфейс (MVP каркас)</p>
            </div>
            <div className="flex items-center gap-3 text-xs text-slate-400">
              <button
                type="button"
                onClick={toggle}
                className="px-3 py-1 rounded-full border border-slate-700"
              >
                Тема: {theme === 'dark' ? 'тёмная' : 'светлая'}
              </button>
              <button
                type="button"
                onClick={() => setPanelOpen((v) => !v)}
                className="px-3 py-1 rounded-full border border-emerald-600 text-emerald-200"
              >
                Настройки
              </button>
            </div>
          </header>
          <MessageView />
          <ArtifactsPanel />
          <FileChunksPanel />
          <Composer />
        </main>
        <SessionPanel open={panelOpen} onClose={() => setPanelOpen(false)} />
      </div>
    </div>
  )
}

'use client'

import { useMemo, useState } from 'react'
import { useChatStore } from '../lib/store'
import { normalizeMessageList } from '../lib/messages'
import { API_BASE } from '../lib/api'

export function SearchResultsPanel() {
  const { searchQuery, searchResults, searchLoading, runSearch } = useChatStore()
  const [value, setValue] = useState(searchQuery)

  return (
    <div className="px-4 pb-4 text-xs text-slate-400 space-y-2">
      <input
        value={value}
        onChange={(e) => {
          setValue(e.target.value)
          runSearch(e.target.value)
        }}
        placeholder="Поиск по чату"
        className="w-full rounded bg-slate-950/50 border border-slate-700 px-3 py-1"
      />
      {searchLoading ? (
        <div>Поиск…</div>
      ) : searchResults.length ? (
        <div className="space-y-2 max-h-40 overflow-y-auto">
          {searchResults.map((hit) => (
            <div
              key={hit.message_id}
              className="rounded border border-slate-700 bg-slate-950/40 p-2"
              dangerouslySetInnerHTML={{ __html: hit.highlight }}
            />
          ))}
        </div>
      ) : value ? (
        <div>Ничего не найдено</div>
      ) : null}
    </div>
  )
}

export function FileChunksPanel() {
  const { fileChunks, clearFileChunks } = useChatStore()
  if (!fileChunks.length) return null
  return (
    <div className="px-8 py-4 bg-slate-900/60 border-y border-slate-800 space-y-3">
      <div className="flex justify-between text-xs text-slate-400">
        <span>Фрагменты из вложений</span>
        <button onClick={clearFileChunks} className="text-emerald-300">Скрыть</button>
      </div>
      <div className="grid gap-2">
        {fileChunks.map((chunk, idx) => (
          <div key={`${chunk.file_id}-${idx}`} className="rounded-lg border border-slate-800 bg-slate-950/50 p-3 text-sm text-slate-200">
            <div className="text-xs text-slate-500 mb-1">{chunk.filename} · {chunk.start}-{chunk.end}</div>
            <p className="whitespace-pre-line leading-relaxed">{chunk.text}</p>
          </div>
        ))}
      </div>
    </div>
  )
}

export function ArtifactsPanel() {
  const { activeChat, messages } = useChatStore()
  const citations = useMemo(() => {
    if (!activeChat) return []
    const list = normalizeMessageList(messages?.[activeChat], 'artifacts-panel')
    const lastAssistant = [...list]
      .reverse()
      .find((msg) => msg.role === 'assistant' && msg.metadata?.citations?.length)
    const citationsRaw = lastAssistant?.metadata?.citations
    return Array.isArray(citationsRaw) ? citationsRaw : []
  }, [activeChat, messages])
  if (!citations.length) return null
  return (
    <div className="px-8 py-4 bg-slate-900/60 border-b border-slate-800 space-y-3">
      <div className="text-xs uppercase tracking-wider text-slate-500">Artifacts · citations</div>
      <div className="grid gap-2">
        {citations.map((citation, idx) => (
          <div key={citation.chunk_id || `${citation.file_id}-${idx}`} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-sm text-slate-200">
            <div className="text-xs text-slate-500 mb-1">
              [{idx + 1}] {citation.filename || citation.file_id || 'file'} ·
              {citation.start !== undefined && citation.end !== undefined ? ` ${citation.start}-${citation.end}` : ''}
            </div>
            <div
              className="text-xs text-slate-200 leading-relaxed"
              dangerouslySetInnerHTML={{ __html: citation.highlight || '' }}
            />
            {citation.file_id && (
              <a
                href={`${API_BASE}/api/files/${citation.file_id}`}
                target="_blank"
                rel="noreferrer"
                className="text-emerald-300 underline text-xs mt-2 inline-flex"
              >
                Открыть файл
              </a>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}

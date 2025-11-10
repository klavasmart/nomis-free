'use client'

import { useState, DragEvent, useEffect, useMemo } from 'react'
import { useChatStore } from '../lib/store'
import { uploadFile } from '../lib/api'
import clsx from 'clsx'
import { usePromptStore } from '../lib/prompt-store'

type ComposerAttachment = {
  id: string
  filename: string
  mimetype: string
  url: string
  size?: number
}

export function Composer() {
  const [value, setValue] = useState('')
  const { activeChat, sendMessage, streaming, stopStreaming, streamingError, readAttachmentChunks } = useChatStore()
  const [attachments, setAttachments] = useState<ComposerAttachment[]>([])
  const [dragOver, setDragOver] = useState(false)
  const [uploading, setUploading] = useState(false)
  const { prompts, load, loaded } = usePromptStore()
  const [slashQuery, setSlashQuery] = useState('')
  const [showSuggestions, setShowSuggestions] = useState(false)

  useEffect(() => {
    if (!loaded) {
      load().catch(() => undefined)
    }
  }, [loaded, load])

  useEffect(() => {
    const handler = (event: Event) => {
      const detail = (event as CustomEvent<string>).detail
      setValue((prev) => (prev ? `${prev}\n${detail}` : detail))
      setShowSuggestions(false)
      setSlashQuery('')
    }
    window.addEventListener('nomis-insert-prompt', handler as EventListener)
    return () => window.removeEventListener('nomis-insert-prompt', handler as EventListener)
  }, [])

  const suggestionList = useMemo(() => {
    if (!slashQuery) return []
    const q = slashQuery.toLowerCase()
    return prompts.filter((prompt) =>
      prompt.title.toLowerCase().includes(q) || prompt.body.toLowerCase().includes(q)
    ).slice(0, 5)
  }, [slashQuery, prompts])

  const applySuggestion = (body: string) => {
    setValue(body)
    setSlashQuery('')
    setShowSuggestions(false)
  }

  async function handleFiles(files: FileList | null) {
    if (!files?.length) return
    setUploading(true)
    try {
      const uploaded: ComposerAttachment[] = []
      for (const file of Array.from(files)) {
        const data = await uploadFile(file)
        uploaded.push(data)
      }
      setAttachments((prev) => [...prev, ...uploaded])
    } catch (err) {
      console.error(err)
    } finally {
      setUploading(false)
    }
  }

  return (
    <form
      className={clsx(
        'border-t border-slate-800 bg-slate-900 p-4 flex flex-col gap-3 relative',
        dragOver && 'ring-2 ring-emerald-400/50'
      )}
      onSubmit={async (e) => {
        e.preventDefault()
        if (!activeChat || (!value.trim() && attachments.length === 0)) return
        const text = value
        setValue('')
        const payloadAttachments = attachments.map(({ url, ...rest }) => rest)
        setAttachments([])
        await sendMessage(activeChat, text, payloadAttachments)
      }}
      onDragOver={(e) => {
        e.preventDefault()
        setDragOver(true)
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={(e: DragEvent<HTMLFormElement>) => {
        e.preventDefault()
        setDragOver(false)
        handleFiles(e.dataTransfer.files)
      }}
    >
      {attachments.length > 0 && (
        <div className="flex flex-wrap gap-2 text-xs">
          {attachments.map((file) => (
            <div
              key={file.id}
              className="flex items-center gap-2 rounded-full bg-slate-800/60 px-3 py-1 border border-slate-700"
            >
              <span className="truncate max-w-[160px]">{file.filename}</span>
              <button
                type="button"
                onClick={() => setAttachments((prev) => prev.filter((item) => item.id !== file.id))}
                className="text-slate-400 hover:text-red-400"
              >
                ✕
              </button>
            </div>
          ))}
        </div>
      )}
      <textarea
        value={value}
        onChange={(e) => {
          const next = e.target.value
          setValue(next)
          if (next.startsWith('/')) {
            setSlashQuery(next.slice(1).trim())
            setShowSuggestions(true)
          } else {
            setSlashQuery('')
            setShowSuggestions(false)
          }
        }}
        onKeyDown={(e) => {
          if (showSuggestions && suggestionList.length && e.key === 'Enter') {
            e.preventDefault()
            applySuggestion(suggestionList[0].body)
            return
          }
          if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault()
            if (activeChat && value.trim()) {
              (e.target as HTMLTextAreaElement).form?.requestSubmit()
            }
          }
        }}
        placeholder="Сформулируй запрос…"
        className="w-full rounded-2xl bg-slate-950/70 border border-slate-800 px-4 py-3 text-sm min-h-[96px] focus:outline-none focus:ring-2 focus:ring-emerald-500/40"
      />
      {showSuggestions && suggestionList.length > 0 && (
        <div className="absolute left-4 right-4 -bottom-2 translate-y-full bg-slate-900 border border-slate-800 rounded-xl shadow-xl z-10 text-sm text-slate-100">
          {suggestionList.map((prompt) => (
            <button
              key={prompt.id}
              type="button"
              className="w-full px-4 py-2 text-left hover:bg-slate-800"
              onClick={() => applySuggestion(prompt.body)}
            >
              <div className="font-semibold">{prompt.title}</div>
              <div className="text-xs text-slate-400 truncate">{prompt.body}</div>
            </button>
          ))}
        </div>
      )}
      {streamingError && <div className="text-xs text-red-400">{streamingError}</div>}
      <div className="flex justify-between text-xs text-slate-500">
        <div className="flex items-center gap-3">
          <span>Shift+Enter — новая строка</span>
          <label className="cursor-pointer text-emerald-400">
            <input type="file" multiple className="hidden" onChange={(e) => handleFiles(e.target.files)} />
            Прикрепить файл
          </label>
          {attachments.length > 0 && activeChat && (
            <button
              type="button"
              onClick={() => readAttachmentChunks(activeChat, attachments.map((f) => f.id))}
              className="text-emerald-300 underline"
            >
              Прочитать
            </button>
          )}
          {uploading && <span className="text-amber-300">Загрузка…</span>}
        </div>
        {streaming?.chatId === activeChat ? (
          <button
            type="button"
            onClick={stopStreaming}
            className="rounded-full bg-amber-500 text-slate-950 px-5 py-2 font-semibold"
          >
            Стоп
          </button>
        ) : (
          <button
            type="submit"
            className="rounded-full bg-emerald-500 text-slate-950 px-5 py-2 font-semibold disabled:opacity-40"
            disabled={!activeChat || (!value.trim() && attachments.length === 0)}
          >
            Отправить
          </button>
        )}
      </div>
    </form>
  )
}

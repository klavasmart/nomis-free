'use client'

import { useMemo, useState, useEffect, useRef } from 'react'
import { useChatStore } from '../lib/store'
import { normalizeMessageList } from '../lib/messages'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeHighlight from 'rehype-highlight'
import { API_BASE, Citation } from '../lib/api'
import clsx from 'clsx'

function MarkdownBubble({ content }: { content: string }) {
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      rehypePlugins={[rehypeHighlight]}
      className="prose prose-invert max-w-none prose-pre:bg-slate-900 prose-pre:text-sm"
      components={{
        code(props) {
          const { children, className } = props
          const text = String(children).trim()
          return (
            <div className="relative group">
              <button
                type="button"
                onClick={() => navigator.clipboard.writeText(text)}
                className="absolute top-2 right-2 text-xs bg-slate-800/80 px-2 py-1 rounded opacity-0 group-hover:opacity-100"
              >
                Copy
              </button>
              <pre>
                <code className={className}>{children}</code>
              </pre>
            </div>
          )
        }
      }}
    >
      {content}
    </ReactMarkdown>
  )
}

function AttachmentPreview({ attachment }: { attachment: { id: string; filename: string; mimetype: string } }) {
  const url = `${API_BASE}/api/files/${attachment.id}`
  if (attachment.mimetype.startsWith('image/')) {
    return <img src={url} alt={attachment.filename} className="max-h-48 rounded border border-slate-800" />
  }
  if (attachment.mimetype === 'application/pdf') {
    return (
      <iframe title={attachment.filename} src={url} className="w-full h-64 border border-slate-800 rounded" />
    )
  }
  return (
    <a href={url} target="_blank" rel="noreferrer" className="text-emerald-300 underline text-sm">
      {attachment.filename}
    </a>
  )
}

function CitationBadge({ citation, index }: { citation: Citation; index: number }) {
  const [open, setOpen] = useState(false)
  const fileUrl = citation.file_id ? `${API_BASE}/api/files/${citation.file_id}` : undefined
  return (
    <div className="relative inline-block">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="px-2 py-1 text-xs rounded-full border border-emerald-600 text-emerald-200 hover:bg-emerald-600/10"
      >
        [{index + 1}]
      </button>
      {open && (
        <div className="absolute right-0 mt-2 w-64 rounded-xl border border-slate-700 bg-slate-950 p-3 text-left shadow-xl z-10">
          <div className="text-xs text-slate-400 mb-2">
            <span className="font-semibold">{citation.filename || 'Файл'}</span>
            {citation.start !== undefined && citation.end !== undefined && (
              <span className="ml-1 text-slate-500">
                ({citation.start}–{citation.end})
              </span>
            )}
          </div>
          <div
            className="text-xs text-slate-200 leading-relaxed prose prose-invert prose-sm"
            dangerouslySetInnerHTML={{ __html: citation.highlight || '' }}
          />
          {fileUrl && (
            <a
              href={fileUrl}
              target="_blank"
              rel="noreferrer"
              className="mt-2 inline-flex items-center text-emerald-300 text-xs underline"
            >
              Открыть файл
            </a>
          )}
        </div>
      )}
    </div>
  )
}

function CitationsStrip({ citations }: { citations: Citation[] }) {
  if (!citations.length) return null
  return (
    <div className="flex flex-wrap gap-2 mb-2 text-xs items-center">
      <span className="uppercase tracking-wider text-slate-500">Источники:</span>
      {citations.map((c, idx) => (
        <CitationBadge key={c.chunk_id || `${c.file_id}-${idx}`} citation={c} index={idx} />
      ))}
    </div>
  )
}

const STATUS_STYLES: Record<string, string> = {
  pending: 'text-amber-400',
  superseded: 'text-slate-500',
  cancelled: 'text-amber-500',
  error: 'text-red-400',
  ok: 'text-emerald-400',
}

export function MessageView() {
  const { activeChat, messages, streaming, regenMessage } = useChatStore()
  const current = useMemo(() => {
    if (!activeChat) return []
    return normalizeMessageList(messages[activeChat], 'message-view')
  }, [activeChat, messages])
  const liveText = streaming && streaming.chatId === activeChat ? streaming.text : ''
  const wrapperRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    const node = wrapperRef.current
    if (!node) return
    node.scrollTop = node.scrollHeight
  }, [current])

  if (!activeChat) {
    return (
      <div className="flex-1 flex items-center justify-center text-slate-500">
        Выбери или создай диалог, чтобы начать
      </div>
    )
  }

  return (
    <div className="flex-1 overflow-y-auto px-8 py-6 space-y-4" id="messages" ref={wrapperRef}>
      {current.length === 0 && !liveText ? (
        <div className="text-slate-500 text-sm">История пуста. Напиши первое сообщение.</div>
      ) : (
        current.map((msg) => {
          const statusTone = STATUS_STYLES[msg.status] || 'text-slate-400'
          const isAssistant = msg.role === 'assistant'
          const isSuperseded = msg.status === 'superseded'
          return (
            <div key={msg.id} className="space-y-2">
              <div className="text-xs uppercase tracking-wider text-slate-500">{msg.role}</div>
              <div
                className={clsx(
                  'rounded-2xl p-4 shadow-lg border transition-opacity',
                  msg.role === 'user'
                    ? 'bg-emerald-950/40 border-emerald-800'
                    : 'bg-slate-900/70 border-slate-800',
                  isSuperseded && 'opacity-60'
                )}
              >
                {isAssistant && msg.metadata?.citations?.length ? (
                  <CitationsStrip citations={msg.metadata.citations} />
                ) : null}
                <MarkdownBubble content={msg.content} />
                {msg.attachments?.length ? (
                  <div className="mt-3 space-y-2">
                    {msg.attachments.map((att) => (
                      <AttachmentPreview key={att.id} attachment={att} />
                    ))}
                  </div>
                ) : null}
                {isAssistant && (
                  <div className="flex items-center justify-between mt-3 text-xs text-slate-500">
                    <span className={clsx('uppercase tracking-wider', statusTone)}>{msg.status}</span>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => activeChat && regenMessage(activeChat, msg.id)}
                        className="px-3 py-1 rounded-full border border-emerald-700 text-emerald-300 hover:bg-emerald-700/10 disabled:opacity-40"
                        disabled={!activeChat}
                      >
                        Regen
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </div>
          )
        })
      )}
      {liveText && (
        <div className="space-y-2">
          <div className="text-xs uppercase tracking-wider text-emerald-400">assistant · stream</div>
          <div className="rounded-2xl p-4 shadow-lg border bg-slate-900/70 border-slate-800">
            <MarkdownBubble content={`${liveText}▌`} />
          </div>
        </div>
      )}
    </div>
  )
}

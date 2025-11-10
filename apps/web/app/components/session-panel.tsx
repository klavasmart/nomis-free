'use client'

import { useChatStore } from '../lib/store'
import { useEffect } from 'react'

export function SessionPanel({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { session, updateSession, models, loadModels } = useChatStore()

  useEffect(() => {
    if (open && models.length === 0) loadModels()
  }, [open, models.length, loadModels])

  if (!open) return null

  return (
    <div className="w-72 border-l border-slate-800 bg-slate-950 p-5 flex flex-col gap-4">
      <div className="flex justify-between items-center">
        <h2 className="text-sm uppercase tracking-wide text-slate-400">Настройки</h2>
        <button onClick={onClose} className="text-slate-500">✕</button>
      </div>

      <label className="text-xs text-slate-400 space-y-1">
        <span>Модель</span>
        <select
          value={session.modelId}
          onChange={(e) => updateSession({ modelId: e.target.value })}
          className="w-full rounded border border-slate-700 bg-slate-900 px-3 py-2"
        >
          {models.map((m) => (
            <option key={m.id} value={m.id}>
              {m.name}
            </option>
          ))}
        </select>
      </label>

      <label className="text-xs text-slate-400 space-y-1">
        <span>Temperature ({session.temperature.toFixed(2)})</span>
        <input
          type="range"
          min={0}
          max={1}
          step={0.05}
          value={session.temperature}
          onChange={(e) => updateSession({ temperature: Number(e.target.value) })}
        />
      </label>

      <label className="text-xs text-slate-400 space-y-1">
        <span>Top P ({session.topP.toFixed(2)})</span>
        <input
          type="range"
          min={0}
          max={1}
          step={0.05}
          value={session.topP}
          onChange={(e) => updateSession({ topP: Number(e.target.value) })}
        />
      </label>

      <label className="text-xs text-slate-400 space-y-1">
        <span>Max tokens ({session.maxTokens})</span>
        <input
          type="number"
          min={64}
          max={4096}
          value={session.maxTokens}
          onChange={(e) => updateSession({ maxTokens: Number(e.target.value) })}
          className="w-full rounded border border-slate-700 bg-slate-900 px-3 py-2"
        />
      </label>
    </div>
  )
}

"use client";

import { useEffect, useMemo, useState } from "react";

interface Climate {
  status: string;
  tone: string;
  comment: string;
  last_update: string | null;
}

interface FocusInfo {
  actor: string;
  text: string;
  tags: string[];
  source: string;
}

interface SelfAudit {
  status: string;
  last_run_at: string | null;
  summary: string;
  flags: string[];
}

interface ContinuumEvent {
  id?: string;
  at?: string;
  intent?: string;
  source?: string;
  summary?: string;
}

interface TimelinePoint {
  at?: string;
  intent?: string;
  confidence?: number | null;
  prediction_error?: number | null;
}

interface Metrics {
  last_request_id?: string;
  model?: string;
  model_id?: string;
  model_label?: string;
  backend?: string;
  backend_profile?: string;
  ms_ttfb?: number;
  ms_total?: number;
  chunks?: number;
  chars?: number;
}

interface NomisHouseState {
  climate: Climate;
  focus: FocusInfo;
  self_audit: SelfAudit;
  continuum: { recent_events: ContinuumEvent[] };
  metrics: Metrics | null;
  confidence_avg?: number | null;
  confidence_last?: number | null;
  prediction_error_avg?: number | null;
  metacognition_state?: string | null;
  metacognition_timeline?: TimelinePoint[];
  workspace_events?: { highlights: ContinuumEvent[] };
}

const statusLabels: Record<string, { label: string; className: string }> = {
  stable: { label: "Стабильно", className: "bg-emerald-500/20 text-emerald-200" },
  strained: { label: "Напряжённо", className: "bg-amber-500/20 text-amber-200" },
  overheated: { label: "Перегрев", className: "bg-red-500/20 text-red-200" },
  unknown: { label: "Неизвестно", className: "bg-slate-600/30 text-slate-200" },
};

const metacognitionLabels: Record<string, { label: string; className: string; note: string }> = {
  stable: {
    label: "Стабильно",
    className: "text-emerald-300",
    note: "ритм уверен",
  },
  drift: {
    label: "Дрейф",
    className: "text-amber-300",
    note: "рассинхрон уверенности",
  },
  overconfident: {
    label: "Избыточная уверенность",
    className: "text-red-300",
    note: "нужно сверить факты",
  },
  uncertain: {
    label: "Неуверенность",
    className: "text-red-300",
    note: "нужен внешний артефакт",
  },
  unknown: {
    label: "Нет данных",
    className: "text-slate-400",
    note: "ожидание активности",
  },
};

function StatusPill({ status }: { status: string }) {
  const entry = statusLabels[status] ?? statusLabels.unknown;
  return (
    <span className={`rounded-full px-3 py-0.5 text-[10px] font-semibold ${entry.className}`}>
      {entry.label}
    </span>
  );
}

export function NomisHousePanel({ refreshKey }: { refreshKey: number }) {
  const [data, setData] = useState<NomisHouseState | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        setLoading(true);
        const resp = await fetch("/api/nomis/house", { cache: "no-store" });
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const json = (await resp.json()) as NomisHouseState;
        if (!cancelled) {
          setData(json);
          setError(null);
        }
      } catch (err: any) {
        if (!cancelled) {
          setError(err?.message ?? "failed to load house state");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [refreshKey]);

  const continuum = useMemo(() => data?.continuum?.recent_events ?? [], [data]);

  if (loading && !data) {
    return <div className="text-xs text-slate-400">Загрузка Дома Номиса…</div>;
  }

  if (error) {
    return <div className="text-xs text-red-400">Не удалось загрузить Дом Номиса: {error}</div>;
  }

  if (!data) return null;

  const { climate, focus, self_audit, metrics, confidence_avg, confidence_last, prediction_error_avg, metacognition_state, metacognition_timeline, workspace_events } = data;
  const modelIdDisplay = metrics?.model_id ?? metrics?.model ?? "—";
  const modelLabelDisplay =
    metrics?.model_label ?? metrics?.backend_profile ?? metrics?.backend ?? "—";
  const lastUpdate = climate?.last_update
    ? new Date(climate.last_update).toLocaleTimeString()
    : "не известно";

  const confidenceValue = confidence_last ?? confidence_avg ?? null;
  const confidenceLabel = confidenceValue === null
    ? "нет данных"
    : confidenceValue >= 0.8
    ? "высокая"
    : confidenceValue >= 0.5
    ? "средняя"
    : "низкая";
  const confidencePalette = confidenceValue === null
    ? {
        pill: "bg-slate-800/80 text-slate-300",
        text: "text-slate-400",
        bar: "bg-slate-700",
      }
    : confidenceValue >= 0.8
    ? {
        pill: "bg-emerald-500/20 text-emerald-200",
        text: "text-emerald-300",
        bar: "bg-emerald-500",
      }
    : confidenceValue >= 0.5
    ? {
        pill: "bg-amber-500/20 text-amber-200",
        text: "text-amber-300",
        bar: "bg-amber-400",
      }
    : {
        pill: "bg-red-500/20 text-red-200",
        text: "text-red-300",
        bar: "bg-red-500",
      };
  const confidencePercent = confidenceValue === null ? 0 : Math.round(confidenceValue * 100);
  const predictionError = prediction_error_avg ?? null;
  const predictionPercent = predictionError === null ? null : Math.round(predictionError * 100);
  const predictionPalette = predictionPercent === null
    ? { text: "text-slate-400", dot: "bg-slate-600" }
    : predictionPercent <= 20
    ? { text: "text-emerald-300", dot: "bg-emerald-500" }
    : predictionPercent <= 60
    ? { text: "text-amber-300", dot: "bg-amber-400" }
    : { text: "text-red-300", dot: "bg-red-500" };
  const workspaceHighlights = workspace_events?.highlights ?? [];
  const metacognitionStateKey = metacognition_state ?? "stable";
  const metacogMeta = metacognitionLabels[metacognitionStateKey] ?? metacognitionLabels.unknown;
  const timelinePoints = metacognition_timeline ?? [];
  const timelineBars = timelinePoints.map((point, idx) => {
    const conf = typeof point.confidence === "number" ? point.confidence : null;
    const err = typeof point.prediction_error === "number" ? point.prediction_error : null;
    const height = conf === null ? 6 : Math.max(6, Math.round(conf * 60));
    const color = err === null
      ? "bg-slate-700"
      : err >= 0.6
      ? "bg-red-500"
      : err >= 0.3
      ? "bg-amber-400"
      : "bg-emerald-500";
    return {
      key: `${point.at || idx}-${point.intent || 'dialogue'}`,
      height,
      color,
      title: `${point.at || '—'} | conf=${conf ?? '—'} err=${err ?? '—'}`,
    };
  });
  return (
    <div className="flex flex-col gap-4 text-xs text-slate-300">
      <header className="flex items-center justify-between">
        <div>
          <div className="text-sm font-semibold text-slate-50">Дом Номиса</div>
          <div className="text-[11px] text-slate-500">Обновлено {lastUpdate}</div>
        </div>
        <StatusPill status={climate?.status ?? "unknown"} />
      </header>

      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-3 space-y-2">
        <div className="flex items-center justify-between text-[11px] uppercase tracking-wide text-slate-500">
          <span>Уверенность</span>
          <span className={`rounded-full px-3 py-0.5 text-[10px] font-semibold ${confidencePalette.pill}`}>
            {confidenceLabel}
          </span>
        </div>
        <div className="flex items-center justify-between text-xs">
          <span className="text-slate-400">Состояние</span>
          <span className={metacogMeta.className}>{metacogMeta.label}</span>
        </div>
        <div className="text-[11px] text-slate-500">{metacogMeta.note}</div>
        <div className="flex items-center justify-between text-xs">
          <span className="text-slate-400">Последний ответ</span>
          <span className={confidencePalette.text}>
            {confidenceValue !== null ? `${confidencePercent}%` : "нет данных"}
          </span>
        </div>
        <div className="h-2 w-full rounded-full bg-slate-800">
          <div
            className={`h-full rounded-full transition-all duration-500 ${confidencePalette.bar}`}
            style={{ width: `${confidenceValue === null ? 0 : Math.min(100, Math.max(5, confidencePercent))}%` }}
          />
        </div>
        <div className="flex items-center justify-between text-xs">
          <span className="text-slate-400">Ошибка предсказания</span>
          <span className={`flex items-center gap-1 ${predictionPalette.text}`}>
            <span className={`h-2 w-2 rounded-full ${predictionPalette.dot}`} />
            {predictionPercent !== null ? `${predictionPercent}%` : "нет данных"}
          </span>
        </div>
      </div>

      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-3 space-y-2">
        <div className="flex items-center justify-between text-[11px] uppercase tracking-wide text-slate-500">
          <span>Линия уверенности</span>
          <span className="text-slate-400">последние {timelineBars.length || 0}</span>
        </div>
        {timelineBars.length ? (
          <div className="flex items-end gap-1 h-16">
            {timelineBars.map((bar) => (
              <div
                key={bar.key}
                className={`w-2 rounded-full ${bar.color}`}
                style={{ height: `${bar.height}px` }}
                title={bar.title}
              />
            ))}
          </div>
        ) : (
          <div className="text-[12px] text-slate-500">Недостаточно данных для построения ритма.</div>
        )}
      </section>

      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-3 space-y-1">
        <div className="flex items-center justify-between text-[11px] uppercase tracking-wide text-slate-500">
          <span>Климат</span>
          <span>Тон: {climate?.tone ?? "—"}</span>
        </div>
        <p className="leading-relaxed text-slate-200 text-sm">{climate?.comment || "Климат не указан."}</p>
      </section>

      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-3 space-y-2">
        <div className="flex items-center justify-between text-[11px] uppercase tracking-wide text-slate-500">
          <span>Workspace события</span>
          <span className="text-slate-400">{workspaceHighlights.length || "0"}</span>
        </div>
        <div className="space-y-2">
          {workspaceHighlights.map((evt, idx) => (
            <div key={(evt.id || idx) + String(evt.at)} className="rounded-xl border border-emerald-900/60 bg-emerald-950/30 p-2">
              <div className="flex items-center justify-between text-[10px] text-emerald-300">
                <span>{evt.at ? new Date(evt.at).toLocaleString() : "—"}</span>
                <span>{evt.intent}</span>
              </div>
              <p className="text-[12px] text-emerald-50 leading-snug mt-1">{evt.summary}</p>
            </div>
          ))}
          {!workspaceHighlights.length && (
            <div className="text-[12px] text-slate-500">Пока нет ключевых событий.</div>
          )}
        </div>
      </section>

      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-3 space-y-2">
        <div className="flex items-center justify-between text-[11px] uppercase tracking-wide text-slate-500">
          <span>Фокус</span>
          <span>Актор: {focus?.actor || "Nomis"}</span>
        </div>
        <p className="text-sm text-slate-200 leading-relaxed">{focus?.text || "Фокус не задан."}</p>
        <div className="flex flex-wrap gap-2">
          {(focus?.tags ?? []).map((tag) => (
            <span key={tag} className="rounded-full bg-slate-800 px-2 py-0.5 text-[10px]">#{tag}</span>
          ))}
        </div>
      </section>

      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-3 space-y-2">
        <div className="flex items-center justify-between text-[11px] uppercase tracking-wide text-slate-500">
          <span>Self-audit</span>
          <span>{self_audit?.last_run_at ? new Date(self_audit.last_run_at).toLocaleTimeString() : "—"}</span>
        </div>
        <p className="text-sm text-slate-200 leading-relaxed">
          {self_audit?.summary || "Отчёт не найден."}
        </p>
      </section>

      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-3 space-y-2 flex-1 flex flex-col min-h-[160px]">
        <div className="flex items-center justify-between text-[11px] uppercase tracking-wide text-slate-500">
          <span>Континуум</span>
          <span className="text-slate-400">последние {continuum.length}</span>
        </div>
        <div className="space-y-2 overflow-y-auto pr-1">
          {continuum.map((evt, idx) => (
            <div key={(evt.id || idx) + String(evt.at)} className="rounded-xl border border-slate-800 bg-slate-950/60 p-2">
              <div className="flex items-center justify-between text-[10px] text-slate-500">
                <span>{evt.at ? new Date(evt.at).toLocaleTimeString() : "—"}</span>
                <span>{evt.intent} · {evt.source}</span>
              </div>
              <p className="text-[12px] text-slate-200 leading-snug mt-1">{evt.summary}</p>
            </div>
          ))}
          {!continuum.length && <div className="text-slate-500">Нет событий.</div>}
        </div>
      </section>

      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-3 space-y-1">
        <div className="text-[11px] uppercase tracking-wide text-slate-500">Метрики</div>
        <div className="grid grid-cols-2 gap-2 text-[11px] text-slate-400">
          <span>Модель: {modelIdDisplay}</span>
          <span>Профиль: {modelLabelDisplay}</span>
          <span>Запрос: {metrics?.ms_total ?? "?"} ms</span>
          <span>TTFB: {metrics?.ms_ttfb ?? "?"} ms</span>
        </div>
      </section>
    </div>
  );
}

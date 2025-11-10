from __future__ import annotations

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

REQUEST_COUNTER = Counter(
    "nomis_requests_total",
    "Total requests handled by Nomis",
    labelnames=("route", "mode", "idempotent"),
)

REQUEST_LATENCY = Histogram(
    "nomis_request_duration_seconds",
    "Latency of Nomis requests",
    labelnames=("route", "mode", "idempotent", "status"),
    buckets=(0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10),
)

REQUEST_ERRORS = Counter(
    "nomis_requests_errors_total",
    "Total request errors by route and HTTP status code",
    labelnames=("route", "code"),
)

AGENT_STEPS = Counter(
    "nomis_agent_steps_total",
    "Steps executed by Ark agent",
    labelnames=("tool", "status"),
)

AGENT_STEP_LATENCY = Histogram(
    "nomis_agent_step_seconds",
    "Agent step duration",
    labelnames=("tool",),
    buckets=(0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5),
)

AGENT_ERRORS = Counter(
    "nomis_agent_errors_total",
    "Agent tool errors",
    labelnames=("tool",),
)

AGENT_TASK_LATENCY = Histogram(
    "nomis_agent_task_seconds",
    "Ark task duration",
    labelnames=("status",),
    buckets=(0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60, 120, 300),
)

IDEMPOTENT_COUNTER = Counter(
    "nomis_idempotent_total",
    "Idempotent request hits",
    labelnames=("route",),
)

READY_DEGRADED_GAUGE = Gauge(
    "nomis_ready_degraded",
    "Readiness degraded flag (1=degraded,0=healthy)",
)

FAISS_LAG_GAUGE = Gauge(
    "nomis_faiss_lag_entries",
    "Number of entries pending FAISS vector indexing",
)

OUTLINE_FALLBACKS = Counter(
    "nomis_outline_fallbacks_total",
    "Outline fallbacks triggered for heavy path",
    labelnames=("reason",),
)

MEMORY_JSONL_SIZE_GAUGE = Gauge(
    "nomis_memory_jsonl_size_bytes",
    "Size of JSONL memory logs in bytes",
    labelnames=("store",),
)

MEMORY_SQLITE_ROWS_GAUGE = Gauge(
    "nomis_memory_sqlite_rows_total",
    "Total rows tracked per SQLite memory store",
    labelnames=("store",),
)

FAISS_REBUILD_SECONDS = Histogram(
    "nomis_faiss_rebuild_seconds",
    "Duration of FAISS index rebuild operations",
    buckets=(0.1, 0.5, 1, 2, 5, 10, 30, 60, 120),
)

PERSONA_VERSION_INFO = Gauge(
    "nomis_persona_version_info",
    "Nomis persona version metadata",
    labelnames=("version",),
)

METRICS_CONTENT_TYPE = CONTENT_TYPE_LATEST


def generate_metrics() -> bytes:
    return generate_latest()

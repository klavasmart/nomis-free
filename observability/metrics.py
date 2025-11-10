from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

REQUESTS = Counter("nomis_requests_total", "Total requests",
                   ["route", "ok", "idempotent"])
LATENCY = Histogram("nomis_latency_seconds",
                    "Request latency seconds", ["route"])
TOKENS = Counter("nomis_tokens_total", "Approx token usage", ["type", "route"])
FALLBACKS = Counter("nomis_fallback_total",
                    "Outline fallback counter", ["reason"])
MEMORY_HITS = Counter("nomis_memory_hits_total",
                      "Memory hits counter", ["engine"])
QUEUE_DEPTH = Gauge("nomis_queue_depth", "Heavy-path queue depth", ["route"])


def prom_response():
    return CONTENT_TYPE_LATEST, generate_latest()


def approx_tokens(s: str) -> int:
    return max(1, len(s) // 4)

import os

for key in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "all_proxy"):
    os.environ.pop(key, None)

os.environ.setdefault("NO_PROXY", "127.0.0.1,localhost,::1")
os.environ.setdefault("READINESS_MODE", "light")
os.environ.setdefault("READINESS_DB_TIMEOUT_MS", "100")
os.environ.setdefault("APP_ENABLE_OBS_MW", "0")
os.environ.setdefault("STORAGE_DIR", "storage")
os.environ.setdefault("FILES_DIR", "storage/files")
os.environ.setdefault("LOGS_DIR", "logs")
os.environ.setdefault("MODE", "embedded")
os.environ.setdefault("NOMIS_BACKEND_MODE", "embedded")

try:
    import signal
except ImportError:  # pragma: no cover - non-Unix platforms
    signal = None


def pytest_addoption(parser):
    parser.addoption(
        "--health-timeout",
        action="store",
        type=float,
        default=float(os.getenv("PYTEST_HEALTH_TIMEOUT", "2")),
        help="Per-test timeout in seconds (default 2).",
    )


def pytest_runtest_setup(item):
    timeout = item.config.getoption("--health-timeout")
    if not timeout or signal is None:
        return

    def _handle_timeout(signum, frame):  # pragma: no cover - signal path
        raise TimeoutError(f"Test exceeded {timeout}s timeout")

    signal.signal(signal.SIGALRM, _handle_timeout)
    signal.setitimer(signal.ITIMER_REAL, timeout)


def pytest_runtest_teardown(item, nextitem):
    if signal is None:
        return
    signal.setitimer(signal.ITIMER_REAL, 0)

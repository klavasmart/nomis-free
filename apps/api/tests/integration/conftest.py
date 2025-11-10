"""Live uvicorn fixture for integration tests."""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Iterator

import pytest
import requests

PROXY_KEYS = (
    'http_proxy',
    'https_proxy',
    'HTTP_PROXY',
    'HTTPS_PROXY',
    'ALL_PROXY',
    'all_proxy',
)

for key in PROXY_KEYS:
    os.environ.pop(key, None)
os.environ.setdefault('NO_PROXY', '127.0.0.1,localhost')

PYTHON = sys.executable


def _pick_free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


@pytest.fixture(scope="session")
def live_api() -> Iterator[dict[str, str]]:
    env = os.environ.copy()
    env.setdefault('PYTEST_DISABLE_PLUGIN_AUTOLOAD', '1')
    env.setdefault('MODE', 'embedded')
    env.setdefault('NOMIS_BACKEND_MODE', 'embedded')
    env.setdefault('APP_ENABLE_OBS_MW', '0')
    env.setdefault('READINESS_MODE', 'light')
    env.setdefault('READINESS_DB_TIMEOUT_MS', '100')
    for key in PROXY_KEYS:
        env.pop(key, None)
    env.setdefault('NO_PROXY', '127.0.0.1,localhost')

    port = _pick_free_port()
    base = f"http://127.0.0.1:{port}"

    proc = subprocess.Popen(
        [
            PYTHON,
            '-m',
            'uvicorn',
            'apps.api.app.main:app',
            '--host',
            '127.0.0.1',
            '--port',
            str(port),
        ],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    deadline = time.time() + 15
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            resp = requests.get(base + '/api/health/ready', timeout=1.0)
            if resp.ok:
                break
        except Exception as exc:  # pragma: no cover - network setup
            last_error = exc
        time.sleep(0.2)
    else:  # pragma: no cover - setup failure path
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
        output = ''
        if proc.stdout:
            try:
                output = proc.stdout.read()
            except Exception:
                output = ''
        raise RuntimeError(f'API not ready: {last_error}\n{output}')

    try:
        yield {'base': base}
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:  # pragma: no cover - hard kill
                proc.kill()

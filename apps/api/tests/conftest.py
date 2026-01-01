import os
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:  # pragma: no cover
    sys.path.insert(0, str(ROOT))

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


@pytest.fixture(scope="session", autouse=True)
def _ensure_memory_dir(tmp_path_factory):
    base_env = os.getenv("NOMIC_MEMORY_DIR")
    if base_env:
        Path(base_env).expanduser().mkdir(parents=True, exist_ok=True)
        return
    tmp_dir = tmp_path_factory.mktemp("nomis_memory")
    os.environ["NOMIC_MEMORY_DIR"] = str(tmp_dir)


@pytest.fixture
def rag_test_db():
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE files (
            id TEXT PRIMARY KEY,
            filename TEXT NOT NULL
        );
        CREATE TABLE file_chunks (
            id TEXT PRIMARY KEY,
            file_id TEXT NOT NULL,
            chat_id TEXT,
            start INTEGER NOT NULL,
            end INTEGER NOT NULL,
            text TEXT NOT NULL,
            created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
        );
        CREATE VIRTUAL TABLE file_chunks_fts USING fts5(
            file_id UNINDEXED,
            chat_id UNINDEXED,
            chunk_id UNINDEXED,
            text,
            tokenize = 'unicode61 remove_diacritics 2'
        );
        CREATE TRIGGER trg_chunks_ai_fts AFTER INSERT ON file_chunks BEGIN
          INSERT INTO file_chunks_fts (file_id, chat_id, chunk_id, text)
          VALUES (NEW.file_id, NEW.chat_id, NEW.id, NEW.text);
        END;
        CREATE TABLE chats (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            archived INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE messages (
            id TEXT PRIMARY KEY,
            chat_id TEXT NOT NULL,
            parent_id TEXT,
            role TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'ok',
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            attachments TEXT,
            tool_calls TEXT,
            token_usage TEXT,
            metadata TEXT,
            supersedes_id TEXT,
            superseded_by_id TEXT,
            request_id TEXT,
            params TEXT
        );
        """
    )
    conn.execute(
        "INSERT INTO files (id, filename) VALUES (?, ?)",
        ("file-rag", "guide.txt"),
    )
    conn.execute(
        """
        INSERT INTO file_chunks (id, file_id, chat_id, start, end, text)
        VALUES ('chunk-1', 'file-rag', 'chat-rag', 0, 16, 'hello Nomis RAG')
        """
    )
    conn.commit()

    def _override_db():
        yield conn

    @contextmanager
    def _conn_ctx():
        yield conn

    try:
        yield {
            "connection": conn,
            "context_manager": _conn_ctx,
            "dependency": _override_db,
        }
    finally:
        conn.close()


@pytest.fixture
def rag_retrieve_client(rag_test_db):
    from apps.api.app.core.db import get_db
    from apps.api.app.routers import retrieve as retrieve_router

    app = FastAPI(lifespan=None)
    app.include_router(retrieve_router.router)
    app.dependency_overrides[get_db] = rag_test_db["dependency"]

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.pop(get_db, None)

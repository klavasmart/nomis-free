import os
import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # pragma: no cover
    sys.path.insert(0, str(ROOT))


def pytest_addoption(parser):  # pragma: no cover - CLI shim
    parser.addoption(
        "--nomis-timeout",
        action="store",
        default=None,
        help="Compatibility shim when pytest-timeout is unavailable",
    )


ConversationEngine = None
ConversationHandle = None
_conversation_engine_import_error = None

try:  # pragma: no cover - optional dependency
    from service import conversation_engine as _conversation_engine_module
except Exception as exc:  # noqa: BLE001
    _conversation_engine_module = None
    _conversation_engine_import_error = exc
else:  # pragma: no cover
    ConversationEngine = _conversation_engine_module.ConversationEngine
    ConversationHandle = _conversation_engine_module.ConversationHandle

_fastapi_app_import_error = None
try:  # pragma: no cover - optional dependency
    from apps.api.app import main as _apps_api_main
except Exception as exc:  # noqa: BLE001
    app = None
    _fastapi_app_import_error = exc
else:  # pragma: no cover
    app = getattr(_apps_api_main, "app", None)


@pytest.fixture()
def tmp_base(tmp_path: Path) -> Path:
    os.chdir(tmp_path)
    for folder in ("memory", "continuum", "storage"):
        (tmp_path / folder).mkdir(exist_ok=True)
    return tmp_path


@pytest.fixture()
def engine(tmp_base: Path):
    if ConversationEngine is None:
        pytest.skip(
            "service.conversation_engine unavailable:"
            f" {_conversation_engine_import_error}"
        )
    return ConversationEngine(base_dir=tmp_base)


@pytest.fixture()
def handle():
    if ConversationHandle is None:
        pytest.skip(
            "service.conversation_engine unavailable:"
            f" {_conversation_engine_import_error}"
        )
    return ConversationHandle(chat_id=str(uuid.uuid4()), corr=str(uuid.uuid4()))


@pytest.fixture()
def fastapi_app(tmp_base: Path):
    if app is None:
        pytest.skip(
            "FastAPI app unavailable:"
            f" {_fastapi_app_import_error}"
        )
    return app

import os

import pytest

os.environ.setdefault("MODE", "embedded")
os.environ.setdefault("NOMIS_BACKEND_MODE", "embedded")


@pytest.fixture()
def web() -> str:
    return "http://127.0.0.1:8090"

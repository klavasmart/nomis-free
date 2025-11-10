from __future__ import annotations

import os

import pytest

os.environ.setdefault('MODE', 'embedded')
os.environ.setdefault('APP_ENABLE_OBS_MW', '0')

from apps.api.app.services.files import (  # noqa: E402
    EmptyUploadError,
    FileTooLargeError,
    UnsupportedMimeError,
    ingest_bytes,
)


@pytest.mark.timeout(2)
def test_ingest_bytes_plaintext(tmp_path):
    payload = b'alpha beta gamma ' * 10
    result = ingest_bytes(payload, filename='note.txt', mime='text/plain', chat_id=None, chunk=128, overlap=16)
    assert result.file_id
    assert result.chunks >= 1
    assert result.bytes == len(payload)
    assert result.meta['mime'].startswith('text')


def test_ingest_bytes_empty_raises():
    with pytest.raises(EmptyUploadError):
        ingest_bytes(b'', filename='x.txt', mime='text/plain', chat_id=None)


def test_ingest_bytes_large_rejected():
    from apps.api.app.services import files as filesvc

    payload = b'0' * (filesvc.settings.max_upload_bytes + 1)
    with pytest.raises(FileTooLargeError):
        filesvc.ingest_bytes(payload, filename='big.bin', mime='application/octet-stream', chat_id=None)


def test_ingest_bytes_mime_guard():
    from apps.api.app.services import files as filesvc

    original = list(filesvc.settings.upload_allowlist)
    filesvc.settings.upload_allowlist = ['text/']
    try:
        with pytest.raises(UnsupportedMimeError):
            filesvc.ingest_bytes(b'{}', filename='doc.bin', mime='application/json', chat_id=None)
    finally:
        filesvc.settings.upload_allowlist = original

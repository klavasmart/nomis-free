# LEGACY TEST
# Эти проверки относятся к старому сервису interfaces.nomis_service или прежним модулям.
# Актуальная архитектура использует service/chat_api.py и chat_console.
# Эти тесты не входят в основной pytest-поток.

import os

import pytest

from core.memory_proxy import MACRO_FILE, SHORT_TERM_FILE, MemoryProxy, add_svitok


@pytest.fixture(scope="module")
def setup_memory():
    # Очистим короткую память и макро-файлы перед тестом
    if SHORT_TERM_FILE.exists():
        SHORT_TERM_FILE.write_text("[]", encoding="utf-8")
    if MACRO_FILE.exists():
        MACRO_FILE.write_text("[]", encoding="utf-8")
    yield
    # Очистка после теста
    if SHORT_TERM_FILE.exists():
        SHORT_TERM_FILE.write_text("[]", encoding="utf-8")
    if MACRO_FILE.exists():
        MACRO_FILE.write_text("[]", encoding="utf-8")


def test_add_svitok():
    path = add_svitok("Test Svitok", "Body of test svitok")
    assert os.path.exists(path)
    with open(path, encoding="utf-8") as f:
        content = f.read()
    assert "Test Svitok" in content
    assert "Body of test svitok" in content


def test_short_term_append_and_compress(setup_memory):
    MemoryProxy.add_entry_short_term("Hello", "World")
    buf = MemoryProxy.list_recent_svitki(limit=10)
    assert isinstance(buf, list)
    MemoryProxy.add_entry_short_term("Another", "Entry")
    # Проверяем, что короткая память не пустая
    with open(SHORT_TERM_FILE, encoding="utf-8") as f:
        data = f.read()
    assert "Hello" in data
    assert "Another" in data


def test_macro_summary_creation(setup_memory):
    # Добавляем несколько записей для генерации макро-сводки
    for i in range(6):
        MemoryProxy.add_entry_short_term(f"User {i}", f"Reply {i}")
    # Сжимаем явно
    from core.memory_proxy import compress_short_term

    summary = compress_short_term()
    assert summary is not None
    with open(MACRO_FILE, encoding="utf-8") as f:
        macros = f.read()
    assert "||" in macros or "User" in macros


@pytest.mark.skipif(not MemoryProxy.has_embeddings(), reason="Embeddings not available")
def test_faiss_index_build_and_search():
    # Добавляем тестовый свиток
    add_svitok("FAISS Test", "This is a test for FAISS indexing")
    build_res = MemoryProxy.build_index()
    assert build_res.get("status") == "ok"
    search_res = MemoryProxy.search_index("FAISS Test", topk=1)
    assert search_res.get("status") == "ok"
    results = search_res.get("results")
    assert isinstance(results, list)
    assert any("FAISS Test" in r.get("snippet", "") for r in results)

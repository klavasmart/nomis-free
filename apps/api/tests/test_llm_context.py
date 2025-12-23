from apps.api.app.services import llm


def test_should_inject_context_skips_short_inputs():
    assert llm._should_inject_context("") is False
    assert llm._should_inject_context("status?") is False
    assert llm._should_inject_context("hello") is False


def test_should_inject_context_skips_single_word_even_if_longer():
    assert llm._should_inject_context("contextualization") is False


def test_should_inject_context_allows_rich_requests():
    assert llm._should_inject_context("Расскажи про текущий статус Nomis Web") is True

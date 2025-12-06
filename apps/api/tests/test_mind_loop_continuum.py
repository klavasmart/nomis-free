"""Tests for mind-loop continuum logging helpers."""

from __future__ import annotations

import asyncio

import pytest

from apps.api.app.services import llm


def _sample_metadata(*, include_patch: bool = True) -> dict:
    patch = None
    if include_patch:
        patch = {
            'pattern_name': 'overdense_meta',
            'micro_action': 'добавить шаг-практику',
        }
    mind_loop = {
        'observation': {
            'tone': 'calm',
            'density': 'normal',
            'meta_level': True,
        },
        'interpretation': {
            'frame_name': 'supportive_clarity',
        },
        'scroll': 'мини-свиток участия mind-loop',
    }
    if patch:
        mind_loop['patch'] = patch
    return {
        'nomis_extras': {
            'mind_loop': mind_loop,
        }
    }


def test_build_payload_full_structure() -> None:
    metadata = _sample_metadata(include_patch=True)
    built = llm._build_mind_loop_continuum_payload(
        assistant_id='assistant-1',
        chat_id='chat-1',
        channel='http_sse',
        metadata=metadata,
    )
    assert built is not None
    summary, extra = built
    assert summary == 'mind-loop: frame=supportive_clarity, tone=calm, density=normal, patch=overdense_meta'
    mind_loop = extra['extra']['mind_loop']
    assert mind_loop['frame_name'] == 'supportive_clarity'
    assert mind_loop['tone'] == 'calm'
    assert mind_loop['density'] == 'normal'
    assert mind_loop['meta_level'] is True
    assert mind_loop['patch_pattern'] == 'overdense_meta'
    assert mind_loop['patch_micro_action'] == 'добавить шаг-практику'
    assert mind_loop['scroll'] == 'мини-свиток участия mind-loop'
    message = extra['extra']['message']
    assert message == {
        'assistant_id': 'assistant-1',
        'chat_id': 'chat-1',
        'channel': 'http_sse',
    }


def test_build_payload_without_patch() -> None:
    metadata = _sample_metadata(include_patch=False)
    built = llm._build_mind_loop_continuum_payload(
        assistant_id='assist',
        chat_id='chat',
        channel='http_sync',
        metadata=metadata,
    )
    assert built is not None
    summary, extra = built
    assert summary == 'mind-loop: frame=supportive_clarity, tone=calm, density=normal'
    mind_loop = extra['extra']['mind_loop']
    assert mind_loop['patch_pattern'] is None
    assert mind_loop['patch_micro_action'] is None


@pytest.mark.parametrize(
    'metadata',
    [
        None,
        {},
        {'nomis_extras': None},
        {'nomis_extras': {'mind_loop': None}},
    ],
)
def test_build_payload_missing_metadata(metadata) -> None:
    built = llm._build_mind_loop_continuum_payload(
        assistant_id='assist',
        chat_id='chat',
        channel='http_sync',
        metadata=metadata,
    )
    assert built is None


def test_log_mind_loop_appends_event(monkeypatch) -> None:
    metadata = _sample_metadata(include_patch=True)
    captured: dict | None = None

    def fake_append_continuum_event(*, source, intent, summary, extra=None, **_):
        nonlocal captured
        payload = {
            'source': source,
            'intent': intent,
            'summary': summary,
        }
        if extra:
            payload.update(extra)
        captured = payload

    monkeypatch.setattr(llm.memory_store, 'append_continuum_event', fake_append_continuum_event)
    llm._log_mind_loop_continuum_if_present(
        chat_id='chat-1',
        assistant_id='assistant-1',
        channel='http_sse',
        metadata=metadata,
    )
    assert captured is not None
    assert captured['source'] == 'Nomis mind-loop'
    assert captured['intent'] == 'mind-loop'
    assert captured['extra']['message']['channel'] == 'http_sse'
    assert captured['extra']['mind_loop']['frame_name'] == 'supportive_clarity'


def test_log_mind_loop_swallow_append_errors(monkeypatch) -> None:
    metadata = _sample_metadata(include_patch=True)

    def fake_append_continuum_event(**kwargs):
        raise RuntimeError('boom')

    monkeypatch.setattr(llm.memory_store, 'append_continuum_event', fake_append_continuum_event)
    # Should not raise even though append_continuum_event blows up
    llm._log_mind_loop_continuum_if_present(
        chat_id='chat-1',
        assistant_id='assistant-1',
        channel='http_sse',
        metadata=metadata,
    )


def test_generate_sync_triggers_continuum_append(monkeypatch) -> None:
    metadata = _sample_metadata(include_patch=True)
    reply = {
        'text_for_architect': 'Готов помочь',
        'type': 'assistant_reply',
        'confidence': 0.9,
        'extras': metadata['nomis_extras'],
    }

    monkeypatch.setattr(llm.conversation_bridge, 'process_sync_message', lambda *_, **__: reply)
    monkeypatch.setattr(llm, '_save_assistant', lambda *_, **__: None)
    monkeypatch.setattr(llm, '_record_metrics', lambda *_, **__: None)
    monkeypatch.setattr(llm.stream_telemetry, 'stream_started', lambda *_, **__: None)
    monkeypatch.setattr(llm.stream_telemetry, 'stream_finished', lambda *_, **__: None)
    monkeypatch.setattr(llm, 'safe_attach_mind_loop_to_metadata', lambda *_, **__: None)
    monkeypatch.setattr(llm, '_should_use_stub', lambda *_args, **_kwargs: False)

    captured: dict | None = None

    def fake_append_continuum_event(*, source, intent, summary, extra=None, **_):
        nonlocal captured
        payload = {
            'source': source,
            'intent': intent,
            'summary': summary,
        }
        if extra:
            payload.update(extra)
        captured = payload

    monkeypatch.setattr(llm.memory_store, 'append_continuum_event', fake_append_continuum_event)

    text = asyncio.run(
        llm.generate_sync(
            chat_id='chat-sync',
            assistant_id='assistant-sync',
            user_text='Привет',
            params={},
            meta={'channel': 'http_sync'},
        )
    )

    assert text == 'Готов помочь'
    assert captured is not None
    assert captured['summary'].startswith('mind-loop: frame=')
    assert captured['extra']['mind_loop']['frame_name'] == 'supportive_clarity'

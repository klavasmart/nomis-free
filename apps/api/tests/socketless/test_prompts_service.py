from __future__ import annotations

import os
import sqlite3

import pytest

os.environ.setdefault('MODE', 'embedded')
os.environ.setdefault('APP_ENABLE_OBS_MW', '0')

from apps.api.app.services import prompts as prompts_svc  # noqa: E402


@pytest.fixture()
def conn():
    connection = sqlite3.connect(':memory:')
    connection.row_factory = sqlite3.Row
    connection.execute(
        """
        CREATE TABLE prompts (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            text TEXT NOT NULL,
            tags JSON,
            hotkey TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """
    )
    yield connection
    connection.close()


def test_prompt_crud_cycle(conn):
    created = prompts_svc.create_prompt(
        conn,
        title='Alpha',
        text='First prompt',
        tags=['ops'],
        hotkey='ctrl+1',
    )
    assert created['title'] == 'Alpha'
    assert created['text'] == 'First prompt'
    rows = prompts_svc.list_prompts(conn)
    assert len(rows) == 1
    assert rows[0]['tags'] == ['ops']

    updated = prompts_svc.update_prompt(
        conn,
        prompt_id=created['id'],
        patch={'text': 'Updated prompt', 'tags': [], 'hotkey': None},
    )
    assert updated['text'] == 'Updated prompt'
    assert updated['tags'] == []
    assert updated['hotkey'] is None

    prompts_svc.delete_prompt(conn, prompt_id=created['id'])
    assert prompts_svc.list_prompts(conn) == []


def test_list_prompts_with_query(conn):
    prompts_svc.create_prompt(conn, title='SQL tips', text='Indexes rock', tags=None, hotkey=None)
    prompts_svc.create_prompt(conn, title='Cache warmup', text='Prime requests', tags=None, hotkey=None)

    hits = prompts_svc.list_prompts(conn, q='index')
    assert len(hits) == 1
    assert hits[0]['title'] == 'SQL tips'

    hits = prompts_svc.list_prompts(conn, q='cache')
    assert len(hits) == 1
    assert hits[0]['text'] == 'Prime requests'


def test_delete_missing_prompt_raises(conn):
    with pytest.raises(KeyError):
        prompts_svc.delete_prompt(conn, prompt_id='missing')

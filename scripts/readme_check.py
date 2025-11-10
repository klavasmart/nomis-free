#!/usr/bin/env python3
"""README checker: AST-only validation for fenced blocks and doctest chunks."""

from __future__ import annotations

import ast
import os
import re
import signal
import sys
import textwrap
from contextlib import contextmanager
from pathlib import Path

README_PATH = Path('README.md')
TIMEOUT_SEC = int(os.getenv('READMECHECK_TIMEOUT', '3'))
SKIP_TOKEN = 'READMECHECK:SKIP'
HAS_SIGALRM = hasattr(signal, 'SIGALRM')


class Timeout(Exception):
    """Raised when a fenced block or doctest chunk exceeds the time limit."""


def _timeout_handler(signum, frame):  # pragma: no cover - signal glue
    raise Timeout('block timeout')


if HAS_SIGALRM:  # pragma: no cover - platform specific
    signal.signal(signal.SIGALRM, _timeout_handler)


@contextmanager
def _alarm_guard():
    if HAS_SIGALRM and TIMEOUT_SEC > 0:
        signal.alarm(TIMEOUT_SEC)
    try:
        yield
    finally:
        if HAS_SIGALRM:
            signal.alarm(0)


def _parse_code(code: str, label: str, failures: list[tuple[str, str]]) -> None:
    cleaned = textwrap.dedent(code).strip('\n')
    if not cleaned or SKIP_TOKEN in cleaned:
        return
    with _alarm_guard():
        try:
            ast.parse(cleaned, filename=label, mode='exec')
        except Timeout:
            failures.append((label, 'timeout'))
        except SyntaxError as exc:
            failures.append((label, f'syntax: {exc.lineno}:{exc.offset} {exc.msg}'))


def _check_fenced_blocks(text: str, failures: list[tuple[str, str]]) -> None:
    pattern = re.compile(r"```(?P<lang>python|py)(?P<opts>[^\n]*)\n(?P<code>.*?)```", re.I | re.S)
    for index, match in enumerate(pattern.finditer(text), start=1):
        opts = (match.group('opts') or '').strip().lower()
        if 'skip' in opts:
            continue
        code = match.group('code')
        lines = code.splitlines()
        if any(line.lstrip().startswith(('>>>', '...')) for line in lines):
            _parse_doctest_lines(lines, f'block#{index}', failures)
        else:
            _parse_code(code, f'block#{index}', failures)


def _check_doctest_chunks(lines: list[str], failures: list[tuple[str, str]]) -> None:
    chunk: list[str] = []
    start_line = 0
    for lineno, line in enumerate(lines, start=1):
        stripped = line.lstrip()
        if stripped.startswith('>>>') or (stripped.startswith('...') and chunk):
            if not chunk:
                start_line = lineno
            if stripped.startswith('>>>'):
                chunk.append(stripped[4:] if stripped.startswith('>>> ') else stripped[3:])
            elif stripped.startswith('...'):
                chunk.append(stripped[4:] if stripped.startswith('... ') else stripped[3:])
            continue
        if chunk:
            code = '\n'.join(chunk)
            chunk = []
            _parse_code(code, f'doctest@{start_line}', failures)
    if chunk:
        _parse_code('\n'.join(chunk), f'doctest@{start_line}', failures)


def _parse_doctest_lines(lines: list[str], label: str, failures: list[tuple[str, str]]) -> None:
    chunk: list[str] = []
    part = 0
    for raw in lines:
        stripped = raw.lstrip()
        if stripped.startswith('>>>'):
            if not chunk:
                part += 1
            chunk.append(stripped[4:] if stripped.startswith('>>> ') else stripped[3:])
            continue
        if stripped.startswith('...') and chunk:
            chunk.append(stripped[4:] if stripped.startswith('... ') else stripped[3:])
            continue
        if chunk:
            _parse_code('\n'.join(chunk), f'{label}:part{part}', failures)
            chunk = []
    if chunk:
        part = part if part else 1
        _parse_code('\n'.join(chunk), f'{label}:part{part}', failures)


def main() -> int:
    if not README_PATH.exists():
        print('README.md not found', file=sys.stderr)
        return 1
    text = README_PATH.read_text(encoding='utf-8')
    failures: list[tuple[str, str]] = []
    _check_fenced_blocks(text, failures)
    _check_doctest_chunks(text.splitlines(), failures)
    if failures:
        for where, message in failures:
            print(f'FAIL {where}: {message}', file=sys.stderr)
        return 1
    print('README check: OK (AST/static)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

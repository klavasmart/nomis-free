from __future__ import annotations

import os

import xdoctest

os.environ.setdefault('MODE', 'embedded')
os.environ.setdefault('APP_ENABLE_OBS_MW', '0')


def test_readme_doctest() -> None:
    xdoctest.doctest_module('README.md')

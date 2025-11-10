#!/usr/bin/env python3
"""Lightweight smoke check for Nomis core.

Usage:
    python scripts/nomis_smoke.py "текст запроса"
"""

from __future__ import annotations

import json
import sys

from core.architect_grain import ArchitectGrain


def main() -> int:
    query = "".join(sys.argv[1:]).strip() or "ping"
    arch = ArchitectGrain()
    result = arch.process(query)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

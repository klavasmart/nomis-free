#!/usr/bin/env python3
"""Lightweight health checklist aligned with Nomis architecture."""

from __future__ import annotations

import argparse
import json
import socket
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

DEFAULT_PORTS = {
    "nomis-llm": ("127.0.0.1", 8010),
    "coder-llm": ("127.0.0.1", 8011),
    "nomis-web": ("127.0.0.1", 8090),
}

REQUIRED_PATHS = (
    ("core", "dir"),
    ("core/architect_grain.py", "file"),
    ("core/response_scheduler.py", "file"),
    ("core/agent_loop.py", "file"),
    ("interfaces", "dir"),
    ("interfaces/nomis_service.py", "file"),
    ("interfaces/shim.py", "file"),
    ("memory", "dir"),
    ("storage", "dir"),
    ("bin/nomisctl", "file"),
    ("scripts/ecosystem-smoke.sh", "file"),
    ("AGENTS.md", "file"),
)

OPTIONAL_PATHS = (
    ("memory/retrieval.sqlite", "file"),
    ("memory/retrieval_index.faiss", "file"),
    ("storage/entries.jsonl", "file"),
    ("storage/agent_events.jsonl", "file"),
    ("models/active/current.gguf", "file"),
    ("docs/ARCHITECTURE.md", "file"),
)

HTTP_PROBES = (
    ("models health", "/models/health"),
    ("process ping", "/process"),
)


@dataclass
class CheckResult:
    name: str
    status: str
    detail: str


def check_paths(root: Path, paths: Iterable[tuple[str, str]], required: bool) -> list[CheckResult]:
    results: list[CheckResult] = []
    for rel, kind in paths:
        target = root / rel
        exists = target.exists()
        match kind:
            case "dir":
                ok = target.is_dir()
            case "file":
                ok = target.is_file()
            case _:
                ok = exists
        status = "PASS" if ok else ("FAIL" if required else "WARN")
        results.append(CheckResult(rel, status, str(target)))
    return results


def check_port(host: str, port: int, timeout: float = 1.0) -> CheckResult:
    name = f"{host}:{port}"
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return CheckResult(name, "PASS", "listening")
    except OSError as exc:
        return CheckResult(name, "WARN", str(exc))


def probe_http(base_url: str, path: str, payload: dict | None = None) -> CheckResult:
    url = f"{base_url.rstrip('/')}{path}"
    method = "POST" if payload is not None else "GET"
    data = None
    headers = {"Content-Type": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
    req = Request(url, data=data, method=method, headers=headers)
    try:
        with urlopen(req, timeout=3) as resp:
            status = "PASS" if 200 <= resp.status < 300 else "WARN"
            snippet = resp.read(256).decode("utf-8", "ignore")
            return CheckResult(path, status, snippet or str(resp.status))
    except URLError as exc:
        return CheckResult(path, "WARN", str(exc))


def render(results: Iterable[CheckResult]) -> None:
    for item in results:
        print(f"{item.status:<5} {item.name:<35} {item.detail}")


def summarize(results: Iterable[CheckResult]) -> None:
    counts = {"PASS": 0, "WARN": 0, "FAIL": 0}
    for item in results:
        counts[item.status] = counts.get(item.status, 0) + 1
    print("\nSummary: PASS={PASS} WARN={WARN} FAIL={FAIL}".format(**counts))
    if counts["FAIL"]:
        sys.exit(1)


def main() -> int:
    parser = argparse.ArgumentParser(description="Nomis system checklist")
    parser.add_argument("path", nargs="?", default=None,
                        help="Repository root")
    parser.add_argument(
        "--no-http",
        action="store_true",
        help="Skip HTTP probes (useful when services are down)",
    )
    args = parser.parse_args()

    root = Path(args.path).resolve() if args.path else Path(
        __file__).resolve().parents[1]
    if not root.exists():
        print(f"Root path not found: {root}", file=sys.stderr)
        return 2

    all_results: list[CheckResult] = []
    all_results.extend(check_paths(root, REQUIRED_PATHS, required=True))
    all_results.extend(check_paths(root, OPTIONAL_PATHS, required=False))

    for name, (host, port) in DEFAULT_PORTS.items():
        result = check_port(host, port)
        result.name = name
        all_results.append(result)

    if not args.no_http:
        base_url = "http://127.0.0.1:8090"
        for label, path in HTTP_PROBES:
            payload = {"text": "ping"} if path == "/process" else None
            result = probe_http(base_url, path, payload=payload)
            result.name = f"HTTP {label}"
            all_results.append(result)

    render(all_results)
    summarize(all_results)
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

import click

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

try:
    from core.orchestrator import Orchestrator
except Exception as exc:  # pragma: no cover - defensive
    click.echo(f"[respond] failed to import orchestrator: {exc}", err=True)
    sys.exit(1)


def _read_stdin() -> str:
    if sys.stdin.isatty():
        return ""
    return sys.stdin.read().strip()


@click.command()
@click.argument("text", nargs=-1)
@click.option(
    "--path",
    type=click.Choice(["auto", "fast", "heavy"], case_sensitive=False),
    default="auto",
    show_default=True,
    help="Force fast/heavy route or let the scheduler decide.",
)
@click.option("--meta", default="{}", help="JSON metadata attached to the request.")
@click.option("--quiet", is_flag=True, help="Suppress route banner, print reply only.")
def main(text: tuple[str, ...], path: str, meta: str, quiet: bool) -> None:
    """Send a prompt to the Nomis orchestrator and print the reply."""

    message = " ".join(text).strip()
    if not message:
        message = _read_stdin()
    if not message:
        click.echo("Provide text via argument or stdin.", err=True)
        sys.exit(2)

    try:
        meta_dict = json.loads(meta) if meta else {}
    except json.JSONDecodeError as exc:
        click.echo(f"Invalid meta JSON: {exc}", err=True)
        sys.exit(2)

    orch = Orchestrator()

    route_hint: Optional[str] = None
    if path != "auto":
        route_hint = path.lower()
    reply = orch.talk(message, path=route_hint, meta=meta_dict)
    chosen = route_hint or orch.decide_path(message, preferred=None)

    if not quiet:
        click.echo(f"[route={chosen}]")
    click.echo(reply)


if __name__ == "__main__":
    main()

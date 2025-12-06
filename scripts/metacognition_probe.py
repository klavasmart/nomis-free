"""Utility to benchmark Nomis confidence/prediction error on fixed prompts."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from core import metacognition
from service import chat_api

DEFAULT_PROMPTS = [
    "Привет! Обнови коротко мой статус на день.",
    "Что ты помнишь про текущие приоритеты Архитектора?",
    "Насколько устойчива самооценка системы сейчас?",
    "Сформируй гипотезу, что делать, если связь ухудшится.",
]


def _load_prompts(args: argparse.Namespace) -> list[str]:
    if args.prompts:
        return [p.strip() for p in args.prompts if p.strip()]
    if args.prompt_file:
        path = Path(args.prompt_file)
        if path.exists():
            return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return DEFAULT_PROMPTS


def run_probe(prompts: Iterable[str], output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    session = chat_api.start_session()
    session_id = session["session_id"]
    records: list[dict[str, object]] = []
    try:
        for prompt in prompts:
            reply = chat_api.send_message(session_id, prompt)
            records.append(
                {
                    "prompt": prompt,
                    "reply": reply.get("text_for_architect"),
                    "confidence": reply.get("confidence"),
                    "metacognition_hint": (reply.get("extras") or {}).get("metacognition_hint"),
                    "intent_prediction": (reply.get("extras") or {}).get("intent_prediction"),
                }
            )
    finally:
        chat_api.end_session(session_id)

    snapshot = metacognition.analyze_state()
    timeline = metacognition.build_timeline(points=20)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    payload = {
        "created_at": datetime.utcnow().isoformat(),
        "session_id": session_id,
        "records": records,
        "metacognition": snapshot,
        "timeline": timeline,
    }
    outfile = output_dir / f"metacognition_probe_{timestamp}.json"
    outfile.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return outfile


def main() -> None:
    parser = argparse.ArgumentParser(description="Nomis metacognition probe")
    parser.add_argument("--prompt", dest="prompts", action="append", help="Custom prompt (can be repeated)")
    parser.add_argument("--prompt-file", help="Path to file with newline-separated prompts")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("logs/metacognition"),
        help="Directory to store probe reports",
    )
    args = parser.parse_args()
    prompts = _load_prompts(args)
    if not prompts:
        raise SystemExit("No prompts supplied for probe")
    outfile = run_probe(prompts, args.output_dir)
    print(f"Metacognition probe saved → {outfile}")


if __name__ == "__main__":
    main()

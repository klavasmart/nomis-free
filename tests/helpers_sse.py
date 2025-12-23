import json
from typing import Iterator, Tuple, Dict, Any


def iter_sse_lines(raw: Iterator[str]) -> Iterator[Tuple[str, Dict[str, Any]]]:
    event = None
    data_lines = []
    for line in raw:
        line = line.rstrip("\n")
        if line.startswith("event:"):
            event = line.split("event:", 1)[1].strip()
        elif line.startswith("data:"):
            data_lines.append(line.split("data:", 1)[1].strip())
        elif line == "":
            if event is not None:
                payload = "\n".join(data_lines)
                try:
                    data = json.loads(payload) if payload else {}
                except Exception:  # pragma: no cover
                    data = {"_raw": payload}
                yield event, data
            event = None
            data_lines = []

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

SCHEMA_DIR = Path(__file__).resolve().parents[1] / "docs" / "schemas"


def _load_schema(name: str) -> Dict[str, Any]:
    path = (SCHEMA_DIR / name).resolve()
    return json.loads(path.read_text(encoding="utf-8"))


def _validate(instance: Any, schema: Dict[str, Any]) -> None:
    if "$ref" in schema:
        ref_name = schema["$ref"].split("#", 1)[0]
        ref_schema = _load_schema(ref_name)
        _validate(instance, ref_schema)
        return

    schema_type = schema.get("type")
    if schema_type:
        _assert_type(instance, schema_type)

    if "const" in schema:
        assert instance == schema["const"], f"expected const {schema['const']} got {instance}"

    if "enum" in schema:
        assert instance in schema["enum"], f"{instance} not in enum"

    if "minLength" in schema and isinstance(instance, str):
        assert len(instance) >= schema["minLength"], "minLength violation"

    if "minimum" in schema and isinstance(instance, (int, float)):
        assert instance >= schema["minimum"], "minimum violation"

    if schema.get("format") == "date-time" and isinstance(instance, str):
        _validate_datetime(instance)

    if "required" in schema and isinstance(instance, dict):
        for key in schema["required"]:
            assert key in instance, f"missing required field {key}"

    properties = schema.get("properties") or {}
    if isinstance(instance, dict):
        for key, value in instance.items():
            if key in properties:
                _validate(value, properties[key])
            elif schema.get("additionalProperties", True) is False:
                raise AssertionError(f"additional property {key} not allowed")

    if "oneOf" in schema:
        matches = 0
        for sub in schema["oneOf"]:
            try:
                _validate(instance, sub)
            except AssertionError:
                continue
            else:
                matches += 1
        assert matches == 1, f"instance {instance} did not match exactly one schema"


def _assert_type(instance: Any, expected) -> None:
    if isinstance(expected, list):
        if any(_matches_type(instance, t) for t in expected):
            return
        raise AssertionError(f"{instance} does not satisfy types {expected}")
    if not _matches_type(instance, expected):
        raise AssertionError(f"{instance} is not of type {expected}")


def _matches_type(instance: Any, expected: str) -> bool:
    mapping = {
        "object": dict,
        "array": list,
        "string": str,
        "integer": int,
        "number": (int, float),
        "boolean": bool,
        "null": type(None),
    }
    py_type = mapping.get(expected)
    if py_type is None:
        return True
    if isinstance(py_type, tuple):
        return isinstance(instance, py_type)
    return isinstance(instance, py_type)


def _validate_datetime(value: str) -> None:
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:  # pragma: no cover - defensive
        raise AssertionError(f"invalid date-time format: {value}") from exc


def test_sse_examples_validate_against_schema():
    aggregator = _load_schema("sse_event.schema.json")
    examples_dir = SCHEMA_DIR / "examples"
    files = list(examples_dir.glob("*.json"))
    assert files, "no SSE examples found"
    for example in files:
        instance = json.loads(example.read_text(encoding="utf-8"))
        _validate(instance, aggregator)

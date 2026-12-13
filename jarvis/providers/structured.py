"""Validated structured output for model responses.

Uses a deliberately explicit JSON Schema subset instead of silently accepting
unchecked JSON. Unknown *validation* keywords fail closed; annotation keywords
are ignored. This keeps the contract honest: if a schema needs a feature the
validator does not implement, callers get ``UnsupportedSchemaError`` rather
than a false pass.
"""

from __future__ import annotations

import json
import re
from typing import Any

from jarvis.providers.base import StructuredOutputError

_ANNOTATIONS = {
    "$schema",
    "$id",
    "$comment",
    "title",
    "description",
    "default",
    "examples",
    "deprecated",
    "readOnly",
    "writeOnly",
}
_SUPPORTED = {
    "type",
    "properties",
    "required",
    "additionalProperties",
    "items",
    "enum",
    "const",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "minLength",
    "maxLength",
    "pattern",
    "minItems",
    "maxItems",
    "anyOf",
    "allOf",
    "oneOf",
    "$ref",
    "$defs",
    "definitions",
}
_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "number": (int, float),
    "integer": int,
    "boolean": bool,
    "null": type(None),
}


class UnsupportedSchemaError(ValueError):
    """The schema uses a validation keyword this validator does not implement."""


def _check_schema(schema: Any, path: str = "$") -> None:
    if not isinstance(schema, dict):
        raise UnsupportedSchemaError(f"{path}: schema must be an object")
    unknown = set(schema) - _SUPPORTED - _ANNOTATIONS
    if unknown:
        raise UnsupportedSchemaError(
            f"{path}: unsupported schema keywords: {', '.join(sorted(unknown))}"
        )
    for key in ("properties", "$defs", "definitions"):
        if isinstance(schema.get(key), dict):
            for name, child in schema[key].items():
                _check_schema(child, f"{path}.{key}.{name}")
    if isinstance(schema.get("items"), dict):
        _check_schema(schema["items"], f"{path}.items")
    if isinstance(schema.get("additionalProperties"), dict):
        _check_schema(schema["additionalProperties"], f"{path}.additionalProperties")
    for key in ("anyOf", "allOf", "oneOf"):
        if key in schema:
            if not isinstance(schema[key], list) or not schema[key]:
                raise UnsupportedSchemaError(f"{path}.{key} must be a non-empty array")
            for index, child in enumerate(schema[key]):
                _check_schema(child, f"{path}.{key}[{index}]")


def _resolve_ref(ref: str, root: dict[str, Any]) -> dict[str, Any]:
    if not ref.startswith("#/"):
        raise UnsupportedSchemaError(f"Only local references are supported, got '{ref}'")
    node: Any = root
    for part in ref[2:].split("/"):
        if not isinstance(node, dict) or part not in node:
            raise UnsupportedSchemaError(f"Unresolved schema reference '{ref}'")
        node = node[part]
    if not isinstance(node, dict):
        raise UnsupportedSchemaError(f"Schema reference '{ref}' is not an object")
    return node


def _type_matches(value: Any, expected: str) -> bool:
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    python_type = _TYPES.get(expected)
    if python_type is None:
        raise UnsupportedSchemaError(f"Unsupported type '{expected}'")
    return isinstance(value, python_type)


def _validate(
    value: Any,
    schema: dict[str, Any],
    root: dict[str, Any],
    path: str,
    errors: list[str],
) -> None:
    if "$ref" in schema:
        _validate(value, _resolve_ref(str(schema["$ref"]), root), root, path, errors)
        return

    expected = schema.get("type")
    if expected is not None:
        expected_types = [expected] if isinstance(expected, str) else list(expected)
        if not any(_type_matches(value, item) for item in expected_types):
            errors.append(f"{path}: expected {'/'.join(expected_types)}")
            return

    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: must equal {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: must be one of {schema['enum']!r}")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: must be >= {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: must be <= {schema['maximum']}")
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            errors.append(f"{path}: must be > {schema['exclusiveMinimum']}")
        if "exclusiveMaximum" in schema and value >= schema["exclusiveMaximum"]:
            errors.append(f"{path}: must be < {schema['exclusiveMaximum']}")

    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: shorter than {schema['minLength']} characters")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{path}: longer than {schema['maxLength']} characters")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{path}: does not match pattern {schema['pattern']!r}")

    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: fewer than {schema['minItems']} items")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{path}: more than {schema['maxItems']} items")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(value):
                _validate(item, item_schema, root, f"{path}[{index}]", errors)

    if isinstance(value, dict):
        required = schema.get("required") or []
        for name in required:
            if name not in value:
                errors.append(f"{path}: missing required property '{name}'")
        properties = schema.get("properties") or {}
        for name, child in properties.items():
            if name in value:
                _validate(value[name], child, root, f"{path}.{name}", errors)
        additional = schema.get("additionalProperties", True)
        if additional is False:
            extra = set(value) - set(properties)
            for name in sorted(extra):
                errors.append(f"{path}: unexpected property '{name}'")
        elif isinstance(additional, dict):
            for name in set(value) - set(properties):
                _validate(value[name], additional, root, f"{path}.{name}", errors)

    seen_errors = len(errors)
    for key in ("allOf", "anyOf", "oneOf"):
        branches = schema.get(key)
        if not branches:
            continue
        branch_results: list[list[str]] = []
        for branch in branches:
            local: list[str] = []
            _validate(value, branch, root, path, local)
            branch_results.append(local)
        if key == "allOf":
            for local in branch_results:
                errors.extend(local)
        elif key == "anyOf" and all(branch_results):
            errors.append(f"{path}: does not match any allowed schema")
        elif key == "oneOf" and sum(not local for local in branch_results) != 1:
            errors.append(f"{path}: must match exactly one allowed schema")
        if len(errors) > seen_errors:
            seen_errors = len(errors)


def validate_structured(
    content: str | dict[str, Any] | list[Any],
    schema: dict[str, Any],
    *,
    provider: str = "",
    model: str = "",
) -> Any:
    """Parse and validate model output, raising ``StructuredOutputError``."""
    _check_schema(schema)
    if isinstance(content, str):
        try:
            value = json.loads(content)
        except json.JSONDecodeError as exc:
            raise StructuredOutputError(
                f"Structured output is not valid JSON: {exc.msg}",
                errors=[f"$: invalid JSON at line {exc.lineno} column {exc.colno}"],
            ) from exc
    else:
        value = content

    errors: list[str] = []
    _validate(value, schema, schema, "$", errors)
    if errors:
        identity = f" from {provider}/{model}" if provider or model else ""
        raise StructuredOutputError(
            f"Structured output{identity} failed validation: {'; '.join(errors[:8])}",
            errors=errors,
        )
    return value


def json_schema_response_format(
    schema: dict[str, Any],
    *,
    name: str = "jarvis_response",
    strict: bool = True,
) -> dict[str, Any]:
    """Build an OpenAI-compatible ``response_format`` for a JSON schema."""
    _check_schema(schema)
    return {
        "type": "json_schema",
        "json_schema": {"name": name, "schema": schema, "strict": strict},
    }

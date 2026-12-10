"""The project file's JSON Schema, generated from the model (design note 82, #348).

What a tool that writes a ``project.json`` checks its file against, without
importing sloads. Types and defaults come from the ``models/`` dataclasses, the
class of each field from :func:`sloads.field_registry.field_class`, and its unit
from :func:`sloads.units.stored_unit`; nothing is declared here.

The committed copy is ``schema/project.schema.json``. Regenerate it after a
schema change, with the data dictionary::

    .venv/bin/python scripts/generate_data_dict.py

Guard: ``tests/test_project_schema.py``. The loader does **not** validate
against it -- it stays tolerant (M2R-7) -- but :func:`dropped_keys`, the same
walk, is how it names the keys it did not recognise.
"""

from __future__ import annotations

import dataclasses
import json
import typing
from enum import Enum
from functools import lru_cache
from typing import Any, Dict, List

from .field_registry import BY_PATH, LIST_MARKER, RESULT_SLICES, _hints, field_class
from .models import SCHEMA_VERSION, Project
from .units import stored_unit

#: ``Project`` attributes that are never written to a file.
_TRANSIENT = ("migration_notes",)

_SCALARS = {float: "number", int: "integer", str: "string", bool: "boolean"}

_DESCRIPTION = (
    "A sloads project file. Generated from the sloads data model; do not edit. "
    "Stored values are always Imperial, whatever unit_system says. Stations, butt "
    "lines and waterlines are in the airplane frame of docs/10_standard/CONVENTIONS.md "
    "section 1. x-unit is the stored unit ('-' in a pair: that member does not "
    "convert). x-class says what a supplied value does: required (the record cannot "
    "be read without it), input, override (blank takes the value of x-owner), ignored "
    "(x-owner always governs) or read-only (written by sloads). A default is what a "
    "missing key is read as, not a statement that the key is safe to omit: 0 or blank "
    "often means 'not entered'."
)


def _json_default(field: "dataclasses.Field[Any]") -> Any:
    """``field``'s declared default as JSON, or ``MISSING`` if it has none to state."""
    if field.default is not dataclasses.MISSING:
        value = field.default
    elif field.default_factory is not dataclasses.MISSING:
        value = field.default_factory()
    else:
        return dataclasses.MISSING
    if dataclasses.is_dataclass(value):
        return dataclasses.MISSING
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (set, frozenset)):
        return sorted(v.value if isinstance(v, Enum) else v for v in value)
    return list(value) if isinstance(value, tuple) else value


def _type(annotation: Any, path: str) -> Dict[str, Any]:
    """The schema of one annotation; ``path`` is the registry path it sits at."""
    origin, args = typing.get_origin(annotation), typing.get_args(annotation)
    if origin is typing.Union:
        options = [_type(a, path) for a in args if a is not type(None)]
        return {"anyOf": options + [{"type": "null"}]} if type(None) in args else {"anyOf": options}
    if origin is tuple:
        return {"type": "array", "prefixItems": [_type(a, path) for a in args],
                "minItems": len(args), "maxItems": len(args)}
    if origin in (list, set):
        return {"type": "array", "items": _type(args[0], path + LIST_MARKER)}
    if origin is dict:
        return {"type": "object", "additionalProperties": _type(args[1], path)}
    if dataclasses.is_dataclass(annotation):
        return _record(annotation, path + ".")
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        return {"enum": [e.value for e in annotation]}
    return {"type": _SCALARS[annotation]}  # KeyError: a type the file format has no form for


def _holds_numbers(annotation: Any) -> bool:
    args = typing.get_args(annotation)
    return any(map(_holds_numbers, args)) if args else annotation in (float, int)


def _record(cls: Any, prefix: str) -> Dict[str, Any]:
    hints = _hints(cls)
    properties: Dict[str, Any] = {}
    required: List[str] = []
    for field in dataclasses.fields(cls):
        if not prefix and field.name in _TRANSIENT:
            continue
        path = prefix + field.name
        if path in RESULT_SLICES:
            node: Dict[str, Any] = {"type": ["object", "null"]}
        else:
            node = _type(hints[field.name], path)
        kind = field_class(path)
        if kind is not None:
            node["x-class"] = kind.value
        if path in BY_PATH:
            if BY_PATH[path].derived_from:
                node["x-owner"] = BY_PATH[path].derived_from
            if _holds_numbers(hints[field.name]):
                node["x-unit"] = stored_unit(field.name)
        default = _json_default(field)
        if default is dataclasses.MISSING:
            if (field.default is dataclasses.MISSING
                    and field.default_factory is dataclasses.MISSING):
                required.append(field.name)
        else:
            node["default"] = default
        properties[field.name] = node
    out: Dict[str, Any] = {"type": "object", "properties": properties,
                           "additionalProperties": False}
    if required:
        out["required"] = required
    return out


@lru_cache(maxsize=None)
def project_schema() -> Dict[str, Any]:
    """The JSON Schema (draft 2020-12) of a project file. Shared: do not modify."""
    root = _record(Project, "")
    root["properties"]["schema_version"] = {"const": SCHEMA_VERSION}
    root["required"] = ["schema_version"]
    return {"$schema": "https://json-schema.org/draft/2020-12/schema",
            "title": f"sloads project file, schema version {SCHEMA_VERSION}",
            "description": _DESCRIPTION, **root}


def render() -> str:
    """The text of ``schema/project.schema.json``."""
    return json.dumps(project_schema(), indent=1, ensure_ascii=False) + "\n"


def dropped_keys(data: Any) -> List[str]:
    """The keys of a current-version project dict that the reader does not know."""
    found: List[str] = []

    def walk(node: Dict[str, Any], value: Any, path: str) -> None:
        for option in node.get("anyOf", ()):
            walk(option, value, path)
        if isinstance(value, dict) and "properties" in node:
            for key, child in value.items():
                if key in node["properties"]:
                    walk(node["properties"][key], child, f"{path}{key}.")
                else:
                    found.append(f"{path}{key}")
        elif isinstance(value, list) and "items" in node:
            for i, child in enumerate(value):
                walk(node["items"], child, f"{path[:-1]}[{i}].")

    walk(project_schema(), {k: v for k, v in data.items() if k not in _TRANSIENT}, "")
    return found

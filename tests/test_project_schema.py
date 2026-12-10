"""The published project-file schema (design note 82, #348).

The schema is generated, so the gates are about what it *says*: it equals a
fresh render (G-82.1), accepts every file sloads wrote (G-82.2), refuses what a
writer gets wrong (G-82.3) and answers for every registry field (G-82.4). The
two load changes that came with it are gated here too: a stored ``mass`` is
replaced by what the inputs derive (G-82.5) and a dropped key is named (G-82.6).
"""

from __future__ import annotations

import copy
import glob
import json
import os
import warnings

import pytest

from sloads import field_registry as fr
from sloads import io
from sloads.migrations import migrate
from sloads.modules.weight_onecg import build_mass
from sloads.project_schema import dropped_keys, project_schema, render

jsonschema = pytest.importorskip("jsonschema")

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_EXAMPLES = sorted(glob.glob(os.path.join(_ROOT, "examples", "*.project.json")))
_RELEASED = sorted(glob.glob(os.path.join(_ROOT, "tests", "fixtures_schema", "release_*.json")))


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _leaves(error):
    """The innermost errors: ``anyOf`` reports the Optional, not the field."""
    return [leaf for c in error.context for leaf in _leaves(c)] if error.context else [error]


def _errors(data):
    """``path: message`` for every error the schema finds in ``data``."""
    found = jsonschema.Draft202012Validator(project_schema()).iter_errors(data)
    return ["/".join(map(str, e.absolute_path)) + ": " + e.message
            for top in found for e in _leaves(top)]


def test_the_committed_schema_is_current():
    with open(os.path.join(_ROOT, "schema", "project.schema.json"), encoding="utf-8") as fh:
        assert fh.read() == render(), (
            "schema/project.schema.json is stale -- regenerate it: "
            "`.venv/bin/python scripts/generate_data_dict.py`")
    jsonschema.Draft202012Validator.check_schema(project_schema())


@pytest.mark.parametrize("path", _EXAMPLES + _RELEASED, ids=os.path.basename)
def test_every_file_sloads_wrote_validates(path):
    data = migrate(_read(path))
    data.pop("migration_notes", None)
    assert _errors(data) == []
    assert dropped_keys(data) == []
    saved = json.loads(json.dumps(io.project_to_dict(io.project_from_dict(data))))
    assert _errors(saved) == []


def _sconfig_key(d):
    d["geometry"]["empennage"]["airplane_length_in"] = 892.8


@pytest.mark.parametrize("change, expected", [
    (_sconfig_key, "geometry/empennage: Additional properties"),
    (lambda d: d["speeds"].update(chosen_vcc=1.0), "speeds: Additional properties"),
    (lambda d: d["speeds"].update(chosen_vc="fast"), "speeds/chosen_vc: 'fast'"),
    (lambda d: d["weight"]["items"][0].pop("weight_lb"), "weight/items/0: 'weight_lb' is a required"),
    (lambda d: d.update(schema_version=1), "schema_version: "),
    (lambda d: d.pop("schema_version"), ": 'schema_version' is a required"),
])
def test_the_schema_refuses_what_a_writer_gets_wrong(change, expected):
    data = _read(_EXAMPLES[0])
    change(data)
    assert any(e.startswith(expected) for e in _errors(data)), _errors(data)


def _classed(node, path=""):
    """``{registry path: node}`` for every classed field of the schema."""
    out = {}
    for option in node.get("anyOf", ()):
        out.update(_classed(option, path))
    if "items" in node:
        out.update(_classed(node["items"], path + fr.LIST_MARKER))
    for name, child in node.get("properties", {}).items():
        here = f"{path}.{name}" if path else name
        if "x-class" in child:
            out[here] = child
        out.update(_classed(child, here))
    return out


def test_every_registry_field_has_one_class_and_a_unit():
    found = _classed(project_schema())
    assert set(found) == set(fr.BY_PATH) | set(fr.RESULT_SLICES)
    for path, node in found.items():
        assert node["x-class"] == fr.field_class(path).value
        assert node.get("x-unit", "stated"), f"{path} holds a number and states no unit"


def test_a_stale_mass_slice_is_replaced_on_load():
    data = _read(os.path.join(_ROOT, "examples", "atr42_300.project.json"))
    entered = data["mass"]["cases"][0]["cg_x"]
    data["mass"]["cases"][0]["cg_x"] = entered + 16.0
    project = io.project_from_dict(data)
    assert project.mass == build_mass(project)
    assert project.mass.cases[0].cg_x == entered


def test_a_text_weight_still_opens_so_its_page_can_repair_it():
    data = _read(_EXAMPLES[0])
    data["weight"]["items"][0]["weight_lb"] = "12"
    assert io.project_from_dict(data).mass is None


def test_dropped_keys_are_named_once():
    data = copy.deepcopy(_read(_EXAMPLES[0]))
    _sconfig_key(data)
    data["weight"]["items"][1]["colour"] = "red"
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        io.project_from_dict(data)
    said = [str(w.message) for w in caught if "does not know" in str(w.message)]
    assert len(said) == 1
    assert "geometry.empennage.airplane_length_in" in said[0]
    assert "weight.items[1].colour" in said[0]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))

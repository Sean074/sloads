"""A stored ``envelope`` or ``loads`` slice in a project file is not read (#514).

Design note 82 D-82.7: "This is what 'read-only' means: a value supplied in a file
is replaced." The loader took a stored V-n matrix as it stood, so a CG weight changed
in the file left the matrix, the selection, the tail and fuselage files and the deck
at the old weight: 11 to 12 % off on ``ga6_normal``, with no message.
"""

from __future__ import annotations

import json
import os
import sys
import warnings

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sloads.modules  # noqa: F401
from sloads import io
from sloads.models import LoadsResult
from sloads.modules.flight_envelope import build_envelope
from sloads.modules.select import default_critical, default_envelope

_GA6 = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "examples", "ga6_normal.project.json")


def _stall(env):
    """STALL +N at CG1, sea level: the issue's point."""
    return next(p for p in env.vn if p.condition == "STALL +N" and p.cg == "CG1"
                and p.altitude_ft == 0.0)


def _file_with_its_envelope(tmp_path, edit=None):
    """``ga6_normal`` written with the envelope its inputs derive, as another tool or
    an older version would write it, then the inputs edited in the file."""
    project = io.load_project(_GA6)
    project.envelope = build_envelope(project)
    data = io.project_to_dict(project)
    assert data["envelope"]["vn"]
    if edit is not None:
        edit(data)
    path = tmp_path / "stale.project.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def _lighter_cg1(data):
    case = next(c for c in data["weight"]["cg_cases"] if c["name"] == "CG1")
    assert case["weight_lb"] == 3400
    case["weight_lb"] = 3060.0


def test_the_stored_matrix_was_at_the_old_weight():
    """What the file holds: the 3,400 lb point, wing lift 12,391.7 lb."""
    stored = _stall(build_envelope(io.load_project(_GA6)))
    assert stored.lzw == pytest.approx(12391.7, rel=1e-4)


def test_a_changed_cg_weight_is_what_the_delivered_matrix_is_balanced_at(tmp_path):
    """The acceptance number: 11,170.3 lb recomputed, not the stored 12,391.7."""
    path = _file_with_its_envelope(tmp_path, _lighter_cg1)
    with pytest.warns(UserWarning, match="stored envelope result slice is not read"):
        project = io.load_project(path)
    assert project.envelope is None
    point = _stall(default_envelope(project))
    assert point.lzw == pytest.approx(11170.3, rel=1e-4)
    # Scored outside the stored slice: the same edit made to the project in memory.
    fresh = io.load_project(_GA6)
    next(c for c in fresh.weight.cg_cases if c.name == "CG1").weight_lb = 3060.0
    assert point.lzw == pytest.approx(_stall(build_envelope(fresh)).lzw, rel=1e-12)


def test_the_selection_follows_the_inputs_too(tmp_path):
    """SELECT's critical set came from the same stored slice."""
    path = _file_with_its_envelope(tmp_path, _lighter_cg1)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        project = io.load_project(path)
    fresh = io.load_project(_GA6)
    next(c for c in fresh.weight.cg_cases if c.name == "CG1").weight_lb = 3060.0
    got = {c.label: c.loads for c in default_critical(project).conditions}
    want = {c.label: c.loads for c in default_critical(fresh).conditions}
    assert got == want


def test_an_unedited_file_gives_the_same_matrix_and_still_says_so(tmp_path):
    path = _file_with_its_envelope(tmp_path)
    with pytest.warns(UserWarning, match="design note 82 D-82.7"):
        project = io.load_project(path)
    assert _stall(default_envelope(project)).lzw == pytest.approx(12391.7, rel=1e-4)


def test_a_stored_loads_slice_is_not_read_either():
    data = io.project_to_dict(io.load_project(_GA6))
    data["loads"] = io.loads_to_dict(LoadsResult())
    data["loads"]["wing_net"] = [{"case": "stale"}]
    with pytest.warns(UserWarning, match="stored loads result slice is not read"):
        project = io.project_from_dict(data)
    assert project.loads is None


def test_a_file_with_neither_slice_opens_without_the_warning():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        io.load_project(_GA6)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))

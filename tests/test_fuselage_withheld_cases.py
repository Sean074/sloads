"""A fuselage condition with no loading of its own is not delivered (#507).

The whole-program review of 0.13.0 found ``baron_58``'s F-02, F-04, F-51 and F-53 (a
4,200 lb point the weight items cannot load) delivered with the fuselage masses of every
weight row aboard: 15,456 lb of downward load where the airplane at that point allows
about 9,150. The bound here is scored from the project's own weights and the V-n point,
not from the mass state the beam was built on.
"""

from __future__ import annotations

import csv
import io
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sloads.cg_cases import flight_cases
from sloads.io import load_project
from sloads.modules.body_loads import build_body_loads, critical_fuselage_conditions, withheld_conditions
from sloads.modules.select import default_envelope
from sloads.report import applied as ap

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
_ALL = ("ga6_normal", "baron_58", "atr42_300", "concept_regional_jet", "concept_heavy")


def _project(name):
    return load_project(os.path.join(_EXAMPLES, f"{name}.project.json"))


def _file(project):
    text = ap.applied_load_csv(build_body_loads(project), component="fuselage", project=project)
    head = [ln for ln in text.splitlines() if ln.startswith("#")]
    body = "\n".join(ln for ln in text.splitlines() if not ln.startswith("#"))
    return head, list(csv.DictReader(io.StringIO(body)))


def test_the_baron_delivers_the_substitutes_and_not_the_cases_it_cannot_load():
    project = _project("baron_58")
    delivered = {r.case_ref.case_id for r in build_body_loads(project)}
    assert delivered == {"F-01", "F-03", "F-50", "F-52", "F-31", "F-33", "F-41", "F-43"}
    pairs = {c.case_ref.case_id: s.case_ref.case_id for c, s in withheld_conditions(project)}
    assert pairs == {"F-02": "F-31", "F-04": "F-33", "F-51": "F-41", "F-53": "F-43"}


def test_the_file_names_each_case_it_leaves_out_and_its_substitute():
    head, rows = _file(_project("baron_58"))
    assert not {"F-02", "F-04", "F-51", "F-53"} & {r["Case ID"] for r in rows}
    left_out = [ln for ln in head if ln.startswith("# NOT IN THIS FILE:")]
    assert len(left_out) == 4
    assert any("F-02" in ln and "F-31" in ln and "is delivered in its place" in ln for ln in left_out)
    head, _ = _file(_project("ga6_normal"))
    assert not [ln for ln in head if "NOT IN THIS FILE" in ln]


@pytest.mark.parametrize("name", _ALL)
def test_no_delivered_case_carries_more_than_its_airplane_weighs(name):
    """The downward load on the body is at most the load factor times the whole airplane
    at that weight and CG case, plus the tail's download. A coarse bound that holds whatever
    the wing carries; the Baron's four cases are caught by name in the tests above."""
    project = _project(name)
    weights = {c.name: c.weight_lb for c in flight_cases(project)}
    vn = {p.case: p for p in default_envelope(project).vn}
    point = {c.case_ref.case_id: vn[c.case] for c in critical_fuselage_conditions(project)
             if c.case in vn}
    _, rows = _file(project)
    down = {}
    for r in rows:
        fz = float(next(v for k, v in r.items() if k.startswith("Fz")))
        if fz < 0.0:
            down[r["Case ID"]] = down.get(r["Case ID"], 0.0) - fz
    assert down, name
    for case_id, total in down.items():
        p = point[case_id]
        assert total <= abs(p.nz) * weights[p.cg] + abs(p.lt) + 1.0, (name, case_id, total)


@pytest.mark.parametrize("name", _ALL)
def test_every_delivered_case_is_on_a_loading_of_its_own(name):
    for r in build_body_loads(_project(name)):
        assert "item database" not in (r.mass_state or ""), (name, r.case)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))

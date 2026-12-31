"""Where the balancing tail load enters the fuselage beam (#509).

The trim solves the tail load on a line of action (``flight_loads.xtc``, ``xtf`` flaps
down) and the balanced deck applies it there, on the tail. The fuselage receives it
through the tail's joint: the attachment of a conventional tail, the fin root of a
T-tail. The body beam used the tail's 25 % MAC station, or silently the aft-most mass
when the project had no empennage record, and put ``concept_heavy``'s governing aft
bending 26 % low. Owner's ruling of 2026-12-31: the line of action is the trim station,
the load enters at the beam model's connection as a force and a couple, and a project
with no tail geometry takes it at the trim station as a stated assumption.

The checks are scored against the deck's own grids and load set, an independent sum of
the entered masses, and the figures the review measured, not against ``body_loads``.
"""

from __future__ import annotations

import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sloads.modules  # noqa: F401
from sloads import io
from sloads.export.lra_model import lra_model_bdf
from sloads.models import MissingInputError
from sloads.modules import body_loads as bl
from sloads.modules.balance import build_balanced_cases
from sloads.report import applied as ap

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")


def _project(name: str):
    return io.load_project(os.path.join(_EXAMPLES, f"{name}.project.json"))


def _tail_row(result):
    return next(s for s in result.stations if s.source == "tail")


def _aft_root(result):
    return next(s for s in result.stations if s.source == "root" and s.region == bl.AFT)


def _deck_grids(project):
    """``{gid: x}`` and the independent grid of every RBE2, from the LRA deck."""
    grids, ties = {}, []
    for line in lra_model_bdf(project).splitlines():
        f = [c.strip() for c in line.split(",")]
        if f[0] == "GRID":
            grids[int(f[1])] = float(f[3])
        elif f[0] == "RBE2":
            ties.append((int(f[2]), [int(g) for g in f[4:] if g]))
    return grids, ties


# --- the entry is the beam model's connection --------------------------------- #
@pytest.mark.parametrize("name, basis, fittings", [
    ("ga6_normal", bl.ENTRY_HTAIL_ATTACH, 2),        # conventional: the h-tail attachment pair
    ("baron_58", bl.ENTRY_HTAIL_ATTACH, 2),
    ("atr42_300", bl.ENTRY_VTAIL_ROOT, 1),           # T-tail: the fin root alone
    ("concept_regional_jet", bl.ENTRY_VTAIL_ROOT, 1),
])
def test_the_tail_row_sits_on_the_fuselage_grid_the_tail_is_tied_to(name, basis, fittings):
    """The deck ties the tail's joint grids (band 27) to fuselage grids (band 22): the
    h-tail's attachment pair to one, the fin root to another. A T-tail has the fin root
    tie only. The body beam's tail row is at the station of the grid that carries the
    horizontal tail's load."""
    project = _project(name)
    entry = bl.tail_entry(project)
    assert entry.basis == basis
    grids, ties = _deck_grids(project)
    tied = [independent for independent, dependents in ties
            if independent // 1000 == 22 and len(dependents) == fittings
            and all(g // 1000 == 27 for g in dependents)]
    assert len(tied) == 1, (name, tied)
    assert entry.x == pytest.approx(grids[tied[0]], abs=1e-3)
    for result in bl.build_body_loads(project):
        assert _tail_row(result).x == entry.x


@pytest.mark.parametrize("name", ["ga6_normal", "atr42_300"])
def test_the_tail_row_is_statically_the_deck_s_tail_air_load(name):
    """One conventional tail and one T-tail. The balanced case applies the tail air
    load on the tail, resultant on the trim station. The body beam's row -- a force and
    a couple at the joint -- has the same force and the same moment about the origin."""
    project = _project(name)
    cases = {c.case_ref.case_id: c for c in build_balanced_cases(project, []) if c.case_ref}
    scored = 0
    for result in bl.build_body_loads(project):
        case = cases.get(result.case_ref.case_id)
        if case is None:
            continue
        air = [ld for ld in case.loads if ld.source == "tail-air"]
        force = math.fsum(ld.fz for ld in air)
        moment = math.fsum(ld.my - ld.x * ld.fz for ld in air)     # right-handed about +y
        row = _tail_row(result)
        assert row.fz == pytest.approx(force, rel=1e-6), (name, result.case)
        assert row.couple - row.x * row.fz == pytest.approx(moment, rel=1e-4), (name, result.case)
        # and that resultant is on the station the trim solved it at
        assert -moment / force == pytest.approx(project.flight_loads.xtc, abs=0.05)
        scored += 1
    assert scored >= 2, name


def test_a_t_tail_s_body_carries_no_tail_load_aft_of_the_fin_root():
    """``atr42_300``: the trim station (825.25 in) is 66.23 in aft of the fin root (759.02).
    Aft of the root the body's shear is the inertia of the masses there and nothing
    else; a force placed at the trim station loaded that length with the tail load."""
    project = _project("atr42_300")
    entry = bl.tail_entry(project)
    assert project.flight_loads.xtc - entry.x == pytest.approx(66.23, abs=0.005)
    for result in bl.build_body_loads(project):
        aft_of_root = [s for s in result.stations if s.x > entry.x and s.source == "mass"]
        assert aft_of_root, result.case
        first = min(aft_of_root, key=lambda s: s.x)
        assert first.sz == pytest.approx(math.fsum(s.fz for s in aft_of_root), rel=1e-9)


# --- the line of action is the trim station ----------------------------------- #
@pytest.mark.parametrize("case_id, printed", [
    ("F-01", -357_241.0), ("F-02", -41_340.0), ("F-03", -734_121.0), ("F-04", 109_163.0)])
def test_concept_heavy_bends_about_the_trim_station(case_id, printed):
    """The figures the review of 0.13.0 measured with the tail load at the trim station,
    610.0 in (lb-in at the rear spar). On the silent fall-back, 560.0 in, the governing
    F-03 was -541,213 (26 % low) and F-04 had the opposite sign."""
    project = _project("concept_heavy")
    result = next(r for r in bl.build_body_loads(project) if r.case_ref.case_id == case_id)
    row = _tail_row(result)
    assert row.x == 610.0 and row.couple == 0.0
    assert _aft_root(result).myy == pytest.approx(printed, abs=0.5)


@pytest.mark.parametrize("name", ["ga6_normal", "baron_58", "atr42_300", "concept_heavy"])
def test_the_aft_root_moment_is_the_masses_and_the_tail_load_on_its_line(name):
    """An independent sum: each aft mass's inertia through its arm to the rear spar,
    its axial couple, and the tail load through the arm from the TRIM station. The
    force and couple at the joint are that load, so the root does not know the joint."""
    project = _project(name)
    for result in bl.build_body_loads(project):
        x_r = result.x_rear
        aft = [s for s in result.stations if s.region == bl.AFT and s.source == "mass"]
        tail = _tail_row(result)
        expected = (math.fsum(s.fz * (s.x - x_r) - s.couple for s in aft)
                    + tail.fz * (project.flight_loads.xtc - x_r))
        assert _aft_root(result).myy == pytest.approx(expected, rel=1e-9, abs=1e-3), (
            name, result.case)


def test_a_blank_trim_station_is_refused_by_name():
    """The envelope refuses first, naming the field; the beam has its own refusal behind it."""
    project = _project("ga6_normal")
    project.flight_loads.xtc = 0.0
    with pytest.raises(MissingInputError, match="xtc"):
        bl.build_body_loads(project)


# --- the delivered file says so ----------------------------------------------- #
def test_the_fuselage_file_states_where_the_tail_load_enters():
    text = ap.applied_load_csv(bl.build_body_loads(_project("atr42_300")),
                               component="fuselage", project=_project("atr42_300"))
    prose = " ".join(ln.lstrip("# ").strip() for ln in text.splitlines() if ln.startswith("#"))
    assert "TAIL LOAD: The balancing tail load acts on the station the trim solves" in prose
    assert "the fin root (T-tail)" in prose and "ASSUMED" not in prose


def test_a_project_with_no_tail_geometry_states_the_assumption():
    project = _project("concept_heavy")
    assert bl.tail_entry(project) == bl.TailEntry(None, bl.ENTRY_TRIM_STATION)
    text = ap.applied_load_csv(bl.build_body_loads(project), component="fuselage",
                               project=project)
    prose = " ".join(ln.lstrip("# ").strip() for ln in text.splitlines() if ln.startswith("#"))
    assert "TAIL LOAD: ASSUMED: this project resolves no tail attachment" in prose


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n", "0"]))

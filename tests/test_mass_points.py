"""Where the wing's and the tail's mass is, and what it resists.

Design note 86 (``docs/25_notes/86_distributed_mass_model_note.md``) step 3, gate
G-86.8: a spread moves no weight and no CG, its inertia is the closed form's, and
the balancing tail load spread beside it (#485) keeps the trim's force and moment.
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from sloads import io
from sloads import mass_points as mp
from sloads.export.lra_mass import lra_mass_fragment
from sloads.mass_distribution import component_of, derive_case_loadings
from sloads.models import MassComponent, MassItem, WingCarriage
from sloads.modules.balance import build_balanced_cases, resultant6
from sloads.modules.balance.applied import TRIM_TAIL_SOURCE, trim_tail_set
from sloads.modules.tail_span import build_tail_span
from sloads.rigid_body import SelfInertia
from sloads.tail_geometry import half_area_centroid, resolve_tail_planform

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
#: Every example with a tail planform.
EXAMPLES = ("atr42_300", "baron_58", "concept_regional_jet", "ga6_normal")
TAILS = ((MassComponent.HTAIL, mp.HTAIL_INERTIA_SOURCE), (MassComponent.VTAIL, mp.VTAIL_INERTIA_SOURCE))


def _load(example):
    return io.load_project(os.path.join(_ROOT, "examples", f"{example}.project.json"))


def _row(project, component):
    return next(it for it in project.weight.items if component_of(it, project) is component)


# --------------------------------------------------------------------------- #
# The tail
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("example", EXAMPLES)
def test_a_tail_row_is_spread_along_its_surface_about_its_own_cg(example):
    p = _load(example)
    spans = build_tail_span(p)
    for component, source in TAILS:
        row = _row(p, component)
        placed = mp.place_rows([row], p)
        assert {m.source for m in placed} == {source}
        got = mp.mass_properties(placed)
        assert got.weight_lb == pytest.approx(row.weight_lb, rel=1e-12)
        assert got.cg == pytest.approx((row.x, 0.0, row.z), abs=1e-9)
        # One mass per load station: the tail's air load and inertia share strips.
        for result in spans.get(component.value, []):
            assert len(placed) == len(result.stations)
        if component is MassComponent.HTAIL and spans.get("htail"):
            assert sorted(m.y for m in placed) == pytest.approx(
                sorted(st.y for st in spans["htail"][0].stations))


def test_a_rectangular_tail_has_the_flat_plates_inertia():
    """The closed form, no code shared: a uniform plate of chord c and semispan b,
    its span sampled at the middle of N strips a side, which reads b^2/3 low by the
    factor 1 - 1/(4 N^2). A tail with no drawn planform is that rectangle."""
    p = _load("ga6_normal")
    p.geometry.surfaces = [s for s in p.geometry.surfaces if s.name not in ("htail", "elevator")]
    planform = resolve_tail_planform(p, "htail")
    assert planform.assumed
    b, n = planform.span, planform.elements
    c = planform.area / (2.0 * b)
    row = _row(p, MassComponent.HTAIL)
    row.ixx = row.iyy = row.izz = 1.0e6          # entered, and dropped: the spread is it
    got = mp.mass_properties(mp.place_rows([row], p)).tensor
    span, chord = b * b / 3.0 * (1.0 - 0.25 / n ** 2), c * c / 12.0
    assert got.ixx == pytest.approx(row.weight_lb * span, rel=1e-9)
    assert got.iyy == pytest.approx(row.weight_lb * chord, rel=1e-9)
    assert got.izz == pytest.approx(row.weight_lb * (span + chord), rel=1e-9)


def test_a_tail_row_off_the_centreline_covers_its_own_side():
    """A left/right pair entered at the half-surface's centroid is the one row's set."""
    p = _load("ga6_normal")
    row = _row(p, MassComponent.HTAIL)
    y = mp.tail_strips(p, MassComponent.HTAIL).s_bar
    pair = [MassItem(f"Tail {side}", 0.5 * row.weight_lb, x=row.x, y=sign * y, z=row.z,
                     component=MassComponent.HTAIL) for side, sign in (("R", 1.0), ("L", -1.0))]
    whole, right = mp.place_rows([row], p), mp.place_rows(pair[:1], p)
    assert {m.side for m in right} == {"R"} and all(m.y > 0.0 for m in right)
    assert mp.mass_properties(right).cg == pytest.approx((row.x, y, row.z))
    assert [(m.x, m.y, m.z, m.weight_lb) for m in mp.place_rows(pair, p)] == \
        [pytest.approx((m.x, m.y, m.z, m.weight_lb)) for m in whole]


def test_a_tail_with_no_planform_stays_a_point_and_every_case_says_so():
    p = _load("concept_heavy")
    row = _row(p, MassComponent.HTAIL)
    mass, = mp.place_rows([row], p)
    assert (mass.x, mass.y, mass.z, mass.source) == (row.x, row.y, row.z, mp.BODY_INERTIA_SOURCE)
    assert mp.unspread_tail_rows(p.weight.items, p) == [
        (row, "on the body: no tail planform is entered")]
    cases = build_balanced_cases(p, [])
    assert cases
    for case in cases:
        assert any(row.name in n and "no tail planform" in n for n in case.notes), case.label
    assert not any("no tail planform" in n for c in build_balanced_cases(_load("ga6_normal"), [])
                   for n in c.notes)


def test_a_rectangular_fin_has_the_flat_plates_inertia_about_its_own_axes():
    """The fin spans z: a uniform plate of height b sampled at N mid-strips has
    b^2/12 (1 - 1/N^2) about x, c^2/12 about z, their sum about y, and no width."""
    p = _load("ga6_normal")
    p.geometry.surfaces = [s for s in p.geometry.surfaces if s.name not in ("vtail", "rudder")]
    planform = resolve_tail_planform(p, "vtail")
    assert planform.assumed
    b, n, c = planform.span, planform.elements, planform.area / planform.span
    row = _row(p, MassComponent.VTAIL)
    placed = mp.place_rows([row], p)
    assert {m.y for m in placed} == {row.y}
    got = mp.mass_properties(placed).tensor
    span, chord = b * b / 12.0 * (1.0 - 1.0 / n ** 2), c * c / 12.0
    assert got.ixx == pytest.approx(row.weight_lb * span, rel=1e-9)
    assert got.izz == pytest.approx(row.weight_lb * chord, rel=1e-9)
    assert got.iyy == pytest.approx(row.weight_lb * (span + chord), rel=1e-9)


def test_a_tail_row_a_hair_off_the_centreline_is_still_the_whole_tail():
    p = _load("baron_58")
    row = _row(p, MassComponent.HTAIL)
    centred = mp.mass_properties(mp.place_rows([row], p))
    row.y = 0.01
    placed = mp.place_rows([row], p)
    assert {m.side for m in placed} == {"R", "L"}
    got = mp.mass_properties(placed)
    assert got.cg == pytest.approx((row.x, 0.01, row.z))
    assert got.tensor.ixx == pytest.approx(centred.tensor.ixx, rel=1e-9)


def test_a_tail_fitting_is_a_point_on_the_tail_and_named():
    """Not the surface: spread about y = 5 it would cross the centreline."""
    p = _load("ga6_normal")
    s_bar = mp.tail_strips(p, MassComponent.HTAIL).s_bar
    for y, weight in ((5.0, 3.0), (-5.0, 3.0), (2.0 * s_bar, 3.0), (0.0, 0.0)):
        fitting = MassItem("Fitting", weight, x=250.0, y=y, z=90.0, ixx=1.0, iyy=2.0, izz=3.0,
                           component=MassComponent.HTAIL)
        mass, = mp.place_rows([fitting], p)
        assert (mass.y, mass.weight_lb, mass.source) == (y, weight, mp.HTAIL_INERTIA_SOURCE)
        assert mass.inertia == SelfInertia(1.0, 2.0, 3.0)
        (named, why), = mp.unspread_tail_rows([fitting], p)
        assert named is fitting and why.startswith("on the tail")


def test_a_fin_fitting_is_a_point_too_and_a_blank_row_is_nothing():
    p = _load("ga6_normal")
    balance = MassItem("Rudder balance", 3.0, x=250.0, z=166.0, component=MassComponent.VTAIL)
    mass, = mp.place_rows([balance], p)
    assert (mass.z, mass.side, mass.source) == (166.0, "C", mp.VTAIL_INERTIA_SOURCE)
    assert [it for it, _ in mp.unspread_tail_rows([balance], p)] == [balance]
    blank = MassItem("Blank", 0.0, component=MassComponent.HTAIL)
    assert mp.place_rows([blank], p) == [] and mp.unspread_tail_rows([blank], p) == []


@pytest.mark.parametrize("example", EXAMPLES)
@pytest.mark.parametrize("elements", (10, 20, 80))
def test_what_is_spread_does_not_depend_on_the_strip_count(example, elements):
    """Every shipped tail row, and a half-tail entered at mid-semispan."""
    p = _load(example)
    for surface in p.geometry.surfaces:
        surface.elements = elements
    row = _row(p, MassComponent.HTAIL)
    half = MassItem("Half", 0.5 * row.weight_lb, x=row.x, z=row.z,
                    y=0.5 * mp.tail_strips(p, MassComponent.HTAIL).span,
                    component=MassComponent.HTAIL)
    assert mp.unspread_tail_rows([*p.weight.items, half], p) == []


# --------------------------------------------------------------------------- #
# The wing
# --------------------------------------------------------------------------- #
def test_the_wing_spreads_pitch_inertia_is_the_entered_rows():
    """G-86.8, the check from outside the rule: ga6's entered wing row says 133,485
    lb-in^2 about its own CG; the strips and their w c^2/12 give 128,900, 3.4 % low.
    Without the chordwise term the same strips give less than half of it."""
    p = _load("ga6_normal")
    row = _row(p, MassComponent.WING)
    placed = mp.place_rows([row], p)
    assert mp.mass_properties(placed).tensor.iyy == pytest.approx(
        row.iyy, rel=0.10)  # band: gate G-86.8, an entered estimate against a uniform chord
    bare = [mp.PlacedMass(m.x, m.y, m.z, m.weight_lb, m.source, m.side, m.name) for m in placed]
    assert mp.mass_properties(bare).tensor.iyy < 0.5 * row.iyy


def test_a_wing_point_keeps_its_entered_inertia_in_the_loads_and_the_deck():
    p = _load("baron_58")
    engines = [it for it in p.weight.items if it.carriage == WingCarriage.POINT and it.ixx]
    assert len(engines) == 2
    for it in engines:
        mass, = mp.place_rows([it], p)
        assert mass.inertia == SelfInertia(it.ixx, it.iyy, it.izz)
        keel = MassItem("Keel", 100.0, x=it.x, z=it.z, ixx=2.0, iyy=4.0, izz=6.0,
                        component=MassComponent.WING, carriage=WingCarriage.POINT)
        assert [m.inertia for m in mp.place_rows([keel], p)] == [SelfInertia(1.0, 2.0, 3.0)] * 2
    at = {(it.x, it.y, it.z) for it in engines}
    turning = [c for c in build_balanced_cases(p, []) if c.q_dot]
    assert turning
    for case in turning:
        relief = [ld for ld in case.loads if ld.source == "closure-self" and (ld.x, ld.y, ld.z) in at]
        assert {(ld.carrier, ld.side) for ld in relief} == \
            {(mp.WING_INERTIA_SOURCE, "R"), (mp.WING_INERTIA_SOURCE, "L")}, case.label
        for ld in relief:
            assert ld.my == pytest.approx(-engines[0].iyy * case.q_dot)


@pytest.mark.parametrize("example", [*EXAMPLES, "uneven_engines"])
def test_a_cases_tensor_is_its_loadings_placed_masses(example):
    """The closure and :func:`mass_properties` read one set, own inertias included,
    even when only one engine of a pair has its inertia entered."""
    p = _load("baron_58" if example == "uneven_engines" else example)
    if example == "uneven_engines":
        engine = next(it for it in p.weight.items
                      if it.carriage == WingCarriage.POINT and it.ixx and it.y > 0.0)
        engine.ixx = engine.iyy = engine.izz = 0.0
    loadings = {ld.name: ld for ld in derive_case_loadings(p)}
    seen = 0
    for case in build_balanced_cases(p, []):
        if case.cg not in loadings or not any(vars(case.closure_inertia).values()):
            continue
        want = mp.mass_properties(mp.place_rows(loadings[case.cg].items, p)).tensor
        for term in ("ixx", "iyy", "izz", "ixz"):
            assert getattr(case.closure_inertia, term) == pytest.approx(
                getattr(want, term), rel=1e-9), (case.label, term)
        seen += 1
    assert seen


# --------------------------------------------------------------------------- #
# The balancing tail load
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("example", EXAMPLES)
def test_the_spread_trim_tail_load_is_the_trims_force_and_moment(example):
    """Total force, pitching moment and no roll; and each half bends its root by
    half the load at the half-surface's centroid of area."""
    p = _load(example)
    lt, xt = -1000.0, p.flight_loads.xtc
    loads = trim_tail_set(p, lt, xt, 0.0)
    assert len(loads) == 2 * resolve_tail_planform(p, "htail").elements
    assert resultant6(loads, (0.0, 0.0, 0.0)) == pytest.approx(
        (0.0, 0.0, lt, 0.0, -xt * lt, 0.0), abs=1e-7)
    root = math.fsum(ld.y * ld.fz for ld in loads if ld.y > 0.0)
    assert root == pytest.approx(0.5 * lt * half_area_centroid(resolve_tail_planform(p, "htail")))


def test_the_trim_tail_load_is_in_every_trimmed_case_once():
    p = _load("ga6_normal")
    seen = 0
    for case in build_balanced_cases(p, []):
        tail = [ld for ld in case.loads if ld.source == TRIM_TAIL_SOURCE]
        if tail:
            seen += 1
            assert {ld.side for ld in tail} == {"R", "L"}, case.label
    assert seen


def test_with_no_planform_the_trim_tail_load_stays_one_force():
    p = _load("concept_heavy")
    load, = trim_tail_set(p, -500.0, 900.0, 40.0)
    assert (load.x, load.y, load.z, load.fz, load.my, load.side) == (900.0, 0.0, 40.0, -500.0, 0.0, "C")


def test_the_deck_header_says_what_is_spread_along_the_tail():
    text = " ".join(ln.lstrip("$ ") for ln in lra_mass_fragment(_load("ga6_normal")).splitlines()
                    if ln.startswith("$"))
    assert "SPREAD along the tail surfaces" in text
    assert "Horiz tail; Vert tail" in text
    assert "NOT carried" not in text


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))

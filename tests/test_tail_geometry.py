"""The empennage planform resolver and its drift guard (plan 09 T1).

The tail carries its geometry **twice**: as the scalar area/span the
oracle-locked modules have always read (SELECT, TAILDIST, BALLOADS), and — from
T1 — optionally as an ``"htail"``/``"vtail"`` planform in ``geometry.surfaces``,
which is what a spanwise strip integrator needs. Two representations of one
surface is exactly the situation that goes quietly wrong, so these tests gate the
three things that keep it from doing so:

1. an entered planform that disagrees with the scalars **fails loudly**, with the
   half/full bookkeeping applied correctly per surface (getting that backwards is
   a factor of two in every strip);
2. where no planform is entered, one is **derived and marked assumed** — never
   silently treated as input;
3. the new schema round-trips and every shipped fixture still loads.
"""

import copy
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from imperial_baseline import EXAMPLES

from sloads import io
from sloads.models import SCHEMA_VERSION, SurfaceInput, TailMassInput
from sloads.tail_geometry import (
    HTAIL,
    PLANFORM_TOLERANCE,
    VTAIL,
    TailPlanform,
    _polyline_mac_and_x25,
    vtail_root,
    h_tail_waterline,
    half_area_centroid,
    resolve_tail_planform,
    validate_tail_planform,
)

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: Which fixtures model which tail surface, pinned so a skip below is a recorded
#: fact rather than a silently vanished check. ``concept_heavy`` carries no tail
#: slice at all — the same gap ``test_export_equilibrium`` already pins.
_TAIL_COVERAGE = {
    "atr42_300.project.json": (True, True),
    "baron_58.project.json": (True, True),
    "concept_heavy.project.json": (False, False),
    "concept_regional_jet.project.json": (True, True),
    "ga6_normal.project.json": (True, True),
}



def _imp(note):
    """A provenance note as Imperial text (it is a ``UnitText`` since #338)."""
    from sloads.units import UnitSystem
    return note.render(UnitSystem.IMPERIAL)


def _imps(notes):
    return [_imp(n) for n in notes]

def _project(example: str):
    return io.load_project(os.path.join(_ROOT, "examples", example))


@pytest.mark.parametrize("example", EXAMPLES)
def test_which_fixtures_model_a_tail_is_pinned(example):
    project = _project(example)
    got = tuple(resolve_tail_planform(project, c) is not None for c in (HTAIL, VTAIL))
    assert got == _TAIL_COVERAGE[example], example


@pytest.mark.parametrize("example", EXAMPLES)
def test_the_derived_planform_reproduces_taildist_average_chord(example):
    """A derived planform's chord **is** TAILDIST's ``CAVE`` — by construction, and
    checked because it is what makes the two tail views describe one surface.

    TAILDIST spreads the load chordwise over ``CAVE = S / span``; the derived
    rectangle uses the same area and the same span, so its constant chord must be
    that number. On ``ga6_normal`` both come to 36.39 in for the h-tail.
    """
    project = _project(example)
    for component, span_attr in ((HTAIL, "htail"), (VTAIL, "vtail")):
        planform = resolve_tail_planform(project, component)
        if planform is None:
            continue
        assert planform.assumed == (example not in _ENTERED_TAILS), (
            f"{example} {component}: the entered-polyline set is pinned")
        if not planform.assumed:
            continue   # the entered fixtures are checked by the test below
        full_span = 2.0 * planform.span if component == HTAIL else planform.span
        want = planform.area / full_span
        for s in (0.0, planform.span / 2.0, planform.span):
            assert planform.chord(s) == pytest.approx(want, rel=1e-12), \
                f"{example} {component} at s={s}"
        assert span_attr in component


#: The fixtures whose empennage is **entered** as polylines.
#:
#: Four of them (backlog Pri 1, the fixture-data pass, 2026-08-17) have taper and
#: sweep estimated from the type's published three-view, with area/span/25 %-MAC
#: station tied to the scalars.
#:
#: ``ga6_normal`` joined them on 2026-08-30 with the **printed** planforms.
#: This comment used to read "``ga6_normal`` stays derived on purpose: Appendix A
#: prints no tail chords, and an invented taper on the oracle fixture would be
#: reported as entered data." The first half is false -- Appendix A prints a
#: WINGGEOM run per surface, and the horizontal tail (p151), elevator (p153),
#: rudder (p149) and flap (p145) each carry their leading- and trailing-edge
#: coordinate tables. The fixture had kept those runs' *outputs* as scalars and
#: dropped their *inputs*. Nothing was invented: every entered polyline
#: reproduces its own printed AREA/SIDE, MAC, YLE(MAC), XLE(MAC) and AR to
#: within 0.084 %.
_ENTERED_TAILS = frozenset({
    "atr42_300.project.json",
    "baron_58.project.json",
    "concept_regional_jet.project.json",
    "ga6_normal.project.json",
})


@pytest.mark.parametrize("example", sorted(_ENTERED_TAILS))
def test_an_entered_fixture_tail_is_tapered_and_sits_on_its_scalar_station(example):
    """The entered polylines describe the *same* surface the scalars do -- and a
    real one: tapered (root chord > tip chord), the strip quadrature's area equal
    to the scalar area to the validator's tolerance, and the polyline's own
    quarter-MAC station on ``xt25``/``xv25`` -- so the deck's strips and the
    balance's tail arm agree on where the load is."""
    project = _project(example)
    for component in (HTAIL, VTAIL):
        planform = resolve_tail_planform(project, component)
        assert planform is not None and not planform.assumed, f"{example} {component}"
        # Sampled inside the surface, not at its extremes. A planform whose
        # edges start at different span stations closes on its root and tip
        # chords, so it comes to a point at both -- ``chord(0)`` is legitimately
        # zero for the GA6 fin, whose lowest vertex is its trailing-edge root.
        inboard, outboard = 0.10 * planform.span, 0.90 * planform.span
        assert planform.chord(inboard) > planform.chord(outboard), (
            f"{example} {component}: expected a tapered surface")
        assert planform.strip_area() == pytest.approx(planform.area, rel=PLANFORM_TOLERANCE)
        surf = project.geometry.by_name(component)
        want = project.tail_loads.xt25 if component == HTAIL else project.vtail_loads.xv25
        mac, x25 = _polyline_mac_and_x25(surf)
        assert x25 == pytest.approx(want, abs=PLANFORM_TOLERANCE * mac), f"{example} {component}"


def test_a_polyline_off_its_scalar_station_is_refused():
    """The third leg of the T-1 validator (backlog Pri 1): a polyline whose
    quarter-MAC point is not at ``xt25`` puts the deck's tail load on a lever arm
    the balance did not use. Area and span can agree while this does not."""
    project = _project("ga6_normal.project.json")
    ti = project.tail_loads
    b = ti.htail_semispan_in
    chord = ti.htail_area_sqft * 144.0 / (2.0 * b)
    x_le = ti.xt25 - 0.25 * chord
    def surf(shift):
        return SurfaceInput(name=HTAIL,
                            leading_edge=[(x_le + shift, 0.0), (x_le + shift, b)],
                            trailing_edge=[(x_le + shift + chord, 0.0), (x_le + shift + chord, b)])
    validate_tail_planform(surf(0.0), HTAIL, ti.htail_area_sqft, b, ti.xt25)
    with pytest.raises(ValueError, match="25 %-MAC station"):
        validate_tail_planform(surf(0.05 * chord), HTAIL, ti.htail_area_sqft, b, ti.xt25)


@pytest.mark.parametrize("example", EXAMPLES)
def test_a_derived_planform_says_so(example):
    """``assumed`` travels with a note, because a derived rectangular tail is a
    first-order stand-in and every consumer has to be able to say so."""
    project = _project(example)
    for component in (HTAIL, VTAIL):
        planform = resolve_tail_planform(project, component)
        if planform is None or not planform.assumed:
            continue
        assert planform.notes and "DERIVED" in _imp(planform.notes[0])


def test_the_rectangle_centroid_is_half_span():
    """``ybar = b/2`` for the derived rectangle — the bending target, and the
    reason a derived planform is conservative.

    A straight-tapered surface has ``ybar = (b/3)(c_r + 2c_t)/(c_r + c_t)``, which
    falls from ``b/2`` (untapered) toward ``b/3`` (pointed tip). The derived
    planform therefore puts the load further **outboard** than a real tapered
    tail, i.e. high in root bending.
    """
    # The *derived* planform is the rectangle under test, so the entered one
    # (printed Appendix A, since 2026-08-30) is removed first.
    project = _drop_surface(_project("ga6_normal.project.json"), HTAIL)
    planform = resolve_tail_planform(project, HTAIL)
    assert planform.assumed
    assert half_area_centroid(planform) == pytest.approx(planform.span / 2.0, rel=1e-9)


def test_a_tapered_planform_centroid_matches_the_closed_form():
    """The integrator reproduces ``(b/3)(c_r + 2c_t)/(c_r + c_t)``.

    Two independent producers of one number: the analytic trapezoid centroid,
    written here by hand, and the strip integration the module actually uses.
    """
    b, c_r, c_t = 60.0, 40.0, 20.0
    surf = SurfaceInput(
        name=HTAIL,
        leading_edge=[(100.0, 0.0), (100.0, b)],
        trailing_edge=[(100.0 + c_r, 0.0), (100.0 + c_t, b)],
        elements=200,
    )
    project = _project("ga6_normal.project.json")
    area_in2 = 2.0 * 0.5 * (c_r + c_t) * b
    project.tail_loads.htail_area_sqft = area_in2 / 144.0
    project.tail_loads.htail_semispan_in = b
    project.tail_loads.xt25 = _polyline_mac_and_x25(surf)[1]   # sit on the scalar station
    _put_surface(project, surf)

    planform = resolve_tail_planform(project, HTAIL)
    assert not planform.assumed
    want = (b / 3.0) * (c_r + 2.0 * c_t) / (c_r + c_t)
    assert half_area_centroid(planform) == pytest.approx(want, rel=1e-4)


# --------------------------------------------------------------------------- #
# The drift guard (T1's stated gate)
# --------------------------------------------------------------------------- #
def _put_surface(project, surf):
    """Install ``surf`` as the project's surface of that name.

    Appending used to be enough: no fixture entered an ``htail`` polyline, so
    ``by_name`` could only find the test's own. ``ga6_normal`` enters one since
    2026-08-30, and an appended duplicate is simply never reached -- the test
    then silently measures the fixture instead of its own surface.
    """
    surfaces = project.geometry.surfaces
    surfaces[:] = [s for s in surfaces if s.name != surf.name]
    surfaces.append(surf)
    return surf


def _drop_surface(project, name):
    """Remove a surface, so the resolver falls back to the derived planform."""
    surfaces = project.geometry.surfaces
    surfaces[:] = [s for s in surfaces if s.name != name]
    return project


def _rect_surface(name, span, chord, x_le=100.0):
    return SurfaceInput(name=name,
                        leading_edge=[(x_le, 0.0), (x_le, span)],
                        trailing_edge=[(x_le + chord, 0.0), (x_le + chord, span)],
                        elements=10)


def test_the_htail_validator_applies_the_half_full_rule():
    """An h-tail polyline is **one side**, so its area doubles before comparison.

    This is the check that catches the factor-of-two: a polyline whose *doubled*
    area matches passes, and one whose raw area matches (i.e. half the airplane's
    real tail) fails.
    """
    span, chord = 73.1, 36.39
    area_sqft = 2.0 * span * chord / 144.0
    validate_tail_planform(_rect_surface(HTAIL, span, chord), HTAIL, area_sqft, span)
    with pytest.raises(ValueError, match="disagrees with its scalar geometry"):
        validate_tail_planform(_rect_surface(HTAIL, span, chord / 2.0),
                               HTAIL, area_sqft, span)


def test_the_vtail_validator_applies_no_factor():
    """The fin is a single surface: polyline area compares to ``vtail_area_sqft``
    directly. Doubling it here would be the same defect mirrored."""
    span, chord = 57.0, 37.49
    area_sqft = span * chord / 144.0
    validate_tail_planform(_rect_surface(VTAIL, span, chord), VTAIL, area_sqft, span)
    with pytest.raises(ValueError, match="disagrees"):
        validate_tail_planform(_rect_surface(VTAIL, span, 2.0 * chord),
                               VTAIL, area_sqft, span)


def test_the_validator_fires_just_outside_the_tolerance():
    """Pinned at the boundary, so the gate is known to be the stated 1 % and not
    whatever the fixtures happen to satisfy."""
    span, chord = 60.0, 30.0
    area_sqft = 2.0 * span * chord / 144.0
    inside = _rect_surface(HTAIL, span, chord * (1.0 + PLANFORM_TOLERANCE * 0.9))
    outside = _rect_surface(HTAIL, span, chord * (1.0 + PLANFORM_TOLERANCE * 1.1))
    validate_tail_planform(inside, HTAIL, area_sqft, span)
    with pytest.raises(ValueError):
        validate_tail_planform(outside, HTAIL, area_sqft, span)


def test_an_entered_planform_wins_and_is_not_assumed():
    project = _project("ga6_normal.project.json")
    ti = project.tail_loads
    span = ti.htail_semispan_in
    chord = ti.htail_area_sqft * 144.0 / (2.0 * span)
    surf = _rect_surface(HTAIL, span, chord, x_le=ti.xt25 - 0.25 * chord)
    surf.elements = 7
    surf.ref_axis_pct = 0.42
    _put_surface(project, surf)

    planform = resolve_tail_planform(project, HTAIL)
    assert not planform.assumed and not planform.notes
    assert planform.elements == 7 and planform.ref_axis_pct == 0.42


def test_an_inconsistent_entered_planform_is_refused_through_the_resolver():
    """The validator is not merely available — it is on the resolution path."""
    project = _project("ga6_normal.project.json")
    _put_surface(project, _rect_surface(HTAIL, 73.1, 10.0))
    with pytest.raises(ValueError, match="disagrees"):
        resolve_tail_planform(project, HTAIL)


def test_an_unknown_component_raises():
    with pytest.raises(ValueError, match="unknown tail component"):
        resolve_tail_planform(_project("ga6_normal.project.json"), "canard")


# --------------------------------------------------------------------------- #
# Schema (T1's other stated gate)
# --------------------------------------------------------------------------- #
def test_tail_mass_round_trips():
    project = _project("ga6_normal.project.json")
    project.tail_mass = [TailMassInput(surface=HTAIL, panel_weight_lb=42.0),
                         TailMassInput(surface=VTAIL, panel_weight_lb=23.0)]
    back = io.project_from_dict(json.loads(json.dumps(io.project_to_dict(project))))
    assert back.tail_mass == project.tail_mass
    assert back.schema_version == SCHEMA_VERSION


def test_a_project_without_tail_mass_writes_no_key():
    """Absent stays absent: a project with no empennage mass round-trips
    byte-identically to a pre-v42 file."""
    project = _project("ga6_normal.project.json")
    assert not project.tail_mass
    assert "tail_mass" not in io.project_to_dict(project)


@pytest.mark.parametrize("example", EXAMPLES)
def test_every_fixture_still_loads_and_round_trips(example):
    """T1's third gate: the schema bump is additive and moves no shipped file."""
    project = _project(example)
    once = io.project_to_dict(project)
    twice = io.project_to_dict(io.project_from_dict(copy.deepcopy(once)))
    assert once == twice, example


# --------------------------------------------------------------------------- #
# The fin root waterline (plan 13 B8a-1, decision L-1)
# --------------------------------------------------------------------------- #
#: Where each fixture's fin root resolves to, and on whose authority. Pinned
#: because the value is the lever arm of a first-order roll load: before B8a-1
#: every fin sat at ``z = 0``, which put ``ga6_normal``'s **below its own CG**
#: and reversed the sign of the roll moment a side load makes.
#:
#: T-8a moved three of them, and backlog Pri 1 moved the same three again by
#: giving the "fuselage-top" branch its body datum. The branch is now
#: ``z_centre(x_vtail) + height(x_vtail)/2`` -- the section-centre line
#: (``derived_geometry.fuselage_centreline``, note 24 R-4; defaulted from the
#: body-drag waterline and marked assumed on all three, since no fixture enters
#: ``z_centre``) plus half the **local** body height at the fin's ``xv25``.
#: The formula it replaced, ``root_waterline_z + fuselage_height/2``, read the
#: WING root as the body centreline (the substitution D-1 refuses), and on
#: these three high-wing types stacked half a body above the real top:
#: the ATR fixture of the day 223.15 -> 191.17, ``dhc8_dash8`` 232.95 -> 203.45,
#: ``cessna_210`` 109.60 -> 100.24. That formula survives only as the
#: no-outline fallback, which is what still places ``ga6_normal`` (no fuselage
#: outline, ``fuselage_height`` 0, so it degrades to the wing root waterline
#: and says so).
#: ``ga6_normal`` **enters** its fin root since backlog Pri 1 (2026-08-17):
#: ``vtail_root_waterline_z = 78.5`` pins the value the fallback had been
#: producing, as a stated one, so that the body outline (and L-7) can land with
#: an attributable digest wave -- note 19 §10.2 (i). Zero movement, by design.
#: The three "fuselage-top" values moved in the fifth significant figure when
#: ``wing_geometry`` went to closed-form integration (2026-08-30): the branch
#: samples the body at the fin's own quarter-MAC station, which the strip sum
#: had been reporting with its discretisation error. ``cessna_210``
#: 100.2354943818504 -> 100.23507134905307, the ATR 191.1672210589451 ->
#: 191.16490643871083, ``dhc8_dash8`` 203.4541778899263 -> 203.45108523980366 --
#: 0.0004 %, 0.0012 % and 0.0015 %, all toward the exact planform. The entered
#: and t-tail branches read no planform and do not move.
#: Every shipped fin now states its own root, because every shipped fin has an
#: entered polyline and the polyline leads the order (2026-09-06, #160). The
#: values are the polylines' own lowest edge point, so the branch that produced
#: them before is recorded here only as the thing they replaced:
#: ``cessna_210`` 100.23507134905307 -> 100.2, the ATR 191.16490643871083
#: -> 191.2 and ``dhc8_dash8`` 203.45108523980366 -> 203.5 were "fuselage-top"
#: derivations sampled at the fin's quarter-MAC station, and the four fixtures'
#: polylines were rebased onto them in the same change (they had been entered
#: root-relative, so the figure drew each fin on the airplane centreline while
#: the load path placed it on the body -- the two halves of #160). The rounding
#: to 0.1 in is what an entered waterline is measured to; it moves each fin root
#: by <= 0.05 in. ``concept_regional_jet`` 87.0 was the T-tail relation and is
#: unchanged to the digit -- its polyline was rebased onto it exactly.
#:
#: ``ga6_normal`` is the one that moves: 78.5 -> 111.5, and it is not a
#: re-derivation but the removal of a wrong number. 78.5 was ga6's *wing* root
#: waterline, entered on 2026-08-17 as note 19 §10.2 step (i) -- "a zero-movement
#: change that pins today's assumed value as a stated one" so that step (ii)'s
#: body outline would have an attributable digest wave. Step (ii) shipped in the
#: same pass and could never take effect: ``explicit`` led the order, so the pin
#: shadowed both the outline it was scaffolding for (98.44) and the fin's own
#: entered edges (111.5), while reporting itself ``assumed=False``. The pin is
#: cleared and the fin's own geometry answers.
_FIN_ROOT = {
    "ga6_normal.project.json": (111.5, "geometry"),
    "concept_regional_jet.project.json": (87.0, "geometry"),
    "atr42_300.project.json": (160.94, "geometry"),   # sconfig's fuselage top (#403)
}


@pytest.mark.parametrize("example", sorted(_FIN_ROOT))
def test_the_fin_root_waterline_is_pinned_per_fixture(example):
    want_z, want_basis = _FIN_ROOT[example]
    planform = resolve_tail_planform(_project(example), VTAIL)
    assert planform is not None
    assert planform.root_z == pytest.approx(want_z, rel=1e-9)
    assert planform.root_z_basis == want_basis
    assert planform.root_z_assumed is False, example


@pytest.mark.parametrize("example", sorted(_FIN_ROOT))
def test_no_fixture_places_its_fin_twice(example):
    """**The #160 drift guard.** One fin, one placement, on every shipped project.

    A ``vtail_root_waterline_z`` beside an entered polyline is a second spelling
    of one measurement. The resolver states the disagreement rather than raising
    (a shipped input field has to stay typable), so nothing but this gate stops a
    fixture from carrying the pair that put ga6's fin 33 in below its own tail for
    20 days.
    """
    project = _project(example)
    root = vtail_root(project)
    assert root.basis == "geometry" and not root.assumed, example
    assert not _imp(root.note), f"{example}: {_imp(root.note)}"


@pytest.mark.parametrize("example", sorted(_FIN_ROOT))
def test_no_fixture_doubles_its_fin(example):
    """**The other #160 drift guard**, and it checks the effect, not the flag.

    ``SurfaceInput.symmetric`` is load-bearing on a vertical tail twice over:
    ``wing_geometry.surface_properties`` reads it for the area/span/AR
    bookkeeping, and ``airloads.resolve_aero_surfaces`` reads it as the predicate
    for "is this a lifting surface AIRLOADS analyses". Five shipped fins said
    ``true`` until 2026-09-06 and were each reported at twice their own area and
    span (``baron_58`` 48.58 ft^2 against an entered 24.30) *and* issued a Schrenk
    symmetric spanwise lift distribution a fin does not have.

    Asserting the reported geometry against the entered scalars rather than
    asserting ``symmetric is False`` is the point: it is the same gate the day
    someone reaches the same wrong number by a different route.
    """
    from sloads.modules.airloads import resolve_aero_surfaces
    from sloads.modules.wing_geometry import surface_properties

    project = _project(example)
    surf = project.geometry.by_name(VTAIL)
    reported = {v.key: v.value for v in surface_properties(surf).values}
    scalars = project.vtail_loads
    assert reported["total_area"] / 144.0 == pytest.approx(
        scalars.vtail_area_sqft, rel=PLANFORM_TOLERANCE), example
    assert reported["span"] == pytest.approx(
        scalars.vtail_span_in, rel=PLANFORM_TOLERANCE), example
    assert not any(a.name == VTAIL for a in resolve_aero_surfaces(project)), (
        f"{example}: the fin is being analysed as a lifting surface")


def test_the_fin_polyline_leads_the_explicit_scalar_and_says_what_it_ignored():
    """The polyline is the airplane's own statement of where its fin is.

    Ranked above ``explicit`` because the two are not the blank-derives /
    typed-overrides pair of note 36 OV-1: they are two spellings of one
    measurement. A disagreeing scalar is not silently dropped -- being dropped
    silently is exactly what happened to ga6's real geometry.
    """
    project = _project("ga6_normal.project.json")
    project.vtail_loads.vtail_root_waterline_z = 101.5
    root = vtail_root(project)
    assert root.z == pytest.approx(111.5)          # the polyline's own root
    assert not root.assumed and root.basis == "geometry"
    assert "101.5" in _imp(root.note) and "NOT USED" in _imp(root.note)
    # Within tolerance it is the same measurement twice, and says nothing.
    project.vtail_loads.vtail_root_waterline_z = 111.4
    assert not vtail_root(project).note


def test_an_entered_fin_root_wins_and_is_not_assumed():
    """The explicit input still leads every *derivation* (L-1).

    It is second in the order now, not first, so this exercises it where it is
    the only stated placement: a project whose fin has no entered polyline.
    """
    project = _project("ga6_normal.project.json")
    project.geometry.surfaces = [s for s in project.geometry.surfaces
                                 if s.name != VTAIL]
    project.vtail_loads.vtail_root_waterline_z = 101.5
    planform = resolve_tail_planform(project, VTAIL)
    assert planform.root_z == pytest.approx(101.5)
    assert not planform.root_z_assumed and planform.root_z_basis == "entered"
    assert not any("ASSUMED" in n for n in _imps(planform.notes))


def test_the_t_tail_branch_puts_the_fin_tip_at_the_horizontal_tail():
    """The T-tail relation is the inverse of the three-view's own default, which
    places a T-tail's horizontal surface at the fin tip. Solving it for the root
    is what keeps the two surfaces in contact when ``h_tail_z`` is entered rather
    than defaulted — the fuselage-top formula leaves them 18 in apart on the RJ."""
    from sloads.derived_geometry import fuselage_summary

    project = _project("concept_regional_jet.project.json")
    layout = project.geometry.parametric
    planform = resolve_tail_planform(project, VTAIL)
    vtail_tip = planform.root_z + planform.span
    assert vtail_tip == pytest.approx(layout.root_waterline_z + layout.h_tail_z)
    # The old fuselage-top formula, from the outline's maximum height (the
    # summary scalar it read until design note 69 D-69.3).
    fuselage_top = layout.root_waterline_z + fuselage_summary(project.geometry.fuselage)[2] / 2.0
    assert fuselage_top - planform.root_z == pytest.approx(18.0)


def test_the_outline_branch_states_its_datum_and_a_pointed_cone_falls_through():
    """Backlog Pri 1: the fuselage-top branch is ``z_centre(xv25) + height(xv25)/2``
    from the fuselage outline, and its note carries both the formula and the
    defaulted-centreline provenance. Where the outline pinches to nothing at the
    fin station (a pointed tail cone states no top to sit on) the branch declines
    and the layout fallback answers -- naming the wing-root substitution it makes.

    The fin's entered polyline is removed first: since 2026-09-06 it leads the
    order, so a fixture that has one never reaches a derivation branch at all --
    which is the point of that ordering and the reason these branches are now
    exercised on a fin that states nothing."""
    project = _project("atr42_300.project.json")
    project.geometry.surfaces = [s for s in project.geometry.surfaces
                                 if s.name != VTAIL]
    project.geometry.parametric.h_tail_z = 0.0   # entered since #260; the T-tail branch would fire first
    planform = resolve_tail_planform(project, VTAIL)
    note = next(n for n in _imps(planform.notes) if "local fuselage top" in n)
    # The outline enters its centre line since note 69 D-69.11, so the note
    # carries the formula and no defaulted-centreline provenance...
    assert "z_centre" in note and "ASSUMED" in note and "fuselage centre line" not in note
    # ...and blanking it brings that provenance back into the same note.
    for section in project.geometry.fuselage.sections:
        section.z_centre = None
    planform = resolve_tail_planform(project, VTAIL)
    note = next(n for n in _imps(planform.notes) if "local fuselage top" in n)
    assert "z_centre" in note and "fuselage centre line ASSUMED" in note

    # Pinch the outline: zero height everywhere aft of the nose section. With
    # no body top to sit on the wing root alone stands in (design note 69
    # D-69.3 removed the half-height the fallback used to add).
    for section in project.geometry.fuselage.sections[1:]:
        section.height = 0.0
    fallback = resolve_tail_planform(project, VTAIL)
    layout = project.geometry.parametric
    assert fallback.root_z == pytest.approx(layout.root_waterline_z)
    assert any("WING root stands in" in n for n in _imps(fallback.notes))


def test_a_fin_with_no_placement_at_all_says_so_loudly():
    """The floor of the resolution order. Silent zero is the defect B8a-1 fixed,
    so the zero that remains possible has to announce itself."""
    project = _project("ga6_normal.project.json")
    project.geometry.surfaces = [s for s in project.geometry.surfaces
                                 if s.name != VTAIL]   # the fin's own statement
    project.vtail_loads.vtail_root_waterline_z = 0.0   # ...the scalar spelling
    project.geometry.fuselage = None                    # ...and its Pri 1 outline
    project.geometry.parametric.root_waterline_z = 0.0
    project.geometry.parametric.fuselage_height = 0.0
    planform = resolve_tail_planform(project, VTAIL)
    assert planform.root_z == 0.0 and planform.root_z_basis == "none"
    assert any("wrong in sign" in n for n in _imps(planform.notes))


@pytest.mark.parametrize("example", sorted(_FIN_ROOT))
def test_the_three_view_and_the_load_path_place_one_fin_once(example):
    """The drift guard for the new single-source owner (CONVENTIONS.md §7).

    ``configuration.tail_planform`` draws the fin and ``tail_span`` loads it. They
    read the same function now; this fails the day one of them grows its own copy
    of the formula.
    """
    from sloads.modules.configuration import tail_planform

    project = _project(example)
    panels = tail_planform(project.geometry.parametric, project.geometry.empennage,
                           project)
    sketch_root = min(z for _, z in panels["v_tail"]["side"])
    assert sketch_root == pytest.approx(
        resolve_tail_planform(project, VTAIL).root_z, rel=1e-9)


def test_the_htail_waterline_owner_reads_the_entered_offset():
    """#236: an entered ``h_tail_z`` places the h-tail, marked entered.

    The GA-6's h-tail sits at WL 111 (its own mass item); before the owner the
    load stations and Appendix D printed the wing root's 78.5 as an airplane
    coordinate, 32.5 in low.
    """
    resolved = h_tail_waterline(_project("ga6_normal.project.json"))
    assert resolved.z == pytest.approx(111.0)
    assert resolved.basis == "entered" and resolved.assumed is False


@pytest.mark.parametrize("example, z", [("concept_heavy.project.json", 90.0)])
def test_the_htail_waterline_owner_reads_the_mass_items(example, z):
    """D-54.4: no ``h_tail_z`` -> the h-tail mass items' weight-weighted z.

    An entered statement of where the surface's mass sits beats the wing-root
    placeholder that preceded it -- the concept heavy sat 10 in high at 100.0
    (the retired ``cessna_210`` was the other pinned move, 14 in low at 86.0;
    #264). ASSUMED and stated, because a mass station is not a surface
    definition. The one remaining conventional no-``h_tail_z`` fixture pinned
    (the note 54 gate-3 moves).
    """
    resolved = h_tail_waterline(_project(example))
    assert resolved.z == pytest.approx(z)
    assert resolved.assumed is True and resolved.basis == "mass-item"
    assert "ASSUMED" in _imp(resolved.note) and "h_tail_z" in _imp(resolved.note)


def test_the_htail_waterline_owner_assumes_the_wing_root_plane_last():
    """No ``h_tail_z`` *and* no h-tail mass item -> the wing-root plane,
    ASSUMED and stated -- now the last resort (D-54.4), never outranking an
    entered statement of the surface's height."""
    from sloads.models import MassComponent

    project = copy.deepcopy(_project("concept_heavy.project.json"))
    project.weight.items = [it for it in project.weight.items
                            if it.component is not MassComponent.HTAIL]
    resolved = h_tail_waterline(project)
    assert resolved.z == pytest.approx(100.0)
    assert resolved.assumed is True and resolved.basis == "wing-root"
    assert "ASSUMED" in _imp(resolved.note) and "h_tail_z" in _imp(resolved.note)


def test_the_htail_waterline_owner_puts_a_t_tail_on_the_fin_tip():
    project = _project("atr42_300.project.json")
    resolved = h_tail_waterline(project)
    fin = resolve_tail_planform(project, VTAIL)
    assert resolved.z == pytest.approx(fin.root_z + fin.span)
    assert resolved.basis == "fin-tip"


def test_a_t_tail_h_tail_z_that_contradicts_the_fin_is_named_not_used():
    """The two-spellings rule (D-54.4, gate 6 -- the #260 E5 pattern loud).

    A declared T-tail sits on its fin; an entered ``h_tail_z`` spelling a
    different waterline is not silently outranked by branch order -- the fin
    tip wins and the note names the entered value NOT USED.
    """
    project = copy.deepcopy(_project("atr42_300.project.json"))
    project.geometry.parametric.h_tail_z = 60.0   # implies 230.0 vs fin tip 328.85
    resolved = h_tail_waterline(project)
    assert resolved.z == pytest.approx(328.85)
    assert resolved.basis == "fin-tip"
    assert "NOT USED" in _imp(resolved.note) and "h_tail_z" in _imp(resolved.note)


def test_a_t_tail_h_tail_z_that_agrees_with_the_fin_raises_no_flag():
    """The RJ enters ``h_tail_z`` = 180.0, which implies exactly its fin tip:
    two spellings of one fact in agreement carry no NOT-USED note."""
    resolved = h_tail_waterline(_project("concept_regional_jet.project.json"))
    assert resolved.z == pytest.approx(225.0)
    assert resolved.basis == "fin-tip"
    assert "NOT USED" not in _imp(resolved.note)


@pytest.mark.parametrize("example", ["ga6_normal.project.json",
                                     "baron_58.project.json"])
def test_the_three_view_and_the_load_path_place_one_htail_once(example):
    """The #236 drift guard, the h-tail twin of the fin's above.

    ``configuration.tail_planform`` draws the horizontal tail and ``tail_span``
    loads it; on a conventional tail with an entered offset both must resolve
    ``root_waterline_z + h_tail_z``. This fails the day one of them grows its
    own copy of the formula.
    """
    from sloads.modules.configuration import tail_planform

    project = _project(example)
    panels = tail_planform(project.geometry.parametric,
                           project.geometry.empennage, project)
    sketch_z = panels["h_tail"]["side"][0][1]
    assert sketch_z == pytest.approx(h_tail_waterline(project).z, rel=1e-9)


# --------------------------------------------------------------------------- #
# The surface-plane owner (#220, design note 54 D-54.2)
# --------------------------------------------------------------------------- #

def test_the_plane_a_surface_spans_has_one_owner():
    """Butt-line surfaces span y; the fin and its rudder span z (waterlines)."""
    from sloads.tail_geometry import SurfacePlane, surface_plane

    for name in ("wing", "htail", "aileron", "flap", "elevator"):
        assert surface_plane(name) is SurfacePlane.BUTT_LINE, name
    for name in ("vtail", "rudder"):
        assert surface_plane(name) is SurfacePlane.WATERLINE, name


def test_the_local_to_airplane_maps_follow_the_plane_owner():
    """The four coordinate maps ask the owner, not their own name test.

    ``"rudder"`` is the probe: no caller passes it today, but it *is* a
    waterline-span surface, and before D-54.2 each map's private
    ``== "vtail"`` test would have routed it as a horizontal surface -- a side
    load emitted as lift. The owner answers once for every waterline-span
    name.
    """
    from sloads.export.coordinates import (
        tail_axial_to_airplane,
        tail_force_to_airplane,
        tail_station_to_airplane,
        tail_torsion_to_airplane,
    )

    assert tail_station_to_airplane(10.0, 5.0, "rudder", root_z=100.0) == (10.0, 0.0, 105.0)
    assert tail_force_to_airplane(3.0, "rudder") == (0.0, 3.0, 0.0)
    assert tail_axial_to_airplane(2.0, "rudder") == (0.0, 0.0, 2.0)
    assert tail_torsion_to_airplane(4.0, "rudder") == (0.0, 0.0, -4.0)
    # And the butt-line side, unchanged:
    assert tail_force_to_airplane(3.0, "elevator") == (0.0, 0.0, 3.0)


def test_the_reports_declared_frames_agree_with_the_plane_owner():
    """Drift guard (rule 3): declared frame/axis data reads back to the owner.

    The oracle report carries the plane twice as declared data -- the planform
    figures' ``frame`` and the tail sections' ``span_axis`` noun. Both are
    asserted against ``surface_plane`` so a surface added or reclassified in
    one place cannot quietly disagree with the others.
    """
    from sloads.report.oracle_sections import _PLANFORM_FIGURES, _TAIL_SURFACES
    from sloads.tail_geometry import SurfacePlane, surface_plane

    frame_of = {SurfacePlane.BUTT_LINE: "butt", SurfacePlane.WATERLINE: "water"}
    for _key, parent, _title, controls, frame in _PLANFORM_FIGURES:
        assert frame == frame_of[surface_plane(parent)], parent
        for control in controls:
            assert frame == frame_of[surface_plane(control)], control
    for component, names in _TAIL_SURFACES.items():
        assert names["span_axis"] == surface_plane(component).value, component


# --------------------------------------------------------------------------- #
# The raked-root ruling (#219, design note 54 D-54.3)
# --------------------------------------------------------------------------- #

def test_the_ga6_fin_axis_runs_straight_through_the_raked_root():
    """Gate 5: no slope discontinuity where the closure chord takes over.

    The GA6 fin's edges are each one straight segment, so its loads reference
    axis is one straight line -- root to tip, through the 5.5 in at the root
    and the 1.7 in at the tip where only one edge exists. Before D-54.3 the
    axis was re-evaluated pointwise on the collapsing closure chord and swung
    from station 259.4 to the trailing-edge root point at 292.9 over the last
    5.5 in of span (Figure 24's kink).
    """
    project = io.load_project(os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "examples", "ga6_normal.project.json"))
    planform = resolve_tail_planform(project, VTAIL)
    n = 57
    stations = [planform.span * j / n for j in range(n + 1)]
    axis = [planform.x_at(s, planform.ref_axis_pct) for s in stations]
    slopes = [(x1 - x0) / (s1 - s0)
              for (x0, s0), (x1, s1) in zip(zip(axis, stations),
                                            zip(axis[1:], stations[1:]))]
    for slope in slopes[1:]:
        assert slope == pytest.approx(slopes[0], abs=1e-9)
    # And the chord itself keeps the closed-polygon clamp -- the 8 % area
    # over-read D-54.3 deliberately preserves the fix for:
    assert planform.chord(0.0) == pytest.approx(0.0, abs=1e-9)


def test_a_matching_edge_planform_is_untouched_by_the_raked_root_ruling():
    """Square-root fins byte-unchanged (D-54.3): where both edges cover the
    same span, the edge evaluation and the closure evaluation are the same
    number at every station and every chord fraction."""
    from sloads.modules.wing_geometry import planform_boundary

    planform = TailPlanform(
        component=VTAIL,
        le=[(200.0, 0.0), (230.0, 60.0)],
        te=[(260.0, 0.0), (250.0, 60.0)],
        span=60.0, area=3000.0, ref_axis_pct=0.4)
    left, right, _lo, _hi, _breaks = planform_boundary(planform.le, planform.te)
    for j in range(13):
        s = 60.0 * j / 12
        closure = left(s) + 0.4 * (right(s) - left(s))
        assert planform.x_at(s, 0.4) == pytest.approx(closure, rel=1e-12)


def test_below_range_interpolation_extrapolates_the_nearest_segment():
    """``interp_x`` extrapolates the segment its docstring always promised.

    On a polyline with more than one segment, a below-range query used to be
    answered with the *last* segment's slope -- the wrong end of the surface.
    Only reachable through the raked-root evaluation (#219), where the query
    below the first point is the whole point.
    """
    from sloads.modules.wing_geometry import interp_x

    kinked = [(0.0, 0.0), (10.0, 10.0), (10.0, 20.0)]  # slope 1 then vertical
    assert interp_x(kinked, -5.0) == pytest.approx(-5.0)   # first segment
    assert interp_x(kinked, 25.0) == pytest.approx(10.0)   # last segment


# --------------------------------------------------------------------------- #
# One surface, one name (#223, CONVENTIONS.md §7.2: "fin" is retired)
# --------------------------------------------------------------------------- #
#: The two serialized names the sweep deliberately kept: JSON schema fields on
#: the shipped condition record (``io.py`` reads them by key), so renaming them
#: is a schema change, not a spelling fix. Nothing else may join this set.
_SERIALIZED_FIN_NAMES = {"cy_beta_fin", "cn_beta_fin"}


def test_no_fin_identifier_survives_or_returns():
    """The vertical tail has one code name, ``vtail`` (owner ruling 2026-09-06).

    Before #223 the *data* was spelled ``vtail_*`` while the owners that place
    and load the surface were spelled ``fin_*`` (``fin_root``,
    ``fin_root_waterline``, ``FinRoot``) -- one thing under two names in the
    same call chain. This walks every production identifier (names, arguments,
    attributes, function and class names -- strings and comments exempt, so
    prose may still say "fin") and fails on any whose name-parts contain the
    token; the allowlist is the serialized boundary above, closed.
    """
    import ast
    import re

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    offenders = []
    for tree_dir in ("sloads", "app", "app_shell", "oracle_app", "scripts"):
        for dirpath, _dirs, files in os.walk(os.path.join(root, tree_dir)):
            for fname in files:
                if not fname.endswith(".py"):
                    continue
                path = os.path.join(dirpath, fname)
                with open(path, encoding="utf-8") as fh:
                    tree = ast.parse(fh.read())
                for node in ast.walk(tree):
                    for attr in ("id", "name", "attr", "arg"):
                        value = getattr(node, attr, None)
                        if not isinstance(value, str):
                            continue
                        if value in _SERIALIZED_FIN_NAMES:
                            continue
                        parts = re.split(r"_+|(?<=[a-z])(?=[A-Z])", value)
                        if any(p.lower() in ("fin", "fins") for p in parts if p):
                            offenders.append(
                                f"{os.path.relpath(path, root)}: {value}")
    assert not offenders, (
        "identifiers spelling the vertical tail 'fin' (retired, #223): "
        + ", ".join(sorted(set(offenders))))


# --------------------------------------------------------------------------- #
# The boundary-line model (#25 step 2, design note 54 D-54.1/D-54.8)
# --------------------------------------------------------------------------- #
#: ``ga6_normal``'s elevator and rudder trailing edges as Appendix A prints
#: them (elevator p153, rudder p149) -- the polylines the v65 re-stamp REMOVED
#: from the fixture, pinned here so the derivation below is checked against
#: the printed truth and not against itself. The elevator's TE is the h-tail's
#: byte-for-byte; the rudder's is the fin TE plus its own tip closure at
#: ``(282.0, 168.0)``, which is the rudder LE polyline's top endpoint.
_GA6_PRINTED_ELEVATOR_TE = [
    (284, 0), (284, 1.445), (292.567, 6.2), (290.662, 33.2), (288.657, 33.201),
    (286.3, 66.6), (284.7, 69.7), (279.8, 71.9), (274, 72.7), (268.1, 73.1),
]
_GA6_PRINTED_RUDDER_TE = [(292.917, 111.5), (302.0, 166.794), (282.0, 168.0)]


def test_a_tail_control_te_derives_byte_identical_to_the_printed_one():
    """D-54.1's central identity: the control's TE **is** the parent's.

    ``ga6_normal`` no longer enters the elevator/rudder trailing edges -- one
    physical line was entered twice (#25's opening sentence) -- and the
    derivation must reproduce Appendix A's own printed coordinate tables
    exactly: the elevator over the full h-tail TE (the spans coincide), the
    rudder over the full fin TE with the end-closure to its own LE tip, which
    reaches 1.2 in above the fin. Byte-identity is what makes the re-stamp a
    pure de-duplication -- the Imperial digests are unchanged across it.
    """
    from sloads.tail_geometry import resolved_control_surface

    geometry = _project("ga6_normal.project.json").geometry
    assert geometry.by_name("elevator").trailing_edge == []
    assert geometry.by_name("rudder").trailing_edge == []
    elevator = resolved_control_surface(geometry, "elevator")
    rudder = resolved_control_surface(geometry, "rudder")
    assert elevator.trailing_edge == [tuple(p) for p in _GA6_PRINTED_ELEVATOR_TE]
    assert rudder.trailing_edge == [tuple(p) for p in _GA6_PRINTED_RUDDER_TE]
    # ...and the h-tail identity, stated as such: the derived elevator TE is
    # the parent's polyline verbatim, not merely close to it.
    assert elevator.trailing_edge == [
        tuple(p) for p in geometry.by_name("htail").trailing_edge]


def test_the_aileron_end_closure_is_why_an_entered_control_te_survives():
    """The stated limit of the derivation, with #25's own number.

    The GA6 aileron's root closure meets the wing TE at BL 110.401, not at its
    own root BL 109 -- so clipping the parent TE to the LE's span misses the
    closure triangle and mis-reads the area by ~1 % ("+1.00 % on the GA6
    aileron", the #25 row). That is why an entered control TE remains legal:
    where the true closure departs from the construction, the TE stays typed
    -- and the copies-agree guard then holds every non-closure point of it on
    the parent's line instead (the aileron's pass exactly).
    """
    from sloads.modules.wing_geometry import surface_properties
    from sloads.tail_geometry import (
        derived_control_trailing_edge,
        validate_control_trailing_edge,
    )

    geometry = _project("ga6_normal.project.json").geometry
    wing, aileron = geometry.by_name("wing"), geometry.by_name("aileron")
    validate_control_trailing_edge(wing, aileron)   # the entered TE lies on it

    def area(surf):
        return next(v.value for v in surface_properties(surf).values
                    if v.key == "area_per_side")

    from dataclasses import replace
    entered = area(aileron)
    clipped = area(replace(aileron, trailing_edge=derived_control_trailing_edge(
        wing, aileron)))
    assert (clipped - entered) / entered == pytest.approx(0.0100, abs=5e-5)


def test_an_entered_tail_control_te_off_the_parent_is_refused():
    """The copies-agree guard, hard on the tail groups (D-54.1): a control TE
    entered off its parent's line is one boundary described twice, differently
    -- exactly what #25 was filed on -- and is refused by name, not averaged.
    The wing controls are exempt until the #260/D-54.6 fixture wave takes their
    geometry: the data reason closed at #216, which reconciled the two estimated
    aileron polylines that were adrift, and every shipped wing control passes
    this check now -- the furthest sits 0.04 in off, against 9.4 in before."""
    from dataclasses import replace

    from sloads.tail_geometry import resolved_control_surface

    project = _project("ga6_normal.project.json")
    geometry = project.geometry
    htail = geometry.by_name("htail")
    bad_te = [(x + 2.0, s) for x, s in htail.trailing_edge]
    surfaces = [replace(s, trailing_edge=bad_te) if s.name == "elevator" else s
                for s in geometry.surfaces]
    geometry = replace(geometry, surfaces=surfaces)
    with pytest.raises(ValueError, match="trailing edge disagrees with its parent"):
        resolved_control_surface(geometry, "elevator")


def test_the_hinge_line_splits_the_control_area_exactly():
    """``control_hinge_areas`` against closed-form truth: a rectangular
    control of chord 10 with its hinge at 30 % chord splits 3:7, and the two
    halves sum to the whole -- the split and the total are integrated by the
    same owner, so they cannot drift apart."""
    from sloads.tail_geometry import control_hinge_areas

    control = SurfaceInput(
        name="elevator",
        leading_edge=[(100.0, 0.0), (100.0, 50.0)],
        trailing_edge=[(110.0, 0.0), (110.0, 50.0)],
        hinge_line=[(103.0, 0.0), (103.0, 50.0)],
    )
    fwd, aft = control_hinge_areas(control)
    assert fwd == pytest.approx(3.0 * 50.0, rel=1e-9)
    assert aft == pytest.approx(7.0 * 50.0, rel=1e-9)


def test_a_hinge_line_that_leaves_the_control_is_refused():
    """A hinge forward of the LE (or aft of the TE) is not a split, and a
    hinge line that does not span the control would be closed by invented
    chords -- both are refused by name (D-54.1), never clamped quietly."""
    from dataclasses import replace

    from sloads.tail_geometry import control_hinge_areas

    control = SurfaceInput(
        name="elevator",
        leading_edge=[(100.0, 0.0), (100.0, 50.0)],
        trailing_edge=[(110.0, 0.0), (110.0, 50.0)],
        hinge_line=[(95.0, 0.0), (95.0, 50.0)],
    )
    with pytest.raises(ValueError, match="leaves the control chord"):
        control_hinge_areas(control)
    short = replace(control, hinge_line=[(103.0, 0.0), (103.0, 20.0)])
    with pytest.raises(ValueError, match="must cover the control's span"):
        control_hinge_areas(short)


def test_the_boundary_model_predicts_the_printed_appendix_a_figures():
    """Note 54 gate 7: the derived scalars are **predictions** of Appendix A.

    Every ``[D]``-marked scalar the GA6 boundary lines can supply must land on
    the printed figure the fixture types -- the "General input for calculation
    of horiz tail loads" / "Input for vertical tail" tables of the 6-place
    report, whose surfaces Appendix A also prints as WINGGEOM runs (horizontal
    tail p151, elevator p153, rudder p149; the fin from the printed planform
    drawing, entered 2026-08-30) -- within the oracle band, ±0.1 %. This is
    what turns those figures from transcriptions into checked predictions: a
    boundary line that drifts off its printed surface moves a derived scalar
    off its printed value and fails here.
    """
    from sloads.tail_geometry import boundary_derived_scalars

    project = _project("ga6_normal.project.json")
    derived = {**boundary_derived_scalars(project, HTAIL),
               **boundary_derived_scalars(project, VTAIL)}
    printed = {
        # Appendix A "General input for calculation of horiz tail loads";
        # the surfaces' printed WINGGEOM runs: h-tail p151, elevator p153.
        "htail_area_sqft": 36.944,
        "htail_semispan_in": 73.1,
        "aspect_ratio_htail": 4.017,
        "xt25": 261.027,
        "xt50": 270.357,
        "elevator_area_sqft": 16.403,
        # Appendix A "Input for vertical tail"; the rudder's run is p149.
        "vtail_area_sqft": 14.84,
        "vtail_span_in": 57.0,
        "vtail_mac_in": 40.404,
        "aspect_ratio_vtail": 1.52,
        "xv25": 266.83,
        "rudder_area_sqft": 5.236,
    }
    for field_name, want in printed.items():
        assert derived[field_name] == pytest.approx(want, rel=1e-3), field_name


def test_blank_tail_scalars_derive_from_the_boundary_lines():
    """The note 36 OV-1 contract over the whole seam: blank the entire
    ``[D]``-marked membership of both tail blocks on ``ga6_normal`` and every
    field resolves from the boundary lines to the value the fixture typed
    (within the 0.1 % prediction band) -- including a hinge-split pair once a
    hinge line is entered -- and the planform resolver still models both
    surfaces from polylines alone, not as an assumed rectangle."""
    from dataclasses import replace

    from sloads.models.inputs import HTAIL_BOUNDARY_DERIVED, VTAIL_BOUNDARY_DERIVED
    from sloads.modules.select import effective_tail_inputs, effective_vtail_inputs

    project = copy.deepcopy(_project("ga6_normal.project.json"))
    ht, vt = project.geometry.empennage.htail, project.geometry.empennage.vtail
    reference = {**{f: getattr(ht, f) for f in HTAIL_BOUNDARY_DERIVED},
                 **{f: getattr(vt, f) for f in VTAIL_BOUNDARY_DERIVED}}
    for f in HTAIL_BOUNDARY_DERIVED:
        setattr(ht, f, 0.0)
    for f in VTAIL_BOUNDARY_DERIVED:
        setattr(vt, f, 0.0)
    # A hinge line for the elevator so the fwd/aft halves have a boundary to
    # derive from: at the printed split, SEFWDHL/SE = 1.639/16.403 ~ 10 % of
    # the control's chord ahead of the hinge... the constructed line here is a
    # placement fixture, not printed data, so the halves are asserted for
    # consistency (they sum to the elevator's own area), not against print.
    elevator = project.geometry.by_name("elevator")
    hinge = [(x + 2.0, s) for x, s in elevator.leading_edge]
    project.geometry = replace(
        project.geometry,
        surfaces=[replace(s, hinge_line=hinge) if s.name == "elevator" else s
                  for s in project.geometry.surfaces])
    eff_ht = effective_tail_inputs(project)
    eff_vt = effective_vtail_inputs(project)
    # The hinge halves are excluded from the printed comparison: the hinge
    # line above is a constructed placement, not Appendix A's (which prints
    # the areas, not the axis), so they are asserted for internal consistency
    # below rather than against the typed values.
    for f in set(HTAIL_BOUNDARY_DERIVED) - {"elevator_fwd_hinge_sqft",
                                            "elevator_aft_hinge_sqft"}:
        assert getattr(eff_ht, f) == pytest.approx(reference[f], rel=1e-3), f
    for f in ("vtail_area_sqft", "vtail_span_in", "vtail_mac_in",
              "aspect_ratio_vtail", "xv25", "rudder_area_sqft", "wing_span_in"):
        assert getattr(eff_vt, f) == pytest.approx(reference[f], rel=1e-3), f
    assert (eff_ht.elevator_fwd_hinge_sqft + eff_ht.elevator_aft_hinge_sqft
            == pytest.approx(eff_ht.elevator_area_sqft, rel=1e-6))
    for component in (HTAIL, VTAIL):
        planform = resolve_tail_planform(project, component)
        assert planform is not None and not planform.assumed, component


def test_the_boundary_line_schema_round_trips():
    """v65's new fields survive the dict boundary: an entered hinge line and a
    declared stabilizer dihedral come back exactly, and an empty control TE
    stays empty (it is a meaningful state -- derive from the parent -- not a
    hole for a reader to default)."""
    from dataclasses import replace

    project = _project("ga6_normal.project.json")
    hinge = [(280.0, 0.0), (281.0, 70.0)]
    project.geometry = replace(
        project.geometry,
        surfaces=[replace(s, hinge_line=hinge) if s.name == "elevator" else s
                  for s in project.geometry.surfaces])
    project.geometry.parametric.htail_dihedral_deg = 6.0
    loaded = io.project_from_dict(io.project_to_dict(project))
    elevator = loaded.geometry.by_name("elevator")
    assert elevator.hinge_line == hinge
    assert elevator.trailing_edge == []
    assert loaded.geometry.parametric.htail_dihedral_deg == 6.0


def test_the_declared_dihedral_carries_no_load():
    """D-54.8's own boundary: the field is declared, the physics deferred.
    Setting a large stabilizer dihedral moves **nothing** the suite computes
    today -- every module's rendered output is byte-identical -- so the field
    cannot leak into a load before note 51's guard and method arrive to
    spend it."""
    from sloads import registry

    def channels(project):
        return {mr.module: io.load_cases_csv(mr)
                for mr in registry.run_all_modules(project)}

    before_project = _project("ga6_normal.project.json")
    after_project = _project("ga6_normal.project.json")
    after_project.geometry.parametric.htail_dihedral_deg = 6.0
    assert channels(after_project) == channels(before_project)


def test_a_present_outline_that_does_not_integrate_refuses(monkeypatch):
    """#344. A tail outline entered but not integrable read as "no planform
    entered": the surface's spanwise set went missing, or the elevator load was
    sized on an area of 0, with nothing said. It now refuses by name."""
    from sloads.modules import wing_geometry
    from sloads.tail_geometry import boundary_derived_scalars

    project = _project("atr42_300.project.json")
    assert boundary_derived_scalars(project, "htail")

    def refuse(_surf):
        raise ValueError("a stubbed planform refusal")
    monkeypatch.setattr(wing_geometry, "surface_properties", refuse)
    with pytest.raises(ValueError, match="a stubbed planform refusal"):
        boundary_derived_scalars(project, "htail")


def test_the_atr_fin_is_the_measured_airplane():
    """#389, #444: ``atr42_300``'s fin is the exposed part of the airplane's
    (125.5 sq ft above the fuselage top line, [A] p. 4 side view via sconfig
    V1.4, +/-4 %), its root on the fuselage top line. The planform on that
    area is sconfig's: tip at waterline 328.85, 12.65 in above the published
    overall height's 316.2, and a leading-edge sweep of 32.5 deg against the
    owner's chart reading of 37 (`atr42_300.sources.md` states both). A
    statistical fin -- the 70 sq ft that sized every ATR fin load until #389,
    its root 33 in above the body -- cannot return silently."""
    import math
    from sloads.modules.select import effective_vtail_inputs

    project = _project("atr42_300.project.json")
    fin = effective_vtail_inputs(project)
    assert fin.vtail_area_sqft == pytest.approx(125.5, rel=1e-3)
    surf = project.geometry.by_name(VTAIL)
    (le_r, z_r), (le_t, z_t) = surf.leading_edge[0], surf.leading_edge[-1]
    assert z_t == pytest.approx(328.85)                   # sconfig's fin tip
    sweep = math.degrees(math.atan2(le_t - le_r, z_t - z_r))
    assert sweep == pytest.approx(32.5, abs=0.05)
    secs = sorted(project.geometry.fuselage.sections, key=lambda s: s.x)

    def top(x):
        a, b = next((a, b) for a, b in zip(secs, secs[1:]) if a.x <= x <= b.x)
        f = (x - a.x) / (b.x - a.x)
        return (a.z_centre + f * (b.z_centre - a.z_centre)) + 0.5 * (a.height + f * (b.height - a.height))
    # The root sits on the body: on the top line at the root leading edge,
    # where sconfig places it. The tailcone top falls 7 in along the root
    # chord, so at the root quarter chord (`CONVENTIONS.md` section 7's
    # station) the top line is 1.76 in lower.
    assert z_r == pytest.approx(top(le_r), abs=0.05)
    assert z_r - top(le_r + 0.25 * (surf.trailing_edge[0][0] - le_r)) == pytest.approx(1.76, abs=0.005)


if __name__ == "__main__":
    sys.exit(pytest.main([os.path.abspath(__file__), "-q"]))

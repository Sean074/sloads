"""Unit tests for the pure input-consistency predicates (``sloads.validation``).

Each predicate must fire on a crafted bad input and stay silent on well-formed
input -- in particular on the Appendix-A GA fixture (``examples/ga6_normal``),
where the tool reduces to the oracle-locked FAR 23 behaviour and nothing is
inconsistent.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fixtures import clean_project

from sloads import (
    LayoutInput,
    MassItem,
    MassItemKind,
    Project,
    SurfaceInput,
    consistency_warnings,
)
from sloads.validation import PAGE_WEIGHT_CG
from sloads import io as sloads_io
from sloads.models import (  # noqa: E402
    AeroInput,
    AeroSurfaceInput,
    AileronLoadsInput,
    AnalysisKind,
    FlapLoadsInput,
    GeometryInput,
    GroundCaseRole,
    MassComponent,
)
from sloads.units import UnitSystem

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "examples")
_GA = os.path.join(_EXAMPLES, "ga6_normal.project.json")
_RJ = os.path.join(_EXAMPLES, "concept_regional_jet.project.json")
_HEAVY = os.path.join(_EXAMPLES, "concept_heavy.project.json")


def _codes(project, page=None):
    return {w.code for w in consistency_warnings(project)
            if page is None or w.page == page}


def test_ga_fixture_is_clean():
    """Flaps up. Its landing cases carry feasibility flags of their own
    (``test_feasibility.py``)."""
    project = clean_project()
    # Its fuel is a point on the body by ruling (design note 86 Q2), and that is said.
    assert [w.code for w in consistency_warnings(project)] == ["fuel_without_tank"]


def test_taper_gt_1_fires():
    # The one typed taper left is TAU's, on the aero surface (design note 69
    # D-69.2 retired the parametric wing's copy).
    project = Project(name="t", aero=AeroInput(
        surfaces=[AeroSurfaceInput(name="wing", taper_ratio=1.4)]))
    assert "taper_gt_1" in _codes(project)


def test_taper_le_1_silent():
    project = Project(name="t", aero=AeroInput(
        surfaces=[AeroSurfaceInput(name="wing", taper_ratio=0.5)]))
    assert "taper_gt_1" not in _codes(project)


def test_le_te_ordering_fires_when_le_behind_te():
    # Leading edge aft of the trailing edge (X_LE > X_TE) -- inverted chord.
    surf = SurfaceInput(
        name="wing",
        leading_edge=[(100.0, 0.0), (110.0, 100.0)],
        trailing_edge=[(90.0, 0.0), (95.0, 100.0)])
    project = Project(name="t", geometry=GeometryInput(surfaces=[surf]))
    assert "le_te_ordering" in _codes(project, page="configuration_layout")


def test_le_te_ordering_silent_when_well_formed():
    surf = SurfaceInput(
        name="wing",
        leading_edge=[(90.0, 0.0), (95.0, 100.0)],
        trailing_edge=[(120.0, 0.0), (118.0, 100.0)])
    project = Project(name="t", geometry=GeometryInput(surfaces=[surf]))
    assert "le_te_ordering" not in _codes(project)


def test_no_warning_is_raised_twice_for_one_page():
    """A page must not print the same sentence twice.

    The doubled ``area_mismatch`` (#70) was two identical entries returned from
    one check -- invisible to every code-level assertion in this file, and to
    the renderer, which prints what it is given. This is the general form:
    (code, page, message) is unique, across the shipped projects and across a
    project built to trip the checks rather than pass them.
    """
    import glob

    projects = [(os.path.basename(path), sloads_io.load_project(path))
                for path in sorted(glob.glob(os.path.join(_EXAMPLES, "*.project.json")))]
    projects.append(("a deliberately contradictory project", _contradictory()))
    for name, project in projects:
        seen = [(w.code, w.page, w.message.render(UnitSystem.IMPERIAL)) for w in consistency_warnings(project)]
        duplicates = {entry for entry in seen if seen.count(entry) > 1}
        assert not duplicates, (
            f"{name} raises the same warning more than once: "
            f"{sorted(c for c, _p, _m in duplicates)}")


def _contradictory():
    """A project that trips as many checks at once as one project can."""
    surf = SurfaceInput(
        name="wing",
        leading_edge=[(0.0, 0.0), (0.0, 200.0)],
        trailing_edge=[(120.0, 0.0), (120.0, 200.0)])
    # A typed flap area well off the drawn flap (design note 69 D-69.8) and an
    # aero taper over 1 trip two more checks on one project.
    flap = SurfaceInput(
        name="flap", symmetric=True,
        leading_edge=[(100.0, 10.0), (100.0, 150.0)],
        trailing_edge=[(120.0, 10.0), (120.0, 150.0)])
    return Project(
        name="t",
        geometry=GeometryInput(parametric=LayoutInput(), surfaces=[surf, flap]),
        flap_loads=FlapLoadsInput(flap_area_one_side_sqft=50.0),
        aero=AeroInput(surfaces=[AeroSurfaceInput(name="wing", taper_ratio=1.5)]))


def test_a_typed_control_area_is_warned_apart_from_the_drawn_control_past_one_percent():
    """Design note 69 D-69.7/D-69.8/D-69.10 (G-69.4): the typed SF and the aileron
    pair are overrides of the drawn control; a disagreement past the field's
    own 1 % band warns on the Geometry page, inside it stays silent, and a
    blank derives (no warning, nothing to compare)."""
    from sloads.modules.flap import flap_area_one_side_sqft
    from sloads.tail_geometry import control_surface_areas
    from sloads.validation import PAGE_CONFIGURATION

    project = _contradictory()
    drawn = control_surface_areas(project, "flap").one_side_sqft
    assert drawn == pytest.approx(20.0 * 140.0 / 144.0)
    warnings = [w for w in consistency_warnings(project) if w.code == "flap_area_mismatch"]
    assert len(warnings) == 1 and warnings[0].page == PAGE_CONFIGURATION
    assert "FLAPLOAD reads the typed value" in warnings[0].message.render(UnitSystem.IMPERIAL)
    project.flap_loads.flap_area_one_side_sqft = drawn * 1.005   # inside the 1 % band
    assert "flap_area_mismatch" not in _codes(project)
    project.flap_loads.flap_area_one_side_sqft = 0.0            # blank derives
    assert "flap_area_mismatch" not in _codes(project)
    assert flap_area_one_side_sqft(project) == pytest.approx(drawn)
    # The aileron pair: typed against a drawn aileron, 2 % apart.
    aileron = SurfaceInput(
        name="aileron", symmetric=True,
        leading_edge=[(100.0, 150.0), (100.0, 200.0)],
        trailing_edge=[(120.0, 150.0), (120.0, 200.0)])
    project.geometry.surfaces.append(aileron)
    one_side = 20.0 * 50.0 / 144.0
    project.aileron_loads = AileronLoadsInput(area_fwd_hinge_sqft=0.1 * one_side * 1.02,
                                              area_aft_hinge_sqft=0.9 * one_side * 1.02)
    assert "aileron_area_mismatch" in _codes(project, page=PAGE_CONFIGURATION)
    project.aileron_loads.area_aft_hinge_sqft = 0.9 * one_side
    project.aileron_loads.area_fwd_hinge_sqft = 0.1 * one_side
    assert "aileron_area_mismatch" not in _codes(project)


def test_cg_outside_envelope_fires():
    project = sloads_io.load_project(_GA)
    # Push the loading CG far aft with a heavy tail-boom mass well behind any limit.
    project.weight.items[0].x += 5000.0
    assert "cg_outside_envelope" in _codes(project, page="weight_mass")
    # Rows that sum to more than the airplane may weigh are no loading, so their CG is
    # not one: the Baron's 6,540 lb of rows on a 5,500 lb airplane (#111).
    project.weight.items.append(MassItem(name="spare", weight_lb=1000.0, x=90.0, y=0.0, z=0.0,
                                         kind=MassItemKind.DISCRETIONARY))
    assert "cg_outside_envelope" not in _codes(project)


def test_cg_check_skipped_without_envelope():
    project = sloads_io.load_project(_GA)
    project.weight.envelope = None  # no WTENV envelope -> check silently skipped
    assert "cg_outside_envelope" not in _codes(project)


def test_operational_target_infeasible_fires():
    # A target VNE above 0.9*VD (GA6 VD 212.5 -> cap 191.25) is infeasible and
    # surfaces on the Design Speeds page for the dashboard (M2-10).
    project = sloads_io.load_project(_GA)
    project.speeds.target_vne = 250.0  # needs VD >= 277.8, chosen VD 212.5
    assert "operational_target_infeasible" in _codes(project, page="structural_speeds")


def test_operational_target_feasible_silent():
    # A reachable target produces no warning (VNE 180 needs VD >= 200 <= 212.5).
    project = sloads_io.load_project(_GA)
    project.speeds.target_vne = 180.0
    assert "operational_target_infeasible" not in _codes(project)


def _project_with_sf(sf):
    """A project holding one critical condition and one wing case at ``sf``."""
    from sloads.models import (
        CriticalCondition,
        CriticalLoadSet,
        EnvelopeResult,
        LoadsResult,
        WingLoadResult,
    )

    return Project(
        name="sf",
        envelope=EnvelopeResult(critical=CriticalLoadSet(conditions=[
            CriticalCondition(component="htail", label="balancing", safety_factor=sf)])),
        loads=LoadsResult(wing_net=[WingLoadResult(case="PHAA", safety_factor=sf)]),
    )


def test_safety_factor_out_of_range_fires():
    # Defect M4-14, as ruled by design note 90 Q3: any positive factor is legal,
    # so what is flagged is a value that is not one -- one warning per case.
    for bad in (0.0, -1.5):
        warnings = [w for w in consistency_warnings(_project_with_sf(bad))
                    if w.code == "safety_factor_out_of_range"]
        assert len(warnings) == 2, bad          # the condition + the wing case
        assert {w.page for w in warnings} == {"report"}
        assert any("balancing" in w.message.render(UnitSystem.IMPERIAL) for w in warnings)
        assert any("PHAA" in w.message.render(UnitSystem.IMPERIAL) for w in warnings)


def test_safety_factor_legal_band_silent():
    # Any positive value (design note 90 Q3): a case already at ultimate is
    # 1.0, a 25.302 failure case lies below 1.5, a customer may ask for more.
    for good in (0.9, 1.0, 1.23, 1.5, 2.0):
        assert "safety_factor_out_of_range" not in _codes(_project_with_sf(good)), good


def test_safety_factor_valid_predicate():
    from sloads.validation import safety_factor_valid

    for v in (0.5, 0.999, 1.0, 1.23, 1.5, 1.6):
        assert safety_factor_valid(v), v
    for v in (None, "1.25", True, float("nan"), float("inf"), 0.0, -1.5):
        assert not safety_factor_valid(v), v


# --------------------------------------------------------------------------- #
# M4-17c -- the WTENV forward CG limit read *at* a weight
# --------------------------------------------------------------------------- #
def test_wtenv_fwd_cg_limit_at_weight():
    """The forward structural CG limit interpolated at a weight (Appendix A p230).

    WTENV's forward limit is a two-point line: 72.643 in at the 2800 lb
    fwd-regardless weight and 77.490 in at the 3400 lb gross weight. The manual
    reads it **at the landing weight** -- 76.12 in at 3230 lb -- where
    ``wtenv_cg_limits`` returns the weight-agnostic hull (72.643 in), which pairing
    with the max landing weight was the M4-17c seed defect.
    """
    import math

    from sloads.validation import wtenv_cg_limits, wtenv_fwd_cg_limit_at_weight

    project = sloads_io.load_project(_GA)
    hull = wtenv_cg_limits(project)
    assert math.isclose(hull[0], 72.6431, rel_tol=1e-3), hull
    # The anchors, then the manual's printed landing-weight value (p230).
    assert math.isclose(wtenv_fwd_cg_limit_at_weight(project, 2800), 72.6431, rel_tol=1e-3)
    assert math.isclose(wtenv_fwd_cg_limit_at_weight(project, 3400), 77.4903, rel_tol=1e-3)
    assert math.isclose(wtenv_fwd_cg_limit_at_weight(project, 3230), 76.12, rel_tol=1e-3), \
        wtenv_fwd_cg_limit_at_weight(project, 3230)
    # Clamped, never extrapolated, outside the two anchor weights.
    assert math.isclose(wtenv_fwd_cg_limit_at_weight(project, 100), 72.6431, rel_tol=1e-3)
    assert math.isclose(wtenv_fwd_cg_limit_at_weight(project, 99999), 77.4903, rel_tol=1e-3)
    # No source -> None, so the caller blanks the cell rather than fabricating one.
    assert wtenv_fwd_cg_limit_at_weight(project, 0) is None
    assert wtenv_fwd_cg_limit_at_weight(Project(name="empty"), 3230) is None


# --------------------------------------------------------------------------- #
# M4-17d -- landing weight/CG hierarchy + post-compute reaction sanity
# --------------------------------------------------------------------------- #
def _ga_with_ground_cases(fn):
    """The GA fixture with its three roled GROUND cases mapped through ``fn``.

    They live on the one shared list now (decision G-3b), so a test that wants to
    perturb a landing loading edits ``weight.cg_cases`` -- and must leave the
    FLIGHT-tagged cases alone, or it perturbs the flight analysis too.
    """
    from dataclasses import replace  # noqa: F401  (used by callers' lambdas)

    project = sloads_io.load_project(_GA)
    project.weight.cg_cases = [fn(c) if c.role is not None else c
                               for c in project.weight.cg_cases]
    return project


def test_landing_hierarchy_silent_on_ga_fixture():
    """Covered by test_ga_fixture_is_clean too; asserted here against the page tag."""
    assert _codes(sloads_io.load_project(_GA), page="landing_loads") == set()


def test_a_max_landing_case_that_disagrees_with_mlw_fires():
    """G-4: MLW is one number and a certified airplane-level limit, so a roled
    max-landing case at some other weight is an error, not a preference."""
    from dataclasses import replace

    project = _ga_with_ground_cases(
        lambda c: replace(c, weight_lb=3100.0)
        if c.role is not None and c.role.value.endswith("max_landing") else c)
    assert "landing_case_weight_is_mlw" in _codes(project, page="landing_loads")


def test_landing_light_case_over_max_landing_fires():
    from dataclasses import replace

    project = _ga_with_ground_cases(
        lambda c: replace(c, weight_lb=4000.0)      # light corner heavier than W
        if c.role is not None and c.role.value == "fwd_light" else c)
    assert "landing_light_le_max" in _codes(project, page="landing_loads")


def test_landing_cg_ordering_fires_on_fwd_aft_swap():
    from dataclasses import replace

    project = sloads_io.load_project(_GA)
    roled = {c.role: c for c in project.weight.cg_cases if c.role is not None}
    aft = roled[GroundCaseRole.AFT_MAX_LANDING]
    fwd = roled[GroundCaseRole.FWD_MAX_LANDING]
    swap = {aft.name: fwd.xcg, fwd.name: aft.xcg}
    project.weight.cg_cases = [replace(c, xcg=swap[c.name]) if c.name in swap else c
                               for c in project.weight.cg_cases]
    assert "landing_cg_ordering" in _codes(project, page="landing_loads")


def test_landing_cg_below_axle_fires_on_zero_waterline():
    """The M4-17c signature: a zero waterline puts the CG below the 59.6 in static
    main-axle waterline, which is geometrically impossible for a tricycle airplane."""
    from dataclasses import replace

    project = _ga_with_ground_cases(lambda c: replace(c, zcg=0.0))
    assert "landing_cg_below_axle" in _codes(project, page="landing_loads")


def test_a_role_on_a_case_that_is_not_a_ground_case_is_rejected():
    """G-3a: the role is LANDLOAD's ordering contract, so carried by a flight-only
    case it says the user meant one thing and the calc will do another."""
    from dataclasses import replace

    project = _ga_with_ground_cases(lambda c: replace(c, analyses={AnalysisKind.FLIGHT}))
    assert "cg_case_role_without_ground" in _codes(project, page="weight_mass")


def test_a_case_run_for_no_analysis_is_rejected():
    """G-3c: it disappears from every result while still occupying a row."""
    from dataclasses import replace

    project = sloads_io.load_project(_GA)
    project.weight.cg_cases = [replace(c, analyses=set()) if i == 0 else c
                               for i, c in enumerate(project.weight.cg_cases)]
    assert "cg_case_no_analysis" in _codes(project, page="weight_mass")


def test_an_entered_loading_that_does_not_produce_its_case_is_reported():
    """D-25a on the page the loading is edited on.

    The loading is authoritative, so the tool must never quietly bend it to the
    case's entered weight/CG -- what it does instead is say the two disagree,
    here as well as in the mass checks and the report.
    """
    project = sloads_io.load_project(_HEAVY)      # the fixture with an entered loading (D-27)
    case = next(c for c in project.weight.cg_cases if c.name == "CGmax")
    assert "cg_case_loading_echo" not in _codes(project)      # as shipped
    case.weight_lb += 500.0
    codes = _codes(project, page="weight_mass")
    assert "cg_case_loading_echo" in codes


def test_a_malformed_loading_is_reported_rather_than_raised_at_the_page():
    """An entry error in a loading is a *finding*, not a traceback, on the page
    the user is editing -- the calc path still raises (mass_distribution)."""
    from sloads.models import LoadingDefinition

    project = sloads_io.load_project(_RJ)
    case = next(c for c in project.weight.cg_cases if c.name == "fwd regardless")
    case.loading = LoadingDefinition(aboard=["No such item"])
    warnings = [w for w in consistency_warnings(project)
                if w.code == "cg_case_loading_invalid"]
    assert len(warnings) == 1
    assert "not a row of weight.items" in warnings[0].message.render(UnitSystem.IMPERIAL)


def test_the_design_weight_ordering_chain_fires_on_an_inverted_pair():
    """G-14: empty weight <= MLW <= MTOW <= sum(items), one check where four were scattered."""
    project = sloads_io.load_project(_GA)
    project.weight.max_landing_weight_lb = project.weight.max_takeoff_weight_lb + 100.0
    assert "weight_order_chain" in _codes(project, page="weight_mass")


def test_the_mlw_floor_fires_on_the_baron_only():
    """G-4: the floor is OEW + max payload at zero usable fuel. The Baron's
    database carries the [A] baggage (#309, nose 300 lb, rear 400 lb), and its
    six seats and two holds full outweigh its 5,400 lb MLW -- true of the
    airplane. ``concept_regional_jet`` fired too until #424 (note 75 D-75.8),
    on the 1,500 lb reserve-fuel row the floor then counted."""
    import glob

    fired = set()
    for path in sorted(glob.glob(os.path.join(_EXAMPLES, "*.project.json"))):
        if "mlw_below_landing_estimate" in _codes(sloads_io.load_project(path)):
            fired.add(os.path.basename(path))
    assert fired == {"baron_58.project.json"}, fired


def test_no_shipped_fixture_disagrees_about_who_carries_the_gear():
    """G-2 guard 1, clear on every fixture since 2026-08-15.

    The Dash 8 was the one that fired: its main gear sits in wing-mounted
    nacelles, and both mass models now say so -- the item row is tagged
    ``wing`` and WINGINER's ``concentrated`` carries the 600 lb/side leg, so
    the same structure carries the load *and* the weight.
    """
    import glob

    fired = set()
    for path in sorted(glob.glob(os.path.join(_EXAMPLES, "*.project.json"))):
        if "gear_carrier_mass_disagrees" in _codes(sloads_io.load_project(path)):
            fired.add(os.path.basename(path))
    assert fired == set(), fired


def test_the_gear_carrier_mass_guard_still_fires_on_a_mistagged_leg():
    """The guard is kept honest now that no fixture trips it: a wing-carried
    leg whose gear mass items are all on the fuselage must be named. (The
    Dash 8 -- wing-carried gear, so one retag of the mass item tripped it --
    retired at #264; constructed from the ATR by moving the leg's carrier
    instead, the mass items already being fuselage-tagged.)"""
    from sloads.models import GearCarrier
    project = sloads_io.load_project(os.path.join(_EXAMPLES, "atr42_300.project.json"))
    gear = next(it for it in project.weight.items if it.name == "Main gear")
    assert gear.component is MassComponent.FUSELAGE
    project.geometry.landing_gear.main_gear.carrier = GearCarrier.WING
    assert "gear_carrier_mass_disagrees" in _codes(project)


# --------------------------------------------------------------------------- #
# Wing-tank fuel separability (design note 29): the tie as a validator
# --------------------------------------------------------------------------- #
def test_no_one_model_warning_fires_on_a_shipped_fixture_but_the_barons_one():
    """Design note 63: the wing has one mass model on every shipped fixture.

    ``wing_panel_override_open`` (no fixture overrides the derived panel),
    ``wing_mass_asymmetric`` (every fixture's item database is mirrored) and
    ``wing_case_mass_state_unnamed`` (every hand-entered wing case resolves a
    state) fire nowhere. ``wing_case_loading_not_derivable`` fires on exactly
    the Baron's ``fwd regardless`` -- the one FLIGHT case no loading of the
    airplane reaches (#309; its ``fwd gross`` is entered since) -- and on no
    other fixture.
    ``case_loading_missing`` (#290) fires nowhere: the two concept fixtures
    enter their WTENV cases as the search found them.
    """
    import glob

    quiet = {"wing_panel_override_open", "wing_mass_asymmetric",
             "wing_case_mass_state_unnamed", "wing_panel_empty", "migration_note",
             "fuselage_override_varies_by_case", "case_loading_missing"}
    fired = {}
    for path in sorted(glob.glob(os.path.join(_EXAMPLES, "*.project.json"))):
        warnings = consistency_warnings(sloads_io.load_project(path))
        codes = {w.code for w in warnings}
        assert not (codes & quiet), (os.path.basename(path), codes & quiet)
        fired[os.path.basename(path)] = sorted(
            w.message.render(UnitSystem.IMPERIAL).split("'")[1] for w in warnings
            if w.code == "wing_case_loading_not_derivable")
    assert fired == {
        "atr42_300.project.json": [],
        "baron_58.project.json": ["fwd regardless"],
        "concept_heavy.project.json": [],
        "concept_regional_jet.project.json": [],
        "ga6_normal.project.json": [],
    }


def test_the_panel_override_validator_names_the_gap_and_the_remedy():
    """D-63.2: an entered panel override that disagrees with the WING-tagged
    PANEL items is reported the way the fuselage's entered table is -- the
    override governs, the derived value is stated, the gap is the user's."""
    project = sloads_io.load_project(_GA)
    project.wing_mass.panel_weight_override_lb = 150.0
    (w,) = [w for w in consistency_warnings(project) if w.code == "wing_panel_override_open"]
    assert w.page == "weight_mass"
    assert "150 lb" in w.message.render(UnitSystem.IMPERIAL) and "165 lb" in w.message.render(UnitSystem.IMPERIAL)     # the lb row (#312)
    assert "Clear the override" in w.message.render(UnitSystem.IMPERIAL)
    project.wing_mass.panel_weight_override_lb = 165.5     # inside the 1 % gate
    assert "wing_panel_override_open" not in _codes(project)


def test_an_asymmetric_entered_loading_is_refused_and_named():
    """Note 63 §13 / #301: the half-span models run the starboard half and mirror
    it, so a loading with one tank of a pair aboard is not derivable -- never
    run as its starboard half doubled -- and the case's finding names the
    tank with no image."""
    from sloads import mass_distribution as md
    from sloads.models import LoadingDefinition
    project = sloads_io.load_project(os.path.join(_EXAMPLES, "baron_58.project.json"))
    case = next(c for c in project.weight.cg_cases if c.name == "aft gross")
    case.loading = LoadingDefinition(aboard=["Mid passengers", "Aft passengers", "Fuel, right wing"])
    (ld,) = md.derive_case_loadings(project, [case])
    assert ld.entered and not ld.derivable
    assert "'Fuel, right wing'" in ld.note
    assert md.wing_mass_state(project, "aft gross").source == "database"
    (w,) = [w for w in consistency_warnings(project)
            if w.code == "wing_case_loading_not_derivable" and "'aft gross'" in w.message.render(UnitSystem.IMPERIAL)]
    assert "'Fuel, right wing'" in w.message.render(UnitSystem.IMPERIAL)
    # The database itself is symmetric, so its own finding stays quiet.
    assert "wing_mass_asymmetric" not in _codes(project)


def test_a_searched_loading_never_takes_one_tank_of_a_pair():
    """The same rule inside the search (note 63 §13): a subset whose WING POINT
    parts are asymmetric is not a candidate, so the ATR's ground cases burn
    both tanks down together instead of leaving one behind."""
    from sloads import mass_distribution as md
    from sloads.cg_cases import ground_cases
    project = sloads_io.load_project(os.path.join(_EXAMPLES, "atr42_300.project.json"))
    fuelled = 0
    for ld in md.derive_case_loadings(project, ground_cases(project)):
        assert ld.derivable, ld.name
        assert md.wing_symmetric(ld.items, project), ld.name
        tanks = {it.name: it.weight_lb for it in ld.items if it.name.startswith("Wing fuel")}
        # Since #260 the light case closes on payload and ballast with no
        # mission fuel aboard (its forward station is not a burn-down of the
        # tanks); the two max-landing cases carry both tanks, equal.
        if tanks:
            fuelled += 1
            assert tanks["Wing fuel, left"] == tanks["Wing fuel, right"], ld.name
    assert fuelled == 2


def test_a_hand_entered_wing_case_with_no_mass_state_is_named():
    """D-63.6: a ``wing_mass.cases[]`` row with no ``cg``, no V-n reference and
    no selected condition of its label runs on the whole database and says so."""
    from sloads.models import WingLoadCase
    project = sloads_io.load_project(_GA)
    project.wing_mass.cases.append(WingLoadCase("STORE DROP", nz=-2.0, nx=0.1, cl=1.0, v_eas_kt=120.0))
    (w,) = [w for w in consistency_warnings(project) if w.code == "wing_case_mass_state_unnamed"]
    assert "'STORE DROP'" in w.message.render(UnitSystem.IMPERIAL) and "cg" in w.message.render(UnitSystem.IMPERIAL)
    project.wing_mass.cases[-1].cg = "CG2"
    assert "wing_case_mass_state_unnamed" not in _codes(project)


def test_an_empty_panel_is_named():
    """A project whose items tag nothing `wing` integrates no panel (F-C5's
    empty-panel short circuit) and the page says so, so an untagged file
    cannot pass as a wing with no inertia."""
    project = sloads_io.load_project(_GA)
    for it in project.weight.items:
        it.component = None
    assert "wing_panel_empty" in _codes(project, page="weight_mass")


def test_a_fuselage_override_is_named_when_the_loadings_differ_in_body_mass():
    """D-63.8: one entered station table cannot follow the case; the GA6's
    FLIGHT loadings run from 1,733 to 3,070 lb of body mass."""
    project = sloads_io.load_project(_GA)
    assert "fuselage_override_varies_by_case" not in _codes(project)
    project.fuselage_mass.stations_are_override = True
    (w,) = [w for w in consistency_warnings(project) if w.code == "fuselage_override_varies_by_case"]
    assert "1733 lb" in w.message.render(UnitSystem.IMPERIAL) and "3070 lb" in w.message.render(UnitSystem.IMPERIAL)     # the delivered row, no separator (#312)


def test_wing_fraction_entry_rules():
    """WF-2: outside [0, 1] and non-zero on a WING row are both named."""
    project = sloads_io.load_project(_RJ)
    fuel = next(it for it in project.weight.items if it.name == "Mission fuel")
    wing = next(it for it in project.weight.items if it.name == "Wing structure")
    fuel.wing_fraction = 1.2
    wing.wing_fraction = 0.3
    codes = _codes(project, page="weight_mass")
    assert "wing_fraction_out_of_range" in codes
    assert "wing_fraction_on_wing_row" in codes


def test_an_unstated_gear_carrier_is_flagged():
    """G-2: body-carried and wing-carried gear are different load paths, so there
    is no default to fall back to."""
    from dataclasses import replace

    project = sloads_io.load_project(_GA)
    lg = project.geometry.landing_gear
    project.geometry.landing_gear = replace(
        lg, main_gear=replace(lg.main_gear, carrier=None))
    assert "gear_carrier_unset" in _codes(project, page="configuration_layout")


def test_landing_reaction_warnings_flag_the_zero_waterline_reactions():
    """Post-compute proof of the M4-17c defect: with zcg = 0 the GA-6 nose reactions
    go negative (-233..-2887 lb), which the old seed produced silently."""
    from dataclasses import replace

    from sloads.modules.landing import build_landing
    from sloads.validation import landing_reaction_warnings

    project = sloads_io.load_project(_GA)
    _, good = build_landing(project)
    assert landing_reaction_warnings(good) == []

    bad_project = _ga_with_ground_cases(lambda c: replace(c, zcg=0.0))
    _, bad = build_landing(bad_project)
    codes = {w.code for w in landing_reaction_warnings(bad)}
    assert "landing_negative_vertical" in codes, codes
    assert any(c.vnp < 0 for c in bad), "expected the nonphysical negative nose reactions"


def test_flap_slipstream_warns_when_the_band_is_entered_with_no_engine():
    """#83 (C210-40): AF/BLPROP entered, no engine record -> the 23.457(b) case is
    skipped and the flap is sized on the gust-combined load alone. Since #85 that
    is a missing *delivered* case, not just an unprinted factor."""
    project = sloads_io.load_project(_GA)
    assert project.flap_loads.nacelle_frontal_area_sqft > 0, "fixture must enter AF"
    assert "flap_slipstream_skipped" not in _codes(project), "engine present -> silent"

    project.engines = []
    codes = _codes(project, page="flap_loads")
    assert "flap_slipstream_skipped" in codes, codes
    message = next(w.message.render(UnitSystem.IMPERIAL) for w in consistency_warnings(project)
                   if w.code == "flap_slipstream_skipped")
    assert "Engine Mount Loads" in message, "the warning must name where to fix it"


def test_flap_slipstream_warning_fires_exactly_when_the_module_skips_the_term():
    """The predicate and ``flap.slipstream_is_available`` are the same condition.

    A second copy of ``maxhp > 0 and pdia_in > 0`` in ``validation`` could drift
    from the one in ``flap_loads`` and warn about a term that was computed (or stay
    silent about one that was not). This ties them together over the partial
    records -- power without a propeller, and a propeller without power -- which
    are the cases a hand-written copy gets wrong."""
    from dataclasses import replace as _replace

    from sloads.modules.flap import _compute, slipstream_is_available

    base = sloads_io.load_project(_GA)
    eng = base.engines[0]
    variants = {
        "complete": [eng],
        "no engine record": [],
        "power, no propeller": [_replace(eng, prop_diameter_in=0.0)],
        "propeller, no power": [_replace(eng, takeoff_hp=None, max_cont_hp=None)],
    }
    for name, engines in variants.items():
        project = sloads_io.load_project(_GA)
        project.engines = list(engines)
        available = slipstream_is_available(project)
        computed = _compute(project).slipstream_factor > 0
        warned = "flap_slipstream_skipped" in _codes(project)
        assert available == computed, f"{name}: predicate disagrees with the module"
        assert warned != computed, f"{name}: warned={warned} but computed={computed}"


def test_flap_slipstream_is_silent_when_the_band_was_never_entered():
    """A jet leaves AF/BLPROP at zero and must stay silent.

    ``EngineType`` has no jet member, so ``concept_regional_jet``'s turbofans are
    stored as TURBOPROP with a zero propeller diameter -- indistinguishable from an
    unentered piston record by type alone. The entered band geometry is what
    separates them, and it is why this check keys on AF/BLPROP rather than on the
    engine list (#83)."""
    jet = sloads_io.load_project(os.path.join(_EXAMPLES, "concept_regional_jet.project.json"))
    assert jet.flap_loads is not None and jet.flap_loads.flap_area_one_side_sqft > 0
    assert jet.flap_loads.nacelle_frontal_area_sqft == 0
    assert "flap_slipstream_skipped" not in _codes(jet)

    stripped = sloads_io.load_project(_GA)
    stripped.engines = []
    stripped.flap_loads.nacelle_frontal_area_sqft = 0.0
    stripped.flap_loads.engine_butt_line_in = 0.0
    assert "flap_slipstream_skipped" not in _codes(stripped)


def test_every_warning_targets_a_real_page():
    """Rule-3 drift guard: every ``page`` tag is a ``workflow.STEPS`` key (#82).

    ``workflow.gui_pages()`` is the nav SSOT, so a tag naming anything else
    names a page no GUI has, and the warning is dark wherever it is not propped
    up by a hand-typed literal. It was step keys alone until #270, when
    ``export_report`` retired with the front-end that carried it and its checks
    re-pointed at the Report page -- which is a page the GUI has and not a step
    of the analysis, so the set the tags are held to is the page set. Two tags were exactly that until #82 --
    ``weight_cg_inertia`` (the weights page has been ``weight_mass`` since Step
    G3) and ``wing_geometry`` (merged into ``configuration_layout`` at Step G1)
    -- covering 19 checks, 14 of them the weights group. This asserts against
    *every* tag the module can emit, not the ones one fixture happens to trip,
    so a new check with a typo'd page fails here rather than rendering nowhere.
    """
    from sloads import validation
    from sloads import workflow as wf

    keys = set(wf.gui_pages())
    tagged = {name: value for name, value in vars(validation).items()
              if name.startswith("PAGE_") and isinstance(value, str)}
    assert tagged, "no PAGE_* tags found -- has the constant naming changed?"
    bad = {n: v for n, v in tagged.items() if v not in keys}
    assert not bad, f"page tags that are not workflow step keys: {bad}"

    # ...and the tags the live checks actually emit, across every fixture, so a
    # page string written inline instead of through a PAGE_* constant is caught
    # too.
    emitted = set()
    for name in ("ga6_normal", "concept_regional_jet", "concept_heavy",
                 "atr42_300"):
        project = sloads_io.load_project(
            os.path.join(_EXAMPLES, f"{name}.project.json"))
        emitted |= {w.page for w in consistency_warnings(project)}
    assert emitted <= keys, f"emitted page tags outside workflow: {emitted - keys}"


def test_tail_cp_station_unset_fires():
    """C210-21 (#99): ``xtc`` = 0 flows straight into the tail arm, putting the
    tail CP at the datum -- ahead of the CG -- and the balance runs clean and
    silently wrong. Warned on the Flight Envelope page before anything runs."""
    project = sloads_io.load_project(_GA)
    project.flight_loads.xtc = 0.0
    assert "tail_cp_station_unset" in _codes(project, page="flight_envelope")
    said = " ".join(w.message.render(UnitSystem.IMPERIAL) for w in consistency_warnings(project)
                    if w.code == "tail_cp_station_unset")
    assert "xtc" in said and "sign-flips" in said, said


def test_tail_cp_xtf_fires_with_a_flaps_down_set():
    """The GA example has no flaps-down set, so ``xtf`` is unread there; give
    it one and the flaps-down station becomes load-bearing."""
    from dataclasses import replace

    project = sloads_io.load_project(_GA)
    project.aero_coeffs.flaps_down = replace(
        project.aero_coeffs.cruise, name="LANDING", flaps_down=True)
    project.flight_loads.xtf = 0.0
    assert "tail_cp_station_unset" in _codes(project, page="flight_envelope")
    said = " ".join(w.message.render(UnitSystem.IMPERIAL) for w in consistency_warnings(project)
                    if w.code == "tail_cp_station_unset")
    assert "xtf" in said and "flaps up" not in said, said


def test_tail_cp_xtf_not_required_without_a_flaps_down_set():
    """Only stations a config in play will read are required -- without a
    flaps-down set ``xtf`` may be anything."""
    project = clean_project()
    project.flight_loads.xtf = 0.0
    assert "tail_cp_station_unset" not in _codes(project)


def test_landing_light_not_lighter_fires():
    """C210-14 (#99): the role encodes a claim about the numbers -- a case
    tagged ``fwd_light`` at exactly the max landing weight is consumed in the
    light-forward slot while answering the heavy question."""
    from dataclasses import replace

    project = _ga_with_ground_cases(
        lambda c: replace(c, weight_lb=3230.0)
        if c.role is not None and c.role.value == "fwd_light" else c)
    assert "landing_light_not_lighter" in _codes(project, page="landing_loads")


# --------------------------------------------------------------------------- #
# #95 (C210-5): a typed SE/SR that disagrees with its own hinge halves warns
# --------------------------------------------------------------------------- #
def test_a_disagreeing_elevator_area_warns_and_the_manual_rounding_does_not():
    p = sloads_io.load_project(_GA)
    # ga6 itself carries Appendix A's own manual rounding (SE 16.403 vs the
    # halves' 16.431, 0.2 %) -- inside the 1 % tolerance, silent by design.
    assert not [w for w in consistency_warnings(p)
                if w.code in ("elevator_area_mismatch", "rudder_area_mismatch")]
    p.geometry.empennage.htail.elevator_area_sqft = 20.0   # 22 % off the halves
    codes = [w.code for w in consistency_warnings(p)]
    assert "elevator_area_mismatch" in codes


def test_a_disagreeing_rudder_area_warns():
    p = sloads_io.load_project(_GA)
    p.geometry.empennage.vtail.rudder_area_sqft = 8.0      # halves sum 5.2
    hits = [w for w in consistency_warnings(p) if w.code == "rudder_area_mismatch"]
    assert len(hits) == 1 and "5.2" in hits[0].message.render(UnitSystem.IMPERIAL) and "8.0" in hits[0].message.render(UnitSystem.IMPERIAL)   # the ft^2 row, 0.1 (#312)


if __name__ == "__main__":
    import traceback
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"PASS {t.__name__}")
        except Exception:
            failed += 1
            print(f"FAIL {t.__name__}")
            traceback.print_exc()
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)


def test_a_concept_flight_case_without_a_loading_is_named_and_a_ga_one_is_not():
    """Design note 63 D-63.1, shipped with the editor (D-63.9, #290):
    ``case_loading_missing`` fires on a concept-mode FLIGHT case whose
    loading the search *derives* but nobody entered, on the page that enters
    it; it stays silent when the search fails (that is
    ``wing_case_loading_not_derivable``'s), on a GROUND-only case, and in
    category N, where the Appendix A cases are derived by construction."""
    rj = sloads_io.load_project(_RJ)
    assert "case_loading_missing" not in _codes(rj)
    rj.weight.cg_cases[0].loading = None
    fired = [w for w in consistency_warnings(rj) if w.code == "case_loading_missing"]
    assert len(fired) == 1 and fired[0].page == PAGE_WEIGHT_CG
    assert "'aft gross'" in fired[0].message.render(UnitSystem.IMPERIAL) and "the search derives one" in fired[0].message.render(UnitSystem.IMPERIAL)
    # a GROUND-only case is not a mass state of the flight analyses
    ground = next(c for c in rj.weight.cg_cases if AnalysisKind.FLIGHT not in c.analyses)
    ground.loading = None
    assert len([w for w in consistency_warnings(rj) if w.code == "case_loading_missing"]) == 1
    # category N: silent, whatever the loading says
    ga = sloads_io.load_project(_GA)
    assert all(c.loading is None for c in ga.weight.cg_cases)
    assert "case_loading_missing" not in _codes(ga)

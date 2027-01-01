"""Tests for the configuration & layout module (modern addition, no oracle).

There is no manual regression oracle for this page, so the checks are:

1. **Internal consistency** -- the MAC/XLEMAC/Y_MAC the module reports (obtained by
   running the generated polylines through WINGGEOM's planform integration) match the
   closed-form trapezoidal-wing relations to ±0.1%. This proves both the planform
   derivation and that the generated polylines feed WINGGEOM correctly.
2. **Appendix A sanity** -- a trapezoid approximating the Appendix A wing
   (area/side 13257 in², AR 6.095, p141) lands in the right neighbourhood of the
   manual MAC (69.246) / XLEMAC (63.641). The real Appendix A wing has an inboard
   strake, so this is a plausibility band (±10%), not an exact oracle.
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from sloads import (
    EmpennageInput,
    FuselageOutline,
    FuselageSection,
    GeometryInput,
    LandingGearGeometry,
    LandingGearInput,
    LayoutInput,
    MassCase,
    MassResult,
    MissingInputError,
    Project,
    SurfaceInput,
    TailLoadsInput,
    TailType,
    VTailLoadsInput,
    io,
)


def _gear_geom(main_x, nose_x, track=90.0, static_z=10.0, rr=5.0):
    """Step G6b single-source gear geometry: static axle Z and rolling radius chosen
    so the ground line (static Z - rr) is 5 in, i.e. gear_height = root waterline - 5."""
    return LandingGearGeometry(
        main_gear=LandingGearInput(axle_static=(main_x, static_z), rolling_radius_in=rr),
        nose_gear=LandingGearInput(axle_static=(nose_x, static_z), rolling_radius_in=rr),
        tread_in=track,
    )


def _emp(h_area=30.0, h_semispan=60.0, v_area=18.0, v_span=48.0,
         xt25=270.0, xv25=265.0, e_aft=0.0, r_aft=0.0):
    """Step G6: a single-source empennage (htail/vtail) for the three-view /
    stability / component-station tests -- the analysis-native area/span/station."""
    return EmpennageInput(
        htail=TailLoadsInput(htail_area_sqft=h_area, htail_semispan_in=h_semispan,
                             xt25=xt25, elevator_aft_hinge_sqft=e_aft),
        vtail=VTailLoadsInput(vtail_area_sqft=v_area, vtail_span_in=v_span,
                              xv25=xv25, rudder_aft_hinge_sqft=r_aft),
    )
from helpers import values_by_key  # noqa: E402

from sloads.modules.configuration import (  # noqa: E402
    cg_estimate,
    component_stations,
    configuration_properties,
    match_component_station,
    tail_planform,
)

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _props(project):
    """Every configuration property as ``{label: value}`` (the module's flat table)."""
    return values_by_key(configuration_properties(project))


def _labels(project):
    """Every configuration property label (the display text, not the key)."""
    return {v.label for c in configuration_properties(project) for v in c.values}


def _trapezoid(area_ft2=174.0, ar=6.0, taper=0.5, sweep_deg=3.0, le_root_x=45.0):
    """A two-point trapezoid ``wing`` surface from the parametric relations
    (``b = sqrt(AR S)``, ``c_root = 2S / (b (1 + taper))``): what the retired
    parametric block generated, now entered as the planform itself (design note
    69 D-69.2)."""
    area_in2 = area_ft2 * 144.0
    span = math.sqrt(ar * area_ft2) * 12.0
    c_root = 2.0 * area_in2 / (span * (1.0 + taper))
    c_tip = taper * c_root
    semi = span / 2.0
    x_tip = le_root_x + semi * math.tan(math.radians(sweep_deg))
    return SurfaceInput(name="wing", symmetric=True, elements=40,
                        leading_edge=[(le_root_x, 0.0), (x_tip, semi)],
                        trailing_edge=[(le_root_x + c_root, 0.0), (x_tip + c_tip, semi)])


def _geometry(wing=None, layout=None, **kw):
    """A geometry slice around one wing planform and the parametric remainder."""
    return GeometryInput(surfaces=[wing or _trapezoid()],
                         parametric=layout or LayoutInput(), **kw)


def test_mac_matches_closed_form():
    taper, sweep_deg, le_root_x = 0.5, 3.0, 45.0
    wing = _trapezoid(taper=taper, sweep_deg=sweep_deg, le_root_x=le_root_x)
    c_root = wing.trailing_edge[0][0] - wing.leading_edge[0][0]
    semi = wing.leading_edge[-1][1]
    mac_cf = (2.0 / 3.0) * c_root * (1 + taper + taper**2) / (1 + taper)
    ymac_cf = (semi / 3.0) * (1 + 2 * taper) / (1 + taper)
    xlemac_cf = le_root_x + ymac_cf * math.tan(math.radians(sweep_deg))

    vals = _props(Project(name="t", geometry=_geometry(wing)))
    assert math.isclose(vals["mac"], mac_cf, rel_tol=1e-3)
    assert math.isclose(vals["yle_mac_butt_line_of_mac"], ymac_cf, rel_tol=1e-3)
    assert math.isclose(vals["xle_mac_station_of_mac_le"], xlemac_cf, rel_tol=1e-3)
    assert math.isclose(vals["root_chord"], c_root, rel_tol=1e-9)
    assert math.isclose(vals["tip_chord"], taper * c_root, rel_tol=1e-9)


def test_area_aspect_ratio_recovered():
    # The planform's S and AR come back out of WINGGEOM's integration (D-69.2:
    # the condition reports the stored planform, nothing else).
    wing = _trapezoid(area_ft2=200.0, ar=8.0, taper=0.4)
    vals = _props(Project(name="t", geometry=_geometry(wing)))
    assert math.isclose(vals["aspect_ratio"], 8.0, rel_tol=1e-3)
    assert math.isclose(vals["wing_area_s"], 200.0, rel_tol=1e-9)
    span = vals["span"]
    assert math.isclose(span, math.sqrt(8.0 * 200.0) * 12.0, rel_tol=1e-3)


def test_the_planform_reported_is_the_stored_wings():
    """G-69.2: the Appendix A airplane's own planform, not a trapezoid regenerated
    from scalars -- XLEMAC 63.62 (the strake-swept polyline's, p141) where the
    parametric block put it at 56.73."""
    from sloads import io as sloads_io
    from sloads.modules.wing_geometry import surface_properties

    ga = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "examples", "ga6_normal.project.json")
    project = sloads_io.load_project(ga)
    vals = _props(project)
    own = {v.key: v.value for v in surface_properties(project.geometry.by_name("wing")).values}
    assert vals["xle_mac_station_of_mac_le"] == own["xle_mac_station_of_mac_le"]
    assert math.isclose(vals["xle_mac_station_of_mac_le"], 63.62, abs_tol=0.01)
    assert math.isclose(vals["mac"], 69.246, rel_tol=1e-3)     # p141
    assert math.isclose(vals["aspect_ratio"], 6.095, rel_tol=1e-3)
    assert math.isclose(vals["wing_area_s"], own["total_area"] / 144.0, rel_tol=1e-12)
    title = configuration_properties(project)[0].title
    assert title == "Wing planform (WINGGEOM)"


def test_a_project_with_no_wing_surface_is_not_ready_by_name():
    with pytest.raises(MissingInputError, match="'wing' surface"):
        configuration_properties(Project(name="t", geometry=GeometryInput(parametric=LayoutInput())))


def test_stability_and_gear_present_when_data_given():
    layout = LayoutInput(root_waterline_z=40.0)
    # Step G6: h-tail area + 25%-MAC station (xt25 well aft -> positive derived arm).
    emp = EmpennageInput(htail=TailLoadsInput(htail_area_sqft=30.0, xt25=250.0))
    vals = _props(Project(name="t", geometry=_geometry(
        layout=layout, empennage=emp, landing_gear=_gear_geom(115.0, 20.0))))
    assert vals["horizontal_tail_volume_v_h"] > 0
    assert "neutral_point_pct_mac" in vals
    assert "tip_back_angle" in vals
    assert "overturn_turnover_angle" in vals


def test_the_overturn_angle_is_roskams_psi_by_hand():
    """Hand check of the overturn geometry (issue #362): Roskam, Airplane Design
    Pt IV Fig. 2.48a p. 76 (and Pt II Fig. 9.1a p. 219; Torenbeek Sec. 10.3.2
    pp. 352-353) -- psi is the angle at the ground between the CG's vertical and
    the line from the CG to the nose-wheel -> main-wheel ground line, i.e.
    ``atan(h_cg / d)`` with ``d = l_n sin(theta)``, ``theta = atan(t/2 / wheelbase)``.

    Nose at 10, mains at 110 in with a 60 in track, CG 80 in aft of the nose and
    40 in above the ground: theta = atan(0.3) = 16.699 deg, d = 80 sin(theta) =
    22.988 in, psi = atan(40 / 22.988) = 60.11 deg. Tip-back: atan(20 / 40) =
    26.57 deg. The guideline owners are ``constants`` (55 deg hard surface,
    never over 60; tip-back 15), and the note states them with their sources.
    """
    from sloads.constants import GEAR_OVERTURN_MAX_DEG, GEAR_OVERTURN_NEVER_DEG, GEAR_TIPBACK_MIN_DEG
    from sloads.modules.configuration import _gear_angles, gear_guideline_note

    gc = {"nose_x": 10.0, "main_x": 110.0, "track": 60.0, "ground_z": 0.0}
    tipback, overturn = _gear_angles(gc, 90.0, 40.0)
    theta = math.atan(30.0 / 100.0)
    assert theta == pytest.approx(math.radians(16.699), abs=1e-4)
    d = 80.0 * math.sin(theta)
    assert d == pytest.approx(22.988, abs=1e-3)
    assert overturn == pytest.approx(math.degrees(math.atan(40.0 / d)), rel=1e-12)
    assert overturn == pytest.approx(60.11, abs=0.01)
    assert tipback == pytest.approx(26.57, abs=0.01)
    # Lower CG, wider track: more stable, smaller psi.
    assert _gear_angles(gc, 90.0, 20.0)[1] < overturn
    assert _gear_angles({**gc, "track": 120.0}, 90.0, 40.0)[1] < overturn
    # Without a nose gear or track there is no psi.
    assert _gear_angles({**gc, "nose_x": 0.0}, 90.0, 40.0)[1] is None
    assert _gear_angles({**gc, "track": 0.0}, 90.0, 40.0)[1] is None

    assert (GEAR_TIPBACK_MIN_DEG, GEAR_OVERTURN_MAX_DEG, GEAR_OVERTURN_NEVER_DEG) == (15.0, 55.0, 60.0)
    note = gear_guideline_note()
    assert "Guidelines, not requirements" in note
    assert "overturn <= 55.00 deg" in note and "tip-back >= 15.00 deg" in note
    for source in ("Roskam Pt IV Fig. 2.48a p. 76", "Torenbeek Sec. 10.3.2", "Raymer 4th ed."):
        assert source in note, source
    assert "63" not in note


def test_the_gear_condition_states_the_guidelines():
    """Issue #362: the page's gear condition carries the guideline sentence."""
    from sloads.modules.configuration import configuration_properties

    conds = configuration_properties(_gear_project(_gear_layout()))
    gear = next(c for c in conds if c.title.startswith("Landing-gear"))
    assert "overturn <= 55.00 deg on a hard surface" in gear.note
    assert "~63" not in gear.note


def _gear_layout():
    return LayoutInput(root_waterline_z=40.0)


def _gear_project(layout, **kw):
    return Project(name="t", geometry=_geometry(
        layout=layout, landing_gear=_gear_geom(115.0, 20.0)), **kw)


def test_cg_estimate_falls_back_to_quarter_mac_without_mass():
    # Step D4.5: no Project.mass -> the pre-D4.5 25%-MAC / wing-waterline first cut.
    layout = _gear_layout()
    project = Project(name="t", geometry=_geometry(layout=layout))
    geom = _props(project)
    x_cg, z_cg, source = cg_estimate(project, layout, geom["mac"],
                                     geom["xle_mac_station_of_mac_le"])
    assert math.isclose(x_cg, geom["xle_mac_station_of_mac_le"] + 0.25 * geom["mac"])
    assert z_cg == layout.root_waterline_z
    assert source == "25% MAC estimate"


def test_cg_estimate_uses_mass_when_present():
    # Step D4.5 / design note 70 D-70.4: a Project.mass row is the true CG, and
    # the label names the case it belongs to.
    layout = _gear_layout()
    mass = MassResult(cases=[MassCase(name="aft gross", weight_lb=2000.0, cg_x=123.4, cg_z=56.7)])
    project = Project(name="t", geometry=_geometry(layout=layout), mass=mass)
    geom = _props(project)
    x_cg, z_cg, source = cg_estimate(project, layout, geom["mac"],
                                     geom["xle_mac_station_of_mac_le"])
    assert (x_cg, z_cg, source) == (123.4, 56.7, "Weight DB, aft gross")


def test_cg_estimate_names_the_ceiling_when_that_is_all_there_is():
    """D-70.4: a slice holding only the ceiling answers with it, *named* --
    never silently, which is what every reader did before note 70."""
    layout = _gear_layout()
    mass = MassResult(cases=[MassCase(name="ceiling", weight_lb=2000.0, cg_x=123.4, cg_z=56.7, ceiling=True)])
    project = Project(name="t", geometry=_geometry(layout=layout), mass=mass)
    geom = _props(project)
    assert cg_estimate(project, layout, geom["mac"], geom["xle_mac_station_of_mac_le"])[2] == (
        "Weight DB, database ceiling")


def test_gear_condition_label_reflects_cg_source():
    layout = _gear_layout()
    mass = MassResult(cases=[MassCase(name="aft gross", weight_lb=2000.0, cg_x=123.4, cg_z=56.7)])
    # The CG source rides in the *label* (display text); the key is stable (M4-9).
    with_mass = _labels(_gear_project(layout, mass=mass))
    without_mass = _labels(_gear_project(layout))
    assert "CG station (Weight DB, aft gross)" in with_mass
    assert "CG station (25% MAC estimate)" in without_mass
    assert _props(_gear_project(layout, mass=mass))["cg_station"] == 123.4


def test_gear_angles_are_drawn_per_cg_case_and_the_governing_case_is_named():
    """Design note 70 D-70.4 / G-70.5: one tip-back and overturn value per
    loading of record, the headline pair naming the governing case (minimum
    tip-back, maximum overturn), and the ceiling row never used as a CG while
    a case row exists."""
    layout = _gear_layout()
    rows = [MassCase(name="aft gross", weight_lb=2000.0, cg_x=110.0, cg_z=56.7),
            MassCase(name="fwd gross", weight_lb=2000.0, cg_x=95.0, cg_z=56.7),
            MassCase(name="ceiling", weight_lb=2600.0, cg_x=130.0, cg_z=60.0, ceiling=True)]
    project = _gear_project(layout, mass=MassResult(cases=rows))
    props = _props(project)
    labels = _labels(project)
    assert "Tip-back angle -- aft gross" in labels and "Tip-back angle -- fwd gross" in labels
    assert "Tip-back angle -- ceiling" not in labels
    assert props["tip_back_angle"] == min(props["tip_back_angle_case_1"], props["tip_back_angle_case_2"])
    assert props["tip_back_angle"] == props["tip_back_angle_case_1"]        # the aft CG governs
    assert "Tip-back angle, governing (aft gross)" in labels
    assert props["overturn_turnover_angle"] == max(
        props["overturn_turnover_angle_case_1"], props["overturn_turnover_angle_case_2"])
    assert props["cg_station"] in (110.0, 95.0)                               # a case, never 130.0


@pytest.mark.parametrize("name", ["atr42_300", "baron_58", "ga6_normal", "concept_regional_jet"])
def test_every_fixtures_gear_rows_name_a_case(name):
    """G-70.5 on the shipped fixtures: every per-case value row names its case
    and no headline value is drawn at the ceiling."""
    project = io.load_project(os.path.join(_ROOT, "examples", f"{name}.project.json"))
    cond = next(c for c in configuration_properties(project) if c.title.startswith("Landing-gear"))
    cases = {c.name for c in project.mass.cases if not c.ceiling}
    per_case = [v for v in cond.values if " -- " in v.label]
    assert per_case, name
    assert all(v.label.split(" -- ", 1)[1] in cases for v in per_case), name
    governing = [v for v in cond.values if "governing (" in v.label]
    assert governing and all(v.label.split("governing (")[1].rstrip(")") in cases for v in governing), name
    cg = next(v for v in cond.values if v.key == "cg_station")
    assert cg.value != next(c for c in project.mass.cases if c.ceiling).cg_x, name


#: The outline every ``component_stations`` test puts a body on: 300 in long
#: from the datum (design note 69 D-69.3: the length is the outline's own).
_OUTLINE = FuselageOutline(sections=[
    FuselageSection(x=0.0, width=10.0, height=10.0),
    FuselageSection(x=150.0, width=48.0, height=60.0),
    FuselageSection(x=300.0, width=8.0, height=8.0)])


def _full_project(empennage=None, landing_gear=None, fuselage=_OUTLINE):
    """A wing (root at FS 90), the wing placement, and a 300-in body."""
    layout = LayoutInput(datum_x=0.0, root_waterline_z=40.0)
    wing = _trapezoid(area_ft2=174.0, ar=6.0, taper=0.6, sweep_deg=2.0, le_root_x=90.0)
    return Project(name="t", geometry=GeometryInput(
        surfaces=[wing], parametric=layout, fuselage=fuselage,
        empennage=empennage, landing_gear=landing_gear))


def test_component_stations_wing_and_fuselage():
    # Step D4.3: approximate stations derived from the entered geometry.
    project = _full_project()
    layout = project.geometry.parametric
    stations = component_stations(project)
    wing_x, wing_y, wing_z = stations["wing"]
    assert 90.0 < wing_x < 90.0 + 60.0   # inside the root chord
    assert wing_y == 0.0 and wing_z == layout.root_waterline_z
    assert stations["fuselage"] == (150.0, 0.0, 40.0)   # datum + length/2


def test_component_stations_tail_stations_and_lumped_average():
    # Step G6: the h-/v-tail stations are the empennage 25%-MAC stations xt25/xv25.
    stations = component_stations(_full_project(
        _emp(h_area=30.0, v_area=18.0, xt25=270.0, xv25=265.0)))
    assert math.isclose(stations["h_tail"][0], 270.0)
    assert math.isclose(stations["v_tail"][0], 265.0)
    # Area-weighted average (h_area=30, v_area=18) sits between the two, closer to h.
    tail_x = stations["tail"][0]
    assert stations["v_tail"][0] < tail_x < stations["h_tail"][0]
    expected = (30.0 * 270.0 + 18.0 * 265.0) / 48.0
    assert math.isclose(tail_x, expected)


def test_component_stations_gear_and_lumped_average():
    # Step G6b: gear stations from the single-source axle geometry. _gear_geom puts the
    # ground line at WL 5, so gear_height = 40 - 5 = 35 and strut mid-height = 40 - 35/2.
    project = _full_project(None, _gear_geom(150.0, 30.0))
    layout = project.geometry.parametric
    stations = component_stations(project)
    gear_z = layout.root_waterline_z - 35.0 / 2.0
    assert stations["main_gear"] == (150.0, 0.0, gear_z)
    assert stations["nose_gear"] == (30.0, 0.0, gear_z)
    # Weight-weighted ~3:1 main:nose average for a single lumped "Landing gear" item.
    assert math.isclose(stations["landing_gear"][0], (3.0 * 150.0 + 1.0 * 30.0) / 4.0)
    assert math.isclose(stations["landing_gear"][2], gear_z)


def test_component_stations_omits_ungiven_components():
    # A bare wing-only project must not fabricate tail/gear/fuselage stations.
    stations = component_stations(_full_project(fuselage=None))
    assert set(stations) == {"wing"}


def test_component_stations_without_a_wing_omit_the_wing():
    # D-69.2: no integrable ``wing`` surface, no wing station -- never a guess.
    project = _full_project()
    project.geometry.surfaces = []
    assert set(component_stations(project)) == {"fuselage"}


def _tail_layout(tail_type=TailType.CONVENTIONAL, **overrides):
    kwargs = dict(datum_x=0.0, root_waterline_z=40.0, tail_type=tail_type)
    kwargs.update(overrides)
    return LayoutInput(**kwargs)


# h-tail semi-span 60 (span 120 = 10 ft), v-tail span 48 (4 ft) -- Step G6 empennage.
def _tail_e(**overrides):
    return _emp(h_semispan=60.0, v_span=48.0, **overrides)


def test_tail_planform_empty_when_no_empennage():
    # No empennage geometry -> nothing drawn (backward-compatible).
    layout = _tail_layout()
    assert layout.tail_type == TailType.CONVENTIONAL
    assert tail_planform(layout, None) == {}


def test_tail_planform_conventional_draws_h_and_v_tail_near_fuselage():
    layout = _tail_layout(TailType.CONVENTIONAL)
    panels = tail_planform(layout, _tail_e())
    assert set(panels) == {"h_tail", "v_tail"}
    # With no outline the fin root sits at the wing root waterline (design note
    # 69 D-69.3: the half body height the sketch used to add was the outline's
    # summary scalar, and there is no outline here).
    vtail_root_z = layout.root_waterline_z
    # No explicit h_tail_z -> conventional tail sits at the fuselage waterline.
    h_z = panels["h_tail"]["side"][0][1]
    assert math.isclose(h_z, layout.root_waterline_z)
    v_z0 = panels["v_tail"]["side"][0][1]
    assert math.isclose(v_z0, vtail_root_z)


def test_tail_planform_draws_elevator_and_rudder_when_hinge_areas_set():
    # Step G6: the elevator/rudder are drawn as the aft Saft/S chord band.
    layout = _tail_layout(TailType.CONVENTIONAL)
    panels = tail_planform(layout, _tail_e(e_aft=12.0, r_aft=6.0))
    assert "elevator" in panels and "rudder" in panels
    # Elevator band is aft of the h-tail LE (hinge -> TE).
    x_le = panels["h_tail"]["top"][0][0]
    x_hinge = panels["elevator"]["top"][0][0]
    assert x_hinge > x_le


def test_tail_planform_t_tail_places_h_tail_atop_fin():
    layout = _tail_layout(TailType.T_TAIL)
    panels = tail_planform(layout, _tail_e())
    vtail_root_z = layout.root_waterline_z
    v_span_in = 48.0
    h_z = panels["h_tail"]["side"][0][1]
    assert math.isclose(h_z, vtail_root_z + v_span_in)


def test_tail_planform_t_tail_respects_explicit_h_tail_z():
    layout = _tail_layout(TailType.T_TAIL, h_tail_z=25.0)
    panels = tail_planform(layout, _tail_e())
    h_z = panels["h_tail"]["side"][0][1]
    assert math.isclose(h_z, layout.root_waterline_z + 25.0)


def test_tail_planform_cruciform_places_h_tail_mid_fin():
    layout = _tail_layout(TailType.CRUCIFORM)
    panels = tail_planform(layout, _tail_e())
    vtail_root_z = layout.root_waterline_z
    v_span_in = 48.0
    h_z = panels["h_tail"]["side"][0][1]
    assert math.isclose(h_z, vtail_root_z + v_span_in * 0.5)


def test_tail_planform_v_tail_draws_two_diagonal_panels_not_h_v():
    layout = _tail_layout(TailType.V_TAIL)
    panels = tail_planform(layout, _tail_e())
    assert set(panels) == {"v_tail_left", "v_tail_right"}
    left_y = panels["v_tail_left"]["front"][1][0]
    right_y = panels["v_tail_right"]["front"][1][0]
    assert left_y < 0 < right_y
    assert math.isclose(left_y, -right_y)


def test_match_component_station_prefers_specific_over_lumped():
    stations = component_stations(_full_project(_emp(xt25=270.0, xv25=265.0),
                                                _gear_geom(150.0, 30.0)))
    assert match_component_station("Wing", stations) == stations["wing"]
    assert match_component_station("Fuselage", stations) == stations["fuselage"]
    assert match_component_station("Horizontal tail", stations) == stations["h_tail"]
    assert match_component_station("Vertical tail", stations) == stations["v_tail"]
    # WTESTIMA's single lumped "Tail" item -- must not accidentally match h_tail/v_tail.
    assert match_component_station("Tail", stations) == stations["tail"]
    assert match_component_station("Landing gear", stations) == stations["landing_gear"]
    assert match_component_station("Nacelle", stations) is None


def test_lra_overlay_puts_a_waterline_span_surface_in_the_side_view():
    """A fin/rudder LRA belongs in the Side view, unmirrored (0.8.2 walk).

    A vertical surface's polyline second coordinate is a waterline (the GA6 fin
    root is ``(240.912, 117.0)``), so drawing its LRA in the Top view puts the
    fin in the x-y plane, off past the wingtip — found at the 0.8.2 pre-release
    walk. And the frame decides, never ``symmetric``: ``baron_58`` sets
    ``symmetric=True`` on its fin, which mirrored about y=0 would hang a second
    fin below the airplane."""
    from sloads.models import SurfaceInput
    from sloads.modules.configuration import lra_overlays

    wing = SurfaceInput(name="wing", symmetric=True,
                        leading_edge=[(45.0, 0.0), (64.3, 46.5)],
                        trailing_edge=[(146.0, 0.0), (120.0, 46.5)])
    # The baron_58 trap: a fin marked symmetric.
    fin = SurfaceInput(name="vtail", symmetric=True,
                       leading_edge=[(240.9, 117.0), (277.0, 168.5)],
                       trailing_edge=[(295.0, 117.0), (293.0, 168.5)])
    rudder = SurfaceInput(name="rudder", symmetric=False,
                          leading_edge=[(292.9, 111.5), (275.8, 114.7)],
                          trailing_edge=[(295.0, 111.5), (293.0, 114.7)])
    by_name = {ov["name"]: ov for ov in lra_overlays([wing, fin, rudder])}

    assert by_name["wing"]["view"] == "top"
    assert min(by_name["wing"]["y"]) == -46.5, "a symmetric planform surface mirrors"
    for name in ("vtail", "rudder"):
        assert by_name[name]["view"] == "side", f"{name} spans waterline, not butt line"
        assert min(by_name[name]["y"]) >= 111.5, f"{name} must never mirror about y=0"


# ---- #539: a blank tail field the drawn tail supplies -----------------------

def test_a_blank_tail_field_the_drawn_tail_supplies_keeps_the_stability_estimate():
    """The stability estimate and the mass-station seed read the typed h-tail
    area and 25 %-MAC station raw, while the loads took a blank one from the
    drawn tail (design note 54 D-54.1): with the field blank the five stability
    rows vanished from the configuration file with no message (review of #537).
    Blank, the rows are the drawn tail's, within the oracle band of 0.1 % (the drawn
    tail against the typed number: 0.007 % at most on these two examples)."""
    import copy
    import json
    import warnings

    import sloads.modules  # noqa: F401
    from sloads import io, registry
    from sloads.modules.configuration import component_stations

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def run(raw):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            project = io.project_from_dict(copy.deepcopy(raw))
        result = registry.get("configuration")(project)
        rows = {(c.title, v.key or v.label): v.value
                for c in result.conditions for v in c.values}
        return project, rows

    for name in ("ga6_normal", "atr42_300"):
        with open(os.path.join(root, "examples", f"{name}.project.json"), encoding="utf-8") as fh:
            raw = json.load(fh)
        project, typed = run(raw)
        stability = [key for key in typed if "stability" in key[0].lower()]
        assert len(stability) == 5, name
        for field in ("htail_area_sqft", "xt25"):
            edited = copy.deepcopy(raw)
            edited["geometry"]["empennage"]["htail"][field] = 0.0
            blank_project, blank = run(edited)
            assert set(blank) == set(typed), (name, field)
            for key in stability:
                if isinstance(typed[key], float):
                    assert math.isclose(blank[key], typed[key], rel_tol=1e-3), (name, field, key)
            seeded = component_stations(blank_project)
            assert "h_tail" in seeded, (name, field)
            assert math.isclose(seeded["h_tail"][0], component_stations(project)["h_tail"][0],
                                rel_tol=1e-3), (name, field)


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
    raise SystemExit(1 if failed else 0)

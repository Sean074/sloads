"""Shared test input builders (M4-12a).

These used to live in ``test_engine.py``, which seven other test modules then
imported -- making a test module double as a library and coupling unrelated
suites to ``test_engine``'s import side effects. They are plain builders here;
no test module imports another test module. Lookup helpers live next door in
:mod:`helpers`.

Both examples are the manual's worked engine inputs (Reference 1 Appendix A
p229 for the reciprocating case); the figures they are asserted against stay in
the tests that use them, with their page citations.
"""

import copy
import os

from sloads import (
    AeroCoeffSet,
    EngineInput,
    EngineType,
    FlapsDownSectionInput,
    Rotor,
    RotorType,
    io,
)


def io520bb() -> EngineInput:
    """The reciprocating worked example (Continental IO-520-BB).

    Every value is the input block Appendix A prints on p229, including both CG
    waterlines: ``ENGINE CG 22, 0, 92`` and ``PROPELLER CG -10, 0, 100``, which
    reproduce the printed combined CG ``17.91, 0, 93.022`` exactly. They were
    entered wrong until 2026-09-07 -- the propeller's ``x`` in the engine's ``z``
    slot and the printed *combined* ``z`` in the propeller's -- because only the
    ``x`` was ever checked against the page (note 44 §20, OR-170).
    """
    return EngineInput(
        engine_designation="CONTINENTAL IO-520-BB",
        prop_designation="HARTZELL",
        engine_type=EngineType.RECIPROCATING,
        limit_load_factor=3.8,
        engine_weight_lb=505,
        engine_cg=(22.0, 0.0, 92.0),
        prop_weight_lb=74,
        prop_diameter_in=84,
        prop_blades=3,
        takeoff_rpm=2700,
        max_cont_rpm=2500,
        prop_cg=(-10.0, 0.0, 100.0),
        takeoff_hp=285,
        max_cont_hp=265,
        cylinders=6,
    )


def turboprop() -> EngineInput:
    """A turboprop input exercising all six conditions (uses manual's gyro example)."""
    return EngineInput(
        engine_designation="PT6",
        prop_designation="HARTZELL",
        engine_type=EngineType.TURBOPROP,
        limit_load_factor=3.8,
        engine_weight_lb=400,
        engine_cg=(20.0, 0.0, 0.0),
        prop_weight_lb=50,
        prop_diameter_in=101,
        prop_blades=4,
        takeoff_rpm=2200,
        max_cont_rpm=2200,
        prop_cg=(-10.0, 0.0, 0.0),
        max_engine_torque=1970,
        cruise_torque=1800,
        hub_weight_lb=0.0,
        stop_time_s=0.3,
        rotors=[
            Rotor(diameter_in=10, weight_lb=19.34, max_rpm=-33750, rotor_type=RotorType.TURBINE),
            Rotor(diameter_in=9, weight_lb=15.66, max_rpm=33000, rotor_type=RotorType.TURBINE),
        ],
    )


def unrecovered_turboprop():
    """The ATR with its rudder throw cut to 8 deg and no pilot feather: VC and
    VD still recover, VS does not -- the constructed non-recovering 23.367 case
    the OR-174 / G-66.11 / #333 gates exercise since #389 gave the shipped ATR
    the airplane's own fin (125.5 sq ft) and every shipped march recovers. The
    feather is blanked because with it (design note 74 D-74.3) VS recovers at
    any rudder throw that keeps VC recovering."""
    import os
    from dataclasses import replace

    from sloads import io
    examples = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
    project = io.load_project(os.path.join(examples, "atr42_300.project.json"))
    emp = project.geometry.empennage
    project.geometry.empennage = replace(emp, vtail=replace(emp.vtail, rudder_deflection_deg=8.0))
    project.engines = [replace(e, feather_travel_time_s=None) for e in project.engines]
    return project


#: Appendix A's landing section data for the wing, as printed ([MCMASTER-1996]): angles p. 173, drag and moment p. 175.
APPENDIX_A_LANDING_SECTION = FlapsDownSectionInput(
    twist=[(0.0, 20.0), (46.5, 19.577), (109.279, 19.028), (109.28, 4.028), (201.0, 1.9)],
    profile_drag=[(0.0, 0.04), (109.279, 0.04), (109.28, 0.01), (201.0, 0.01)],
    section_cm=[(0.0, -0.45), (109.279, -0.45), (109.28, -0.03), (201.0, -0.03)])

#: The landing coefficient set, p. 179.
APPENDIX_A_LANDING = AeroCoeffSet(
    name="LANDING", lift=(1.089965, 0.080358, 0.0, 0.0, 0.0),
    drag=(0.072334, 0.001716, 0.053644, 0.0, 0.0),
    moment=(-0.280453, 0.004128, 0.0, 0.0, 0.0),
    stall_cl=1.59, neg_stall_cl=-0.41, flaps_down=True)


def example(name):
    """A shipped example project, loaded fresh."""
    return io.load_project(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                        "examples", f"{name}.project.json"))


def clean_project(name="ga6_normal"):
    """An example with its landing data removed: the project as it was before design
    note 89 gave it any."""
    p = example(name)
    p.aero_coeffs.flaps_down = None
    p.aero.by_name("wing").flaps_down = None
    return p


def landing_project():
    """``ga6_normal`` with Appendix A's landing data entered: the airplane of pp. 171-197."""
    p = example("ga6_normal")
    p.aero_coeffs.flaps_down = copy.deepcopy(APPENDIX_A_LANDING)
    p.aero.by_name("wing").flaps_down = copy.deepcopy(APPENDIX_A_LANDING_SECTION)
    return p


def manual_wing_cases(project):
    """The resolved wing cases of ``project`` with the values the manual's user
    typed at WINGINER's and NETLOADS' prompts (Reference 1 Appendix A): case 22
    PHAA at CL 1.52 and 117.4 KEAS (p. 207) with Nz -3.8 and Nx +0.6065 (p. 222),
    case 138 TORS at CL 0.47 and 170 KEAS with Nz -2.54 and Nx -0.1318 (p. 221).

    The oracle's input (#527, design note 92 D-92.7): a project enters a wing
    case by name and the program computes it at the V-n point, so a figure
    printed in Appendix A is scored on these cases, handed to ``build_net_loads``
    and ``build_wing_inertia`` as ``cases``. ``test_wing_case_derivation.py``
    bounds how far the derived values sit from these.
    """
    from dataclasses import replace

    from sloads.modules.wing_inertia import resolve_wing_cases

    typed = {"PHAA": dict(nz=-3.8, nx=0.6065, cl=1.52, v_eas_kt=117.4),
             "TORS": dict(nz=-2.54, nx=-0.1318, cl=0.47, v_eas_kt=170.0)}
    return [replace(c, **typed.get(c.name, {}))
            for c in resolve_wing_cases(project, project.wing_mass)]


def on_half_chord(project):
    """``project`` with its wing panel rows entered where WINGINER models the panel:
    on the 50 % chord line, at the strip table's own mass centre (Reference 1 Ch 13
    p. 91). The oracle's input (#508): a figure printed in Appendix A, or computed on
    that model, is scored on this project, and the delivered one against it plus the
    shift the entered rows make. Returns the project, changed in place.
    """
    from sloads.derived_geometry import wing_plane
    from sloads.mass_distribution import panel_weight, wing_parts
    from sloads.mass_points import panel_centroid
    from sloads.models import WingCarriage
    from sloads.wing_panel import panel_shape

    wm = project.wing_mass
    shape = panel_shape(project.geometry.by_name(wm.surface), wm,
                        *wing_plane(project, wm.surface), panel_weight(project))
    x, z = panel_centroid(shape)
    names = {it.name for it in wing_parts(project.weight.items, project, WingCarriage.PANEL)}
    for item in project.weight.items:
        if item.name in names:
            item.x, item.z = x, z
    return project

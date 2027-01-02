"""Wing inertia loads (Step C3): WINGINER port.

Oracle-locked against the Appendix A "Wing Inertia Loads" worked example
(p217-221): the iterated root/tip area density and the unit + combined inertia
distributions along the 25% chord. The math is faithful to WINGINER.BAS, so these
match the manual's printed integers; small quantities use an absolute floor.

Reference: WINGINER.BAS (Appendix C p455-458), Ref 1 Ch 13; Appendix A p217-221.
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sloads import Project, WingLoadCase, io
from sloads import mass_distribution as md
from sloads.derived_geometry import wing_plane
from sloads.models import MassComponent, MassItem, WingCarriage
from sloads.modules import wing_inertia as wi
from sloads.modules.wing_inertia import inertia_units, wing_inertia_distribution

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
_GA = os.path.join(_EXAMPLES, "ga6_normal.project.json")


def _units():
    """``(surface, wing-mass slice, unit distributions)`` for the ga6 wing.

    The wing plane comes from :func:`wing_plane` (note 33): it is the parametric
    wing's, not a copy carried on the wing-mass slice, so a test cannot state one
    plane while the calc uses another.
    """
    p = io.load_project(_GA)
    geom = p.geometry.by_name("wing")
    # The panel weight is the item database's since design note 63 (half the
    # WING-tagged PANEL items: 330 / 2 = 165 lb, Appendix A's entered value).
    return (geom, p.wing_mass,
            inertia_units(geom, p.wing_mass, *wing_plane(p, p.wing_mass.surface),
                          panel_weight_lb=md.panel_weight(p)))


def _ga6_plane():
    return wing_plane(io.load_project(_GA), "wing")


def _close(a, e, rel=1e-3, abs_=2.0):
    return math.isclose(a, e, rel_tol=rel, abs_tol=abs_)


def test_root_tip_density_match_appendix_a():
    _, _, u = _units()
    assert math.isclose(u.density_root, 2.213, abs_tol=0.002)   # lb/ft^2, p217
    assert math.isclose(u.density_tip, 2.102, abs_tol=0.002)


def test_unit_vertical_distribution_matches_appendix_a():
    geom, wm, u = _units()
    r = wing_inertia_distribution(WingLoadCase("1001", nz=-1.0, nx=0.0), u)
    root = r.stations[0]
    assert _close(root.sz, -167)        # cumulative panel mass, p220
    assert _close(root.mxx, -16158)
    assert _close(root.myy, 4482)


def test_unit_drag_distribution_matches_appendix_a():
    geom, wm, u = _units()
    r = wing_inertia_distribution(WingLoadCase("1002", nz=0.0, nx=1.0), u)
    root = r.stations[0]
    assert _close(root.sx, 167)
    assert _close(root.mzz, 16158)
    assert _close(root.myy, 1698)


def test_unit_roll_distribution_matches_appendix_a():
    geom, wm, u = _units()
    r = wing_inertia_distribution(WingLoadCase("1003", unbal_moment=-100000), u)
    tip = r.stations[-1]
    assert _close(tip.fz, -30, abs_=1.5)   # FZ = W*Y*1e5/Iwxx, p220
    assert _close(tip.sz, -30, abs_=1.5)
    assert _close(tip.myy, 337, abs_=2.0)


def test_combined_torsion_case_matches_appendix_a():
    # Case 138 TORS: Nz -2.54, Nx -0.1318, no roll (p221).
    geom, wm, u = _units()
    r = wing_inertia_distribution(WingLoadCase("138", nz=-2.54, nx=-0.1318), u)
    root = r.stations[0]
    assert _close(root.sz, -423)
    assert _close(root.sx, -22, abs_=2.0)
    assert _close(root.mxx, -41041)
    assert _close(root.myy, 11161)
    assert _close(root.mzz, -2130)


#: Appendix A p. 220, WINGINER's unit cases at the root (BL 5.03): case 1001 (NZ = -1)
#: and case 1002 (NX = +1), as (SZ, MXX, MYY, MZZ).
_UNIT_NZ_M1_ROOT = (-167.0, -16158.0, 4482.0, 0.0)
_UNIT_NX_P1_ROOT = (0.0, 0.0, 1698.0, 16158.0)


def test_the_derived_wing_cases_reproduce_pages_221_222_and_226():
    """**#530 row 6, end to end.** The test above types case 138's Nz and Nx, and
    ``tests/test_wing_case_derivation.py`` holds the derived route to the typed values
    (0.5 %, 5 %). Here the derived route, the one every project without typed wing
    cases takes, goes to the pages: ``build_net_loads`` with no ``cases`` on the
    project with its wing panel on the 50 % chord (``fixtures.on_half_chord``, #508).

    Every gap is the V-n point's own factors against the ones the manual's user typed
    (TORS Nz -2.5343 for -2.54, -0.22 %; Nx -0.12844 for -0.1318, -2.6 %; PHAA Nx
    +0.6097 for +0.6065, +0.5 %) and, for the air, the point's CL 1.5188 / 117.45 kt
    for the typed 1.52 / 117.4. So WINGINER on the derived factors is scored against
    p. 221 carried by the factor ratio, and against the unit cases of p. 220, at
    ±0.1 %; the raw page figures are scored with the factor's band."""
    from fixtures import on_half_chord

    from sloads.modules.net_loads import build_net_loads

    loads = build_net_loads(on_half_chord(io.load_project(_GA)))
    tors = next(r for r in loads.wing_inertia if r.case == "TORS")
    root = tors.stations[0]
    nz_ratio, nx_ratio = tors.nz / -2.54, tors.nx / -0.1318
    assert math.isclose(tors.nz, -2.54, rel_tol=3e-3)  # band: the V-n point's Nz, -2.5343; the page's -2.54 is the user's typed 2 dp figure
    assert math.isclose(tors.nx, -0.1318, rel_tol=3e-2)  # band: the V-n point's Nx, -0.12844: a small difference of larger numbers (-DX/W)
    # p. 221, case 138 at the root, carried by the factor ratio: SZ and MXX follow Nz
    # alone, MZZ and SX follow Nx alone (p. 220's unit cases).
    assert _close(root.sz, -423 * nz_ratio)
    assert _close(root.mxx, -41041 * nz_ratio)
    assert _close(root.mzz, -2130 * nx_ratio)
    assert _close(root.sx, -22 * nx_ratio)
    # MYY mixes both: -Nz x (case 1001) + Nx x (case 1002), p. 220.
    myy = -tors.nz * _UNIT_NZ_M1_ROOT[2] + tors.nx * _UNIT_NX_P1_ROOT[2]
    assert _close(root.myy, myy)
    # The page itself, with the factors' band.
    assert _close(root.sz, -423, rel=3e-3)  # band: Nz -0.22 % (above)
    assert _close(root.mxx, -41041, rel=3e-3)  # band: Nz -0.22 % (above)
    assert _close(root.myy, 11161, rel=3e-3)  # band: Nz -0.22 %, Nx -2.6 % on the 2 % of MYY it carries
    assert _close(root.mzz, -2130, rel=3e-2)  # band: Nx -2.6 % (above)

    # NETLOADS p. 226, case 138 at the root: the net follows the same factors.
    net = next(r for r in loads.wing_net if r.case == "TORS").stations[0]
    assert _close(net.fz, 328) and _close(net.fx, 9)
    assert _close(net.sz, 3823) and _close(net.sx, 40)
    assert _close(net.mxx, 282393) and _close(net.myy, -46283)
    assert _close(net.mzz, 1842, rel=3e-2)  # band: +46 lb-in: the inertia MZZ +54 with Nx -2.6 %, the air MZZ -6 with CL 0.4701 for 0.47, and the typed-input run's own -3

    # NETLOADS p. 222, case 22 PHAA at the root.
    phaa = next(r for r in loads.wing_net if r.case == "PHAA").stations[0]
    assert _close(phaa.fx, -68) and _close(phaa.fz, 466)
    assert _close(phaa.sz, 5837) and _close(phaa.mxx, 455555)
    assert _close(phaa.myy, -60940, rel=2e-3)  # band: AIRLOADS' q = V^2/295 puts the air 0.080 % up; the net amplifies it by |air|/|net| = 1.30 (test_net_loads_case22_matches_appendix_a)
    assert _close(phaa.sx, -1025, rel=3e-3)  # band: the air SX moves +1.3 lb with CL 1.5188 / 117.45 kt for 1.52 / 117.4, the inertia SX +0.5 with Nx +0.5 %
    assert _close(phaa.mzz, -81483, rel=3e-3)  # band: +225 lb-in: the air MZZ +106 with the point's CL and V, the inertia MZZ +53 with Nx +0.5 %, and the typed-input run's own +66 (inside ±0.1 %)


def test_an_empty_panel_weight_gives_an_empty_panel():
    """No panel weight entered -> no panel mass, never a negative one (F-C5).

    The BASIC density iteration has no fixed point at a zero target -- its +/-1%
    acceptance band is empty there -- so it walked the area density down through
    zero and returned *negative* strip masses (-0.108 lb integrated on this
    fixture): a sign-flipped wing, which then scaled into the balanced case as a
    sign-flipped inertia set. Zero in, zero out.
    """
    geom, wm, _ = _units()
    u = inertia_units(geom, wm, *_ga6_plane(), panel_weight_lb=0.0)
    assert u.w == [0.0] * len(u.w)
    assert u.density_root == 0.0 and u.density_tip == 0.0


def test_inboard_strips_carry_no_panel_mass():
    # Strips inboard of the rib (BL 23) have zero panel weight (WINGINER.BAS 770).
    geom, wm, u = _units()
    r = wing_inertia_distribution(WingLoadCase("v", nz=1.0), u)
    assert r.stations[0].fz == 0.0     # Y = 5.025 < 23
    assert r.stations[1].fz == 0.0     # Y = 15.075 < 23


def test_concentrated_weight_adds_inboard_shear():
    # A concentrated weight adds its full load to the shear at every inboard
    # station. Since design note 63 a concentrated mass is a WING item row of
    # carriage POINT (D-63.3), handed to the fold as the case's point list.
    from sloads import WingMassInput
    geom, _, _ = _units()
    plane = _ga6_plane()
    wm = WingMassInput(tip_root_density_ratio=0.95, inboard_rib_y=23)
    base = wing_inertia_distribution(
        WingLoadCase("v", nz=1.0), inertia_units(geom, wm, *plane, panel_weight_lb=165))
    store = MassItem("store", 100.0, x=83.0, y=100.0, z=87.0,
                     component=MassComponent.WING, carriage=WingCarriage.POINT)
    withcw = wing_inertia_distribution(
        WingLoadCase("v", nz=1.0),
        inertia_units(geom, wm, *plane, panel_weight_lb=165, point_masses=[store]))
    # Root shear rises by the full 100 lb; a station outboard of the weight is unchanged.
    assert math.isclose(withcw.stations[0].sz - base.stations[0].sz, 100.0, abs_tol=1e-6)
    assert math.isclose(withcw.stations[-1].sz, base.stations[-1].sz, abs_tol=1e-6)
    assert [pl.name for pl in withcw.point_loads] == ["store"]


def test_the_fold_scales_the_shape_rather_than_re_iterating_it():
    """D-63.6: the panel shape is built once at the project panel and each case
    scales it. At the shape's own target the scale is exactly 1.0 -- the strips
    are the same objects' values, which is what keeps Appendix A bit-for-bit --
    and at half the target every strip is exactly half, not the +-1 % band the
    iteration would land in on its own."""
    geom, wm, u = _units()
    shape = wi.panel_shape(geom, wm, *_ga6_plane(), 165.0)
    same = wi.fold_units(shape, 165.0)
    assert same.w == u.w
    half = wi.fold_units(shape, 82.5)
    assert half.w == [w * 0.5 for w in u.w]
    assert half.density_root == u.density_root, "the densities are the shape's"


def test_run_requires_wing_mass_slice():
    try:
        wi.run(Project(name="no-wing-mass"))
    except ValueError:
        return
    raise AssertionError("expected ValueError when the wing_mass slice is missing")


def test_run_produces_one_condition_per_case():
    result = wi.run(io.load_project(_GA))
    assert result.module == "wing_inertia"
    assert len(result.conditions) == 3   # PHAA / TORS / ACRL


def test_every_station_carries_the_strips_outboard_of_it():
    """**Closure gate (#406).** Statics at every cut: the inertia shear at a
    station is ``nz`` times the strip weights at and outboard of it, and its
    bending moment is the same weights times their arms from the station --
    summed here directly, not cumulated as WINGINER does. The strip weights
    sum to the entered panel weight within the band WINGINER's own density
    iteration converges to (1 %, D-63.6).
    """
    _, _, u = _units()
    assert math.isclose(math.fsum(u.w), 165.0, rel_tol=0.01)  # band: WINGINER's density iteration converges to 1 % of the entered panel (D-63.6)
    for nz in (1.0, 3.8):
        stations = wing_inertia_distribution(WingLoadCase("v", nz=nz), u).stations
        for st in stations:
            out = [(w, y) for w, y in zip(u.w, u.ye) if y >= st.y - 1e-9]
            shear = nz * math.fsum(w for w, _ in out)
            bending = nz * math.fsum(w * (y - st.y) for w, y in out)
            assert math.isclose(st.sz, shear, rel_tol=1e-9, abs_tol=1e-9), st.y
            assert math.isclose(st.mxx, bending, rel_tol=1e-9, abs_tol=1e-6), st.y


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

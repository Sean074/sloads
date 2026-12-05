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

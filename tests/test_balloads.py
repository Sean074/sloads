"""BALLOADS verification utility (Step C11): cross-check of FLTLOADS' approximate
balancing-tail CP against SELECT's rational recomputation.

Oracle: Reference 1 Ch 9 case-202 hand-calc -- the up balancing tail load with
flaps retracted is LT = 519.845 lb (LT25 +907.62, LT50 -387.78, elevator
deflection -5.39 deg, CP 6.35% tail MAC). BALLOADS reuses select.htail_balance,
so its per-condition split must equal SELECT's selected balancing loads exactly.

Reference: BALLOADS.BAS (Appendix C p497), Ref 1 Ch 8-9; Appendix A
"Critical Horiz Tail Loads".
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sloads import Project, SelectInput, TailLoadsInput, io
from sloads.modules import balloads, select

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
_GA = os.path.join(_EXAMPLES, "ga6_normal.project.json")

# Appendix A "General input for calculation of horiz tail loads" (6-place report);
# same fixture as tests/test_select.py.
_TAIL = TailLoadsInput(
    tail_incidence_deg=2.0, wing_zero_lift_cruise_deg=3.988146,
    aspect_ratio_wing=6.095, aspect_ratio_htail=4.017, htail_area_sqft=36.944,
    elevator_effectiveness=0.614, xt25=261.027, xt50=270.357,
    elevator_te_up_deg=30.0, elevator_te_down_deg=20.0, elevator_area_sqft=16.403,
    elevator_fwd_hinge_sqft=1.639, elevator_aft_hinge_sqft=14.792,
    wing_lift_slope_per_rad=4.605,  # LF 26.522 ft lives on geometry.empennage (v55)
)


def _ga6() -> Project:
    p = io.load_project(_GA)  # the Appendix A altitude set is the fixture's own since #164
    p.select_input = SelectInput(full_down_aileron_deg=15.0, basic_airfoil_cm=-0.03)
    p.tail_loads = _TAIL
    return p


def test_case_202_up_balancing_load():
    """The largest up balancing load (case 202) matches the Ch 9 hand-calc."""
    rows = balloads.verify_balancing(_ga6())
    up = max(rows, key=lambda r: r["LT"])
    # DEVIATION, registered: 02_approved_corrections.md, closed-form planform
    # integration (2026-08-30). WINGGEOM's printed figures are its own 20-strip
    # sum; integrating the piecewise-linear planform exactly moves the wing MAC
    # by 0.042 %, which this balance amplifies. The printed value stays the
    # citation and the tolerance carries the registered deviation.
    assert math.isclose(up["LT"], 519.845, rel_tol=4e-3), up["LT"]  # band: +0.34 %; wing MAC +0.22 (approved); the rest is FLTLOADS' stall band on the STALL +N point (test_select.test_case_202_closes_on_the_manuals_own_inputs)
    assert math.isclose(up["LT25"], 907.62, rel_tol=1e-3), up["LT25"]
    assert math.isclose(up["LT50"], -387.78, rel_tol=5e-3), up["LT50"]  # band: -0.46 %; wing MAC -0.33 (approved); the rest is FLTLOADS' stall band on the STALL +N point (test_select.test_case_202_closes_on_the_manuals_own_inputs)
    assert math.isclose(up["DELTA"], -5.39, abs_tol=0.01), up["DELTA"]  # band: the exact dynamic-pressure constant (295.237 against the listing's 295): on Ch 9's own inputs with V^2/295 this is -5.3876 (test_select.test_case_202_closes_on_the_manuals_own_inputs)
    # Same registered deviation: CP moves 6.35 -> 6.50 % of tail MAC.
    assert math.isclose(up["CP"], 6.35, abs_tol=0.16), up["CP"]  # band: +0.15 points: CP is (25 LT25 + 50 LT50)/LT, two terms that nearly cancel; 6.360 on Ch 9's own inputs with V^2/295, +0.03 the exact q constant, +0.11 the STALL +N point and the approved wing MAC


def test_the_shipped_project_s_balancing_loads_are_the_printed_ones():
    """**#530 row 3, end to end.** The two tests above hand BALLOADS a built
    ``TailLoadsInput``; here ``examples/ga6_normal.project.json`` goes in as shipped
    and the largest up and down balancing loads are scored against the Ch 9 case-202
    hand calculation (LT 519.845, LT25 907.62, LT50 -387.78, elevator -5.39 deg, CP
    6.35 %) and Appendix A p. 195 (up 519.85, down -613.92), with the bands the
    typed-input test states."""
    rows = balloads.verify_balancing(io.load_project(_GA))
    up = max(rows, key=lambda r: r["LT"])
    dn = min(rows, key=lambda r: r["LT"])
    assert math.isclose(up["LT25"], 907.62, rel_tol=1e-3), up["LT25"]
    assert math.isclose(up["LT"], 519.845, rel_tol=4e-3), up["LT"]  # band: +0.34 %; wing MAC +0.22 (approved); the rest is FLTLOADS' stall band on the STALL +N point (test_select.test_case_202_closes_on_the_manuals_own_inputs)
    assert math.isclose(up["LT50"], -387.78, rel_tol=5e-3), up["LT50"]  # band: -0.46 %; wing MAC -0.33 (approved); the rest is FLTLOADS' stall band on the STALL +N point
    assert math.isclose(up["DELTA"], -5.39, abs_tol=0.01), up["DELTA"]  # band: the exact dynamic-pressure constant (295.237 against the listing's 295)
    assert math.isclose(up["CP"], 6.35, abs_tol=0.16), up["CP"]  # band: +0.15 points: CP is (25 LT25 + 50 LT50)/LT, two terms that nearly cancel (test_case_202_up_balancing_load)
    assert math.isclose(dn["LT"], -613.92, rel_tol=2e-3), dn["LT"]  # band: -0.19 %, wing MAC (approved)


def test_matches_select_balancing():
    """BALLOADS reuses select.htail_balance, so the rational up/down balancing
    loads equal SELECT's selected BAL RETRACTED conditions exactly."""
    project = _ga6()
    rows = balloads.verify_balancing(project)
    sel = {c.label: c for c in select.select_htail_balancing(project)}
    up = max(rows, key=lambda r: r["LT"])
    dn = min(rows, key=lambda r: r["LT"])
    assert math.isclose(up["LT"], sel["BAL UP RETRACTED"].loads[0].value, rel_tol=1e-9)
    assert math.isclose(dn["LT"], sel["BAL DN RETRACTED"].loads[0].value, rel_tol=1e-9)


def test_rational_station_confirms_approx_xtc():
    """The rational CP station sits within ~1 in of FLTLOADS' assumed XTC (the
    verification BALLOADS exists to perform)."""
    project = _ga6()
    project.flight_loads.xtc = _TAIL.xt25 + (6.35 - 25.0) * (_TAIL.xt50 - _TAIL.xt25) / 25.0
    up = max(balloads.verify_balancing(project), key=lambda r: r["LT"])
    assert abs(up["DXT"]) < 1.0


def test_run_emits_conditions():
    res = balloads.run(_ga6())
    assert res.module == "balloads"
    assert res.conditions
    assert all(c.far_reference == "23.421" for c in res.conditions)


def test_a_blank_wing_aspect_ratio_derives_from_the_planform():
    """Note 36 OV-1 in BALLOADS: a blank ``aspect_ratio_wing`` (and lift
    slope) derives from the planform exactly as SELECT's own balancing does.
    Until #260 (2026-09-21) this module handed the raw record to the downwash
    term, which divides by ARW unguarded -- the first fixture to blank its
    typed copy (the ATR) hit a bare ``ZeroDivisionError``."""
    from sloads.derived_geometry import wing_aspect_ratio
    from sloads.modules.select import wing_lift_slope_per_rad

    p = _ga6()
    p.tail_loads.aspect_ratio_wing = wing_aspect_ratio(p)
    p.tail_loads.wing_lift_slope_per_rad = wing_lift_slope_per_rad(p)
    typed = balloads.verify_balancing(p)
    p.tail_loads.aspect_ratio_wing = 0.0
    p.tail_loads.wing_lift_slope_per_rad = 0.0
    derived = balloads.verify_balancing(p)
    assert len(derived) == len(typed) and derived
    # Blank derives exactly the owner's number: typing that number is the identity.
    for a, b in zip(typed, derived):
        assert a["LT"] == b["LT"] and a["ELEV"] == b["ELEV"], a["point"]


def test_the_rational_load_at_its_own_station_closes_the_pitching_moment():
    """**Closure gate (#406).** At every flaps-retracted V-n point, the rational
    tail load ``LT`` acting at the station its own split places it (``XT``)
    zeroes the airplane's pitching moment about the CG: the wing-fuselage
    moment, the wing lift and drag transferred from the wing reference, and the
    tail. The moment is rebuilt here from the V-n point, the CG case and the wing
    reference -- quantities BALLOADS reads but does not produce -- so a load
    and station that agree with the page but not with each other fail.
    """
    from sloads.cg_cases import flight_cases
    from sloads.derived_geometry import require_wing_reference

    project = _ga6()
    wr = require_wing_reference(project)
    cgs = {c.name: c for c in flight_cases(project)}
    rows = balloads.verify_balancing(project)
    assert rows
    for row in rows:
        pt, cg = row["point"], cgs[row["point"].cg]
        wing = pt.m_wf + pt.lzw * (cg.xcg - wr.xw) - pt.dx * (cg.zcg - wr.zw)
        tail = row["LT"] * (row["XT"] - cg.xcg)
        assert math.isclose(wing, tail, rel_tol=1e-9, abs_tol=1e-6), (pt.condition, pt.cg)


if __name__ == "__main__":
    test_case_202_up_balancing_load()
    test_the_shipped_project_s_balancing_loads_are_the_printed_ones()
    test_matches_select_balancing()
    test_rational_station_confirms_approx_xtc()
    test_run_emits_conditions()
    print("ok")

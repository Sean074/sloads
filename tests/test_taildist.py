"""Chordwise tail-load distribution (Step C7): TAILDIST.BAS port + AIRLOAD4.

The FAR23 path is oracle-locked against the Appendix A "Chordwise Distribution of
Tail Loads" report (p237/p245). TAILDIST resolves SELECT's critical tail loads
(``LT25`` at 25% MAC, ``LT50`` at 50% MAC) into a five-station chordwise pressure
profile: the additive (angle-of-attack) distribution (4× the average pressure at
the leading edge, the average at the quarter chord, zero at the trailing edge)
plus the camber distribution (a trapezoid symmetric about the 50% chord). The
program works in the half (LH) tail area with both-sides loads; folding the two
factors of two together gives the unified ``LT/S`` form on the full surface area
the suite stores (TAILDIST.BAS subroutine 3000).

AIRLOAD4 (Ref 1 Ch 12) redistributes the additive Schrenk span load for sweepback
(``(c·cl/cmac)_Λ = (c·cl/cmac)_0 − (1−2y/b)·2(1−cosΛ)``); it reduces exactly to
AIRLOADS at zero sweep / low Mach.

Reference: TAILDIST.BAS (Appendix C subroutine 3000), Ref 1 Ch 10 p82-84; oracle
Appendix A p237 (13 horizontal conditions) / p245 (4 vertical conditions).
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dataclasses import replace

from sloads import AeroSurfaceInput, SurfaceInput, io
from sloads.modules.airloads import schrenk_distribution, use_airload4
from sloads.modules.select import build_critical
from sloads.modules.taildist import (
    build_tail_chordwise,
    chordwise_pressures,
    run,
)

REL = 1e-3  # ±0.1%
ABS = 5e-4  # half the last digit: stations print to 3 decimals and some are ~0

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
_GA = os.path.join(_EXAMPLES, "ga6_normal.project.json")

# Appendix A horizontal tail (full both-sides areas in sq in, full span in in):
# AREA 2660 / ELEVATOR AFT-OF-HL 1065 / SEMI-SPAN 73.1 (the report's LH figures).
_HT_AREA = 2660.0 * 2.0
_HT_AFT = 1065.0 * 2.0
_HT_SPAN = 73.1 * 2.0

# Appendix A "Chordwise Distribution ... Horizontal Tail" p237: per condition
# (LT25, LT50, [PSI(X1..X5)]).
_HT_ORACLE = [
    (907.62, -387.77, [0.682, 0.095, 0.000, 0.015, -0.030]),
    (217.58, -831.50, [0.164, -0.122, 0.000, -0.228, -0.239]),
    (-34.76, -62.09, [-0.026, -0.019, 0.000, -0.025, -0.023]),
    (-532.85, -496.12, [-0.401, -0.197, 0.000, -0.236, -0.209]),
    (-51.60, -1227.79, [-0.039, -0.250, 0.000, -0.393, -0.390]),
    (65.04, 1072.70, [0.049, 0.222, 0.000, 0.346, 0.343]),
    (-458.46, -218.34, [-0.345, -0.129, 0.000, -0.137, -0.114]),
    (700.30, 87.48, [0.527, 0.149, 0.000, 0.133, 0.098]),
    (843.46, 65.04, [0.634, 0.171, 0.000, 0.147, 0.105]),
    (-1186.70, -106.00, [-0.892, -0.244, 0.000, -0.212, -0.152]),
    (-478.67, 3.52, [-0.360, -0.089, 0.000, -0.071, -0.047]),
    (-1087.52, -161.30, [-0.818, -0.236, 0.000, -0.214, -0.160]),
    (-1186.81, -106.00, [-0.892, -0.244, 0.000, -0.212, -0.152]),
]

# Appendix A vertical tail p245: AREA 2137 / RUDDER AFT-OF-HL 667 / SPAN 57 (single
# surface). Conditions (LT25, LT50, [PSI(X1..X5)]).
_VT_AREA, _VT_AFT, _VT_SPAN = 2137.0, 667.0, 57.0
_VT_ORACLE = [
    (0.00, 679.00, [0.000, 0.370, 0.000, 0.462, 0.462]),
    (-1076.00, 679.00, [-2.014, -0.134, 0.000, 0.000, 0.252]),
    (-827.00, 0.00, [-1.548, -0.387, 0.000, -0.355, -0.161]),
    (950.00, 0.00, [1.778, 0.445, 0.000, 0.408, 0.185]),  # X5 read from the page (#530); it was skipped as unread
]


def _check(stations, expect):
    assert len(stations) == 5
    for s, e in zip(stations, expect):
        if e is None:
            continue
        assert math.isclose(s.psi, e, rel_tol=REL, abs_tol=ABS), (s.x, s.psi, e)


def test_horizontal_chordwise_oracle():
    """All 13 Appendix A horizontal-tail chordwise distributions (p237)."""
    for lt25, lt50, expect in _HT_ORACLE:
        stations = chordwise_pressures(lt25, lt50, _HT_AREA, _HT_AFT, _HT_SPAN)
        _check(stations, expect)


def test_vertical_chordwise_oracle():
    """All 4 Appendix A vertical-tail chordwise distributions (p245).

    **A printed-page disagreement, recorded (#530 row 1; owner away, safe default:
    no code or delivered number changed).** The loads p. 245 prints as TAILDIST's
    input are not SELECT's own printed fin loads. SELECT, p. 199: sudden rudder
    LT50 591; yaw to sideslip LT25 -684 with LT50 591; yaw 15 deg LT25 -526; side
    gust LT25 604. p. 245: 679, -1076/679, -827, 950. Every angle-of-attack load is
    p. 199's times 1.573 (1076/684, 827/526, 950/604) and the rudder load p. 199's
    times 1.149 (679/591). The pipeline follows p. 199 (585.6, -683.4/585.6,
    -525.7, 585.7; the rudder -0.91 % by the ruled EFV 1.0, #453, the gust by the
    approved correction 23.443(c)) and is scored against it end to end below.

    Not determined: why p. 245 differs. What Reference 1 shows: TAILDIST.BAS takes
    LT25 and LT50 at the keyboard (Appendix C p. 485, lines 1120-1140, "ENTER LOAD ON
    VERT TAIL DUE TO ANGLE OF ATTACK AT 25% MAC"; Ch 10 p. 83, "LT25 ... and LT50 ...
    are input"), so nothing ties the page to SELECT's run; the page's geometry is
    this airplane's (2137 = 14.84 sq ft, 754 = 5.236 sq ft, p. 199). One common
    factor on all three alpha loads, the side gust included, points at the fin's
    a_vt q S product of some other run, and a separate factor on the rudder load,
    but no page names that run. This test scores the routine on the page's own
    inputs, which is all the page supports."""
    for lt25, lt50, expect in _VT_ORACLE:
        stations = chordwise_pressures(lt25, lt50, _VT_AREA, _VT_AFT, _VT_SPAN)
        _check(stations, expect)


#: Appendix A p. 199, SELECT's "Critical Vertical Tail Loads": (LT25, LT50) per
#: condition, as printed. The side gust's 604 is the program's lateral mass ratio;
#: the delivered load follows 23.443(c) (approved correction, #510).
_VT_SELECT_P199 = {
    "SUDDEN RUDDER": (0.0, 591.0),
    "YAW TO SIDESLIP": (-684.0, 591.0),
    "YAW 15 NEUTRAL": (-526.0, 0.0),
    "SIDE GUST": (604.0, 0.0),
}

#: p. 245's TAILDIST input, the same four conditions in the same order.
_VT_P245_LOADS = dict(zip(_VT_SELECT_P199, [(lt25, lt50) for lt25, lt50, _ in _VT_ORACLE]))


def test_the_fin_page_s_loads_are_select_s_times_two_unexplained_factors():
    """The disagreement of p. 245 with p. 199, as arithmetic on the two printed sets
    (recorded, #530 row 1): 1.573 on every angle-of-attack load, 1.149 on the rudder
    load. Both pages' figures are integers, so the ratios carry about 0.1 %."""
    for name, (lt25, lt50) in _VT_SELECT_P199.items():
        page25, page50 = _VT_P245_LOADS[name]
        if lt25:
            assert math.isclose(page25 / lt25, 1.573, abs_tol=1.5e-3), name  # band: ratio of two printed integers (±0.5 lb on 526 is ±0.1 %)
        if lt50:
            assert math.isclose(page50 / lt50, 1.149, abs_tol=1.5e-3), name  # band: ratio of two printed integers


def _pipeline_fin():
    p = io.load_project(_GA)
    return p, {r.case: r for r in build_tail_chordwise(p) if r.component == "vtail"}


def test_the_fin_chain_from_the_project_delivers_select_s_printed_loads():
    """End to end (P1 rule 2, #530 row 1): ``examples/ga6_normal.project.json`` ->
    SELECT -> TAILDIST, scored against SELECT's printed fin loads, p. 199, since
    p. 245 cannot be (see ``test_vertical_chordwise_oracle``). The chord stations are
    p. 245's: the page's geometry is this airplane's."""
    _, fin = _pipeline_fin()
    assert set(fin) == set(_VT_SELECT_P199)
    # The yaw loads, exact (p. 199: -684, -526).
    assert math.isclose(fin["YAW TO SIDESLIP"].lt25, -684.0, rel_tol=REL)
    assert math.isclose(fin["YAW 15 NEUTRAL"].lt25, -526.0, rel_tol=REL)
    # The rudder loads: the large-deflection factor EFV is entered at 1.0 by ruling
    # (#453); p. 199 corresponds to 1.009, and with it the load is 591 at ±0.1 %
    # (tests/test_select.py::test_vtail_large_deflection_factor_recovers_oracle).
    for name in ("SUDDEN RUDDER", "YAW TO SIDESLIP"):
        assert math.isclose(fin[name].lt50, 591.0, rel_tol=1.5e-2), name  # band: -0.91 %: EFV entered at 1.0 by ruling (#453); the page corresponds to 1.009
        assert math.isclose(fin[name].lt50 * 1.009, 591.0, rel_tol=REL), name
    # The side gust: DEVIATION, registered (02_approved_corrections.md, the side
    # gust's lateral mass ratio, #510). The delivered load is 23.443(c)'s, 585.7 lb
    # (tests/test_select.py::test_the_delivered_side_gust_is_23_443_c_by_hand); the
    # printed 604 is the program's form, reproduced from this project in
    # tests/test_select.py::test_the_shipped_project_s_fin_loads_are_the_printed_ones.
    assert math.isclose(fin["SIDE GUST"].lt25, 585.7, rel_tol=REL)   # printed 604 (p. 199), approved correction
    # The zeros p. 199 implies: camber only on a sudden rudder, alpha only at 15 deg
    # of yaw and in the gust.
    assert fin["SUDDEN RUDDER"].lt25 == 0.0
    assert fin["YAW 15 NEUTRAL"].lt50 == 0.0 and fin["SIDE GUST"].lt50 == 0.0
    # p. 245's chord stations, from the project's fin geometry.
    for r in fin.values():
        xs = [s.x for s in r.stations]
        for got, printed in zip(xs, [0.0, 9.372807, 37.49123, 11.70175, 25.78947]):
            assert math.isclose(got, printed, rel_tol=REL, abs_tol=ABS), (r.case, got, printed)


def test_the_fin_pressures_are_the_routine_s_on_the_pipeline_s_own_loads():
    """Internal consistency on the delivered loads (#530 row 1): each fin profile is
    the p. 245 routine evaluated on the load SELECT hands on, with the page's
    geometry, and it integrates back to LT25 + LT50 with its moment at 25 % and 50 %
    of the chord. Which printed loads are right is not decided here."""
    _, fin = _pipeline_fin()
    for r in fin.values():
        again = chordwise_pressures(r.lt25, r.lt50, _VT_AREA, _VT_AFT, _VT_SPAN)
        for got, want in zip(r.stations, again):
            assert math.isclose(got.psi, want.psi, rel_tol=REL, abs_tol=ABS), (r.case, got.x)
        force, moment = _resultant(r.stations, _VT_SPAN)
        chord = r.stations[2].x
        assert math.isclose(force, r.lt25 + r.lt50, rel_tol=1e-9, abs_tol=1e-6), r.case
        assert math.isclose(moment, chord * (0.25 * r.lt25 + 0.5 * r.lt50),
                            rel_tol=1e-9, abs_tol=1e-6), r.case


def test_chord_stations():
    """The five chord stations match the oracle geometry (X3 = CAVE; X4 = hinge)."""
    st = chordwise_pressures(907.62, -387.77, _HT_AREA, _HT_AFT, _HT_SPAN)
    xs = [s.x for s in st]
    # X1=0, X2=0.25·CT, X3=CT=36.38851, X4=CEAFTHL=14.56908, X5=CT−X4=21.81942.
    assert math.isclose(xs[2], 36.38851, rel_tol=REL)
    assert math.isclose(xs[1], 0.25 * 36.38851, rel_tol=REL)
    assert math.isclose(xs[3], 14.56908, rel_tol=REL)
    assert math.isclose(xs[4], 21.81942, rel_tol=REL)


def test_select_to_taildist_integration():
    """SELECT's critical tail loads flow into TAILDIST: the GA6 example yields the
    thirteen horizontal conditions of Appendix A's table, the four flaps-extended
    ones last (#491), plus the four vertical conditions."""
    p = io.load_project(_GA)  # the Appendix A altitude set is the fixture's own since #164
    results = build_tail_chordwise(p)
    htail = [r for r in results if r.component == "htail"]
    vtail = [r for r in results if r.component == "vtail"]
    assert len(htail) == 13
    assert len(vtail) == 4
    # Every condition has five chord stations and the total splits as LT25 + LT50.
    for r in results:
        assert len(r.stations) == 5
        assert r.stations[2].psi == 0.0  # trailing edge carries no net pressure


def test_far_reference_propagates_from_select():
    """The chordwise distribution keeps the governing condition's citation, not a
    single hardcoded 23.421 (the pre-fix behaviour mis-cited every v-tail and
    maneuver/gust/unsymmetrical h-tail row as "23.421 Balancing Loads")."""
    p = io.load_project(_GA)  # the Appendix A altitude set is the fixture's own since #164

    # build_tail_chordwise copies far_reference verbatim from the SELECT condition.
    src = {(c.component, c.label): c.far_reference
           for c in build_critical(p).conditions if c.component in ("htail", "vtail")}
    for r in build_tail_chordwise(p):
        assert r.far_reference == src[(r.component, r.case)]

    # run()'s ConditionResults surface the real citations, so not everything is 23.421.
    cites = {c.far_reference for c in run(p).conditions}
    assert cites != {"23.421"}
    # The four v-tail conditions carry their 23.441/23.443 citations.
    assert {"23.441(a)(1)", "23.441(a)(2)", "23.441(a)(3)", "23.443(c)"} <= cites


# --------------------------------------------------------------------------- #
# AIRLOAD4 (sweep / high-Mach branch)
# --------------------------------------------------------------------------- #
_WING = SurfaceInput(
    name="wing", elements=20,
    leading_edge=[(0.0, 0.0), (20.0, 100.0)],
    trailing_edge=[(60.0, 0.0), (50.0, 100.0)],
)
_AERO = AeroSurfaceInput(name="wing", section_slope=0.1075, tau=0.16, target_cl=1.0)


def test_airload4_reduction_invariant():
    """At zero sweep and low Mach the distribution is byte-identical to AIRLOADS,
    and Mach alone (no sweep) does not change the shape (compressibility is carried
    upstream by FLTLOADS' CL)."""
    base = schrenk_distribution(_WING, _AERO)
    assert not base.airload4
    mach = schrenk_distribution(_WING, replace(_AERO, design_mach=0.6))
    assert mach.airload4
    for a, b in zip(base.ccl_additive, mach.ccl_additive):
        assert a == b


def test_airload4_sweep_shifts_load_outboard():
    """Sweepback shifts the operating span load outboard (root reduced, tip ~unchanged
    -- the (1−2y/b) term vanishes at the tip) and, after the COL20 renormalization,
    the swept distribution re-integrates to the operating CL (M1-3). The sweep acts
    on the combined operating ``ccl_total``; the additive/basic split is the unswept
    decomposition (AIRLOAD4.BAS COL16 is the operating distribution)."""
    base = schrenk_distribution(_WING, _AERO)
    swept = schrenk_distribution(_WING, replace(_AERO, sweep_deg=25.0))
    assert swept.airload4
    assert use_airload4(replace(_AERO, sweep_deg=25.0))
    # The additive/basic decomposition is left unswept; only the total is redistributed.
    assert swept.ccl_additive == base.ccl_additive
    assert swept.ccl_total[0] < base.ccl_total[0]                  # root reduced
    assert abs(swept.ccl_total[-1] - base.ccl_total[-1]) < abs(
        swept.ccl_total[0] - base.ccl_total[0])                   # tip ~unchanged
    # COL20 renormalization: the swept span load recovers the operating CL (no lift lost).
    assert math.isclose(swept.recovered_cl, _AERO.target_cl, rel_tol=1e-3)


def test_io_roundtrip_chordwise_fields():
    """The new tail-span fields and the chordwise result slice round-trip, and an
    older (pre-C7) project without them still loads with the defaults."""
    p = io.load_project(_GA)  # the Appendix A altitude set is the fixture's own since #164
    p.loads = p.loads or None
    from sloads.models import LoadsResult
    p.loads = LoadsResult(tail_chordwise=build_tail_chordwise(p))
    d = io.project_to_dict(p)
    # The loader does not read a stored result slice (#514); the slice's own
    # converter is what reads the written form.
    loads2 = io.loads_from_dict(d.pop("loads"))
    p2 = io.project_from_dict(d)
    assert p2.tail_loads.htail_semispan_in == 73.1
    assert p2.vtail_loads.vtail_span_in == 57.0
    assert len(loads2.tail_chordwise) == len(p.loads.tail_chordwise)
    assert loads2.tail_chordwise[0].stations[0].psi == p.loads.tail_chordwise[0].stations[0].psi
    # Step G6: tail geometry serializes under geometry.empennage.htail (not top-level).
    d["geometry"]["empennage"]["htail"].pop("htail_semispan_in", None)
    p3 = io.project_from_dict(d)
    assert p3.tail_loads.htail_semispan_in == 0.0


def _resultant(stations, span):
    """Force and first moment about the leading edge of a chordwise profile,
    integrated as the piecewise-linear curve through its stations in chord order."""
    pts = sorted((s.x, s.psi) for s in stations)
    force = moment = 0.0
    for (x0, p0), (x1, p1) in zip(pts, pts[1:]):
        dx = x1 - x0
        force += 0.5 * (p0 + p1) * dx
        moment += dx * (p0 * (2 * x0 + x1) + p1 * (x0 + 2 * x1)) / 6.0
    return force * span, moment * span


def test_the_profile_carries_lt25_at_quarter_chord_and_lt50_at_half_chord():
    """**Closure gate (#406).** The chordwise profile TAILDIST hands on must be
    the load SELECT balanced: integrated over the chord and the span it is
    ``LT25 + LT50``, and its first moment puts LT25 at 25 % and LT50 at 50 % of
    the average chord -- the two stations the balance assumed. Every Appendix A
    horizontal (p237) and vertical (p245) row.
    """
    for area, aft, span, rows in ((_HT_AREA, _HT_AFT, _HT_SPAN, _HT_ORACLE),
                                  (_VT_AREA, _VT_AFT, _VT_SPAN, _VT_ORACLE)):
        chord = area / span
        for lt25, lt50, _ in rows:
            force, moment = _resultant(chordwise_pressures(lt25, lt50, area, aft, span), span)
            assert math.isclose(force, lt25 + lt50, rel_tol=1e-9, abs_tol=1e-6), (lt25, lt50)
            assert math.isclose(moment, chord * (0.25 * lt25 + 0.5 * lt50),
                                rel_tol=1e-9, abs_tol=1e-6), (lt25, lt50)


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

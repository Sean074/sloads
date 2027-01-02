"""Flap loads (Step C8): FLAPLOAD.BAS port (FAR 23.345 / 23.457).

Oracle-locked against the Appendix A "Critical Flap Loads" report p201: the
four-condition flaps-extended envelope (1G/2G stall, 2G at VF, gust at VF) with
the Abbott & von Doenhoff Fig 98 flap-lift build-up, plus the FAR 23.457(b)
momentum-theory slipstream amplification and the FAR 23.345(c)(1) head-on 25 fps
gust.

Reference: FLAPLOAD.BAS (Appendix C p452); Ref 1 Ch 17 p109; oracle Appendix A
p201 (VS 62.2, VSF 58.6, VF 105.48, W 3400, NG 1.9, SF 10.7, SW 184.125, delta 40,
E 0.27, MAXHP 250, BLPROP 68, AF 8.2, PDIA 85 -> CLf 1.7046/1.7046/1.5593/1.5476;
LF 212/424/629/624; critical 629 lb, LE 0.545 psi; slipstream x1.407, BL
22.828..113.172, VSS 125.1; gust x1.301; combined 819 lb).
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sloads import io
from sloads.constants import KT_TO_FPS
from sloads.modules.flap import _compute, build_flap, flap_loads, run

REL = 1e-3  # ±0.1%

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
_GA = os.path.join(_EXAMPLES, "ga6_normal.project.json")


def _oracle():
    return flap_loads(vs=62.2, vsf=58.6, vf=105.48, weight=3400.0, ng=1.9, sf=10.7,
                      sw=184.125, delta_deg=40.0, e=0.27, maxhp=250.0, pdia_in=85.0,
                      blprop=68.0, af_sqft=8.2)


def test_flap_clf_oracle():
    """The four flap CLs (Appendix A p201)."""
    r = _oracle()
    for got, exp in zip(r.clf, [1.704565, 1.704565, 1.559282, 1.547566]):
        assert math.isclose(got, exp, rel_tol=REL), (got, exp)


def test_flap_critical_load_oracle():
    """Critical flap load 629 lb and leading-edge pressure 0.545 psi (p201)."""
    r = _oracle()
    assert math.isclose(r.critical_lf_lb, 629.0, rel_tol=1e-3), r.critical_lf_lb
    assert math.isclose(r.le_pressure_psi, 0.545, rel_tol=2e-3), r.le_pressure_psi  # band: FLAPLOAD's q = V^2/295 (line 140) is 0.06 % high, and the page rounds 0.5445 up to 0.545; replayed below
    # The four flap loads match the printed (INT-truncated) figures within 1 lb.
    for got, exp in zip(r.lf, [212, 424, 629, 624]):
        assert math.isclose(got, exp, rel_tol=0.0, abs_tol=1.5), (got, exp)


def test_flap_slipstream_and_gust_oracle():
    """Slipstream band/factor and the head-on-gust combined load (p201)."""
    r = _oracle()
    assert math.isclose(r.slipstream_factor, 1.407, rel_tol=2e-3), r.slipstream_factor  # band: FLAPLOAD's knot is 1.15 mph (line 540), 0.07 % short, squared; the page rounds 1.4066 to 1.407; replayed below
    assert math.isclose(r.slipstream_velocity_kt, 125.1, rel_tol=1e-3), r.slipstream_velocity_kt
    assert math.isclose(r.slipstream_bl_inboard, 22.828, rel_tol=1e-3), r.slipstream_bl_inboard
    assert math.isclose(r.slipstream_bl_outboard, 113.172, rel_tol=1e-3), r.slipstream_bl_outboard
    assert math.isclose(r.gust_factor, 1.301, rel_tol=1e-3), r.gust_factor
    assert math.isclose(r.combined_gust_lb, 819.0, rel_tol=2e-3), r.combined_gust_lb  # band: FLAPLOAD's q = V^2/295 and 1.15 mph knot give 818.5, printed 819; replayed below


def _flapload_bas():
    """FLAPLOAD.BAS replayed with its own constants (Appendix C p452-454).

    The listing's arithmetic, line for line, on the p201 inputs: ``DELTA/57.3``
    (line 77), ``Q = V^2/295`` (110-140), ``VFFPS = VF*1.15*88/60`` (540),
    ``RHO = .002378`` and ``3.1416`` (sub 500), the 0.5 ft/s ``U1`` search
    (550-560). Returns the unrounded values the page then prints.
    """
    vsf, vf, w, ng, sf, sw, e = 58.6, 105.48, 3400.0, 1.9, 10.7, 184.125, 0.27
    maxhp, pdia = 250.0, 85.0
    delta = 40.0 / 57.3
    d1, d2 = -2.6 * e + 2.6, 0.59 * e + 0.08
    q1, q2, qvf = vsf ** 2 / 295, (math.sqrt(2) * vsf) ** 2 / 295, vf ** 2 / 295
    clw = [w / (q1 * sw), 2 * w / (q2 * sw), 2 * w / (qvf * sw), ng * w / (qvf * sw)]
    clf = [d1 * delta + d2 * c for c in clw]
    lf = [c * q * sf for c, q in zip(clf, (q1, q2, qvf, qvf))]
    critical = max(lf)
    vf_fps = vf * 1.15 * 88 / 60
    area = 3.1416 * (pdia / 12) ** 2 / 4
    u1 = 0.0
    while area * 0.002378 * (u1 - vf_fps) * (u1 + vf_fps) ** 2 / (4 * 550) < 0.85 * maxhp:
        u1 += 0.5
    vss = u1 * 60 / 88 / 1.15
    gust = ((vf_fps + 25) / vf_fps) ** 2
    return {"lf": lf, "critical": critical, "le_psi": critical / 0.75 / sf / 144,
            "vss": vss, "slip_factor": vss ** 2 / vf ** 2,
            "gust_factor": gust, "combined": gust * critical}


def test_the_listing_reproduces_the_page_and_names_each_gap():
    """**Why four figures sit outside ±0.1 % (#447).** The listing, replayed
    with McMaster's constants, prints p201 exactly; sloads uses the exact
    constants (``CLAUDE.md`` §Math fidelity), and the page then rounds. Each
    widened band above is those two effects and nothing else:

    * every printed figure is the replay, formatted as the listing prints it;
    * sloads against the *unrounded* replay differs only by the constants:
      ``V^2/295`` for the dynamic pressure (+0.12 % in q, +0.06 % in the flap
      load, whose CLW term does not scale with q) and ``1.15`` mph per knot
      (-0.07 % in ft/s, squared in the slipstream factor).
    """
    bas, r = _flapload_bas(), _oracle()
    # The page, from the listing: INT() on the four loads, the PRINT USING
    # formats (which round) on the rest.
    assert [int(v) for v in bas["lf"]] == [212, 424, 629, 624]
    assert f"{bas['critical']:.0f}" == "629"
    assert f"{bas['le_psi']:.3f}" == "0.545"
    assert f"{bas['vss']:.1f}" == "125.1"
    assert f"{bas['slip_factor']:.3f}" == "1.407"
    assert f"{bas['gust_factor']:.3f}" == "1.301"
    assert f"{bas['combined']:.0f}" == "819"
    # sloads against the unrounded replay: the constants, inside the band
    # except where the knot enters squared.
    assert math.isclose(r.critical_lf_lb, bas["critical"], rel_tol=REL)
    assert math.isclose(r.le_pressure_psi, bas["le_psi"], rel_tol=REL)
    assert math.isclose(r.combined_gust_lb, bas["combined"], rel_tol=REL)
    assert math.isclose(r.gust_factor, bas["gust_factor"], rel_tol=REL)
    assert math.isclose(r.slipstream_velocity_kt, bas["vss"], rel_tol=REL)
    knot = (1.15 * 88 / 60) / KT_TO_FPS
    assert math.isclose(r.slipstream_factor * knot ** -2, bas["slip_factor"], rel_tol=1e-9)


def test_flap_slipstream_load_is_the_vf_condition_raised():
    """The slipstream load is ``factor x`` the **VF-governed** condition.

    No printed oracle exists for this number -- Appendix A prints the factor and
    the gust-combined 819 lb, never a slipstream-applied load -- so the gate is
    the stated closure (rule 2): the factor is (Vss/VF)^2, a ratio of dynamic
    pressures at VF, so it may only scale a load computed at VF. On the manual's
    own airplane the critical condition *is* 2G at VF, so this equals
    ``factor x critical`` there: 1.407 x 629 = 885 lb.
    """
    r = _oracle()
    assert math.isclose(r.slipstream_load_lb, r.slipstream_factor * max(r.lf[2], r.lf[3]),
                        rel_tol=1e-12), r.slipstream_load_lb
    assert math.isclose(r.slipstream_load_lb, 885.0, rel_tol=2e-3), r.slipstream_load_lb  # band: the printed 1.407 x 629, each rounded by the page from FLAPLOAD's own constants; replayed below
    # ...and it is not the two factors multiplied together: the head-on gust and
    # full takeoff power at VF are independent worst cases, enveloped rather than
    # stacked (#85, owner ruling 2026-08-24).
    assert not math.isclose(r.slipstream_load_lb,
                            r.slipstream_factor * r.combined_gust_lb, rel_tol=1e-6)


def test_flap_pipeline():
    """The GA6 example runs FLAPLOAD end-to-end (its engine differs from the manual's
    so the slipstream geometry differs; this checks physics closure + plumbing)."""
    p = io.load_project(_GA)
    mod = run(p)
    assert mod.module == "flap"
    res = build_flap(p)[0]
    assert res.load_lb > 0 and len(res.stations) == 2
    assert math.isclose(res.stations[1].psi, res.stations[0].psi / 2.0, rel_tol=1e-9)


def test_the_shipped_project_reproduces_page_201():
    """**#530 row 4, end to end.** The oracle tests above type p. 201's inputs into
    ``flap_loads``; here ``examples/ga6_normal.project.json`` goes in and STRSPEED's
    VS/VSF/VF, the WINGGEOM wing area and the entered flap slice reach FLAPLOAD
    through the module. Appendix A p. 201 scored: CLF 1.704565 / 1.704565 /
    1.559282 / 1.547566; CLW 1.586328 / 1.586328 / .9792147 / .9302539; LF 212 / 424 /
    629 / 624 (INT); critical 629 lb; LE 0.545 psi; gust factor 1.301; combined 819 lb.

    **Not crossable: the slipstream figures** (BL 22.828 / 113.172, 125.1 kt, factor
    1.407). p. 201 was run with MAXHP 250, engine BL 68 and a propeller of 85 in typed
    at FLAPLOAD's prompts (Appendix C p. 452, lines 80-86); the project enters this
    airplane's engine (285 hp take-off, 84 in, on the centreline), so the slipstream
    geometry is another airplane's. ``_flapload_bas`` replays them on the page's inputs."""
    p = io.load_project(_GA)
    r = _compute(p)
    for got, exp in zip(r.clf, [1.704565, 1.704565, 1.559282, 1.547566]):
        assert math.isclose(got, exp, rel_tol=REL), (got, exp)
    for got, exp in zip(r.clw, [1.586328, 1.586328, 0.9792147, 0.9302539]):
        assert math.isclose(got, exp, rel_tol=REL), (got, exp)
    assert [int(v) for v in r.lf] == [212, 424, 629, 624]     # the page prints INT()
    assert math.isclose(r.critical_lf_lb, 629.0, rel_tol=REL), r.critical_lf_lb
    assert math.isclose(r.le_pressure_psi, 0.545, rel_tol=2e-3), r.le_pressure_psi  # band: FLAPLOAD's q = V^2/295 (line 140) is 0.06 % high, and the page rounds 0.5445 up to 0.545 (test_the_listing_reproduces_the_page_and_names_each_gap)
    assert math.isclose(r.gust_factor, 1.301, rel_tol=REL), r.gust_factor
    assert math.isclose(r.combined_gust_lb, 819.0, rel_tol=2e-3), r.combined_gust_lb  # band: FLAPLOAD's q = V^2/295 and 1.15 mph knot give 818.5, printed 819 (test_the_listing_reproduces_the_page_and_names_each_gap)
    # The delivered gust case is that combined load.
    delivered = {c.case: c.load_lb for c in build_flap(p)}
    assert delivered["flap gust-combined"] == r.combined_gust_lb


def test_the_entered_flap_gust_factor_is_the_page_s_and_a_blank_takes_the_largest():
    """**#530 row 5, ruled by the owner 2027-01-01: a blank field takes the largest.**

    FLAPLOAD does not compute NG: it asks for it, "ENTER MAX GUST LOAD FACTOR WITH
    FLAPS EXTENDED" (Appendix C p. 452, line 60), and p. 201 prints 1.9. FLTLOADS'
    flaps-extended V-n data (Appendix A pp. 181-182, GUST VF at 105.5 kt) prints
    +1.90 for CG5 (CG1's loading, case 86), +1.91 for CG6 (CG2), +2.05 for CG7 (CG3)
    and +2.30 for CG8 (CG4, case 116). So the manual's user typed CG1's factor, not
    the largest the prompt asks for.

    The project enters 1.9 and reproduces p. 201 (629 lb critical; the test above).
    The envelope's balanced GUST VF points land at 1.905 (CG1), 1.904 (CG2), 2.053
    (CG3) and 2.304 (CG4), each the printed factor inside FLTLOADS' +-0.005 NZ stop
    plus the page's half digit. With ``gust_load_factor`` blank, ``resolved_ng``
    takes the largest target factor, 2.3007 (CG4; its balanced point is the 2.304),
    as the prompt's "MAX" reads, and the critical load is 643.6 lb against the
    page's 629 (the combined gust case 837.0 against 819). **Ruled:** the blank
    derivation is right, as the listing's prompt asks; the page's 1.9 was its
    user's entry. Both are asserted: the entered 1.9 gives p. 201, and a blank gives
    the largest. No correction entry: sloads follows the listing."""
    import copy

    from sloads.constants import NZ_BALANCE_TOL
    from sloads.modules.flap import resolved_ng
    from sloads.modules.flight_envelope import build_envelope, gust_at_vf

    p = io.load_project(_GA)
    assert resolved_ng(p) == (1.9, False)                      # entered, p. 201
    gust_vf = {v.cg: v.nz for v in build_envelope(p).vn
               if v.condition == "GUST VF" and v.altitude_ft == 0.0}
    # The printed flaps-extended factors, pp. 181-182 (CG5..CG8 are CG1..CG4's loadings).
    band = NZ_BALANCE_TOL + 0.005  # band: FLTLOADS stops with NZ within ±0.005 of its target (FLTLOADS.BAS 4130), and the page prints 2 dp
    for cg, printed in (("CG1", 1.90), ("CG2", 1.91), ("CG3", 2.05), ("CG4", 2.30)):
        assert math.isclose(gust_vf[cg], printed, abs_tol=band), (cg, gust_vf[cg])
    assert max(gust_vf, key=gust_vf.get) == "CG4"
    assert math.isclose(gust_at_vf(p), 2.30, abs_tol=0.005)   # the target factor, printed 2.30
    assert abs(gust_vf["CG4"] - gust_at_vf(p)) <= NZ_BALANCE_TOL
    # Ruled: a blank field takes the largest and delivers 643.6 lb (the page's 629 is CG1's).
    blank = copy.deepcopy(p)
    blank.flap_loads.gust_load_factor = 0.0
    ng, derived = resolved_ng(blank)
    assert derived and ng == gust_at_vf(p)
    r = _compute(blank)
    assert math.isclose(r.critical_lf_lb, 643.6, abs_tol=0.05)   # the ruled value
    assert math.isclose(r.combined_gust_lb, 837.0, abs_tol=0.05)  # the ruled value


def test_flap_delivers_the_slipstream_as_its_own_case():
    """A propeller airplane exports the slipstream case beside the gust-combined
    one, with its own case id and its own reported condition (#85).

    Before this the factor was computed, printed and then dropped: the deck
    shipped ``max(critical, gust-combined)`` uniformly, understating the flap
    load inside the band by the whole factor.
    """
    p = io.load_project(_GA)
    cases = build_flap(p)
    assert [c.case for c in cases] == ["flap gust-combined", "flap slipstream 23.457(b)"]
    ids = [c.case_ref.case_id for c in cases]
    assert len(set(ids)) == 2 and all(i.startswith("W-") for i in ids)
    r = _compute(p)
    assert math.isclose(cases[1].load_lb, r.slipstream_load_lb, rel_tol=1e-12)
    assert cases[1].load_lb > cases[0].load_lb   # the slipstream governs on the GA6
    # The chordwise taper is the Ch 17 one on both cases, and the LE pressure
    # tracks its own case's load -- not the other's.
    for c in cases:
        assert math.isclose(c.stations[1].psi, c.stations[0].psi / 2.0, rel_tol=1e-9)
    assert math.isclose(cases[1].stations[0].psi / cases[0].stations[0].psi,
                        cases[1].load_lb / cases[0].load_lb, rel_tol=1e-12)
    # Both cases carry the same FAR reference, so the governing safety-factor
    # table classifies them identically (M4-8 / G-11).
    assert len({c.safety_factor for c in cases}) == 1

    # The reported conditions pair one-to-one with the exported cases (M4-13).
    mod = run(p)
    assert [c.case_ref.case_id for c in mod.conditions] == ids


def test_flap_without_propeller_power_is_unchanged():
    """No engine power -> no slipstream case, no slipstream condition.

    The regression lock for every jet/engine-less project: #85 must add a case
    where a slipstream exists and change nothing at all where it does not.
    """
    p = io.load_project(_GA)
    p.engines = []
    cases = build_flap(p)
    assert len(cases) == 1 and cases[0].case == "flap gust-combined"
    mod = run(p)
    assert len(mod.conditions) == 1
    assert not any(v.key.startswith("slipstream") for v in mod.conditions[0].values)


def test_flap_io_roundtrip():
    """The flap_loads slice round-trips; an older file without it still loads."""
    p = io.load_project(_GA)
    d = io.project_to_dict(p)
    p2 = io.project_from_dict(d)
    assert p2.flap_loads.flap_chord_ratio == 0.27
    assert p2.flap_loads.gust_load_factor == 1.9
    d.pop("flap_loads", None)
    assert io.project_from_dict(d).flap_loads is None


def _profile_load(stations, area_sqin):
    """The load a chordwise profile carries over its surface: the piecewise-linear
    pressure through its stations (fractional chord, lb/in^2), averaged over the
    chord, times the area."""
    pts = sorted((s.x, s.psi) for s in stations)
    return area_sqin * sum(0.5 * (p0 + p1) * (x1 - x0) for (x0, p0), (x1, p1) in zip(pts, pts[1:]))


def test_the_chordwise_profile_integrates_to_the_load():
    """**Closure gate (#406).** Each delivered flap case's profile integrated
    over one side's flap area is the load it is delivered with.
    """
    p = io.load_project(_GA)
    area = p.flap_loads.flap_area_one_side_sqft * 144.0
    results = build_flap(p)
    assert results
    for r in results:
        assert math.isclose(_profile_load(r.stations, area), r.load_lb, rel_tol=1e-9), r.case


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

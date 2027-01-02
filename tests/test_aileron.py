"""Aileron loads (Step C8): AILERON.BAS port (FAR 23.349 / 23.455 / CAM 3.222).

Oracle-locked against the Appendix A "Critical Aileron Loads" report p200: the
deflected-aileron load ``LAIL = 0.04*DEFL*SA*V^2/295`` evaluated at the rolling
schedule (full at VA, ``(VA/VC)*DEFL`` at VC, ``0.5*(VA/VD)*DEFL`` at VD) with the
largest up/down loads selected, plus the constant forward-of-hinge pressure
``W = LAIL/(SAFWD + 0.5*SAAFT)``.

Reference: AILERON.BAS (Appendix C p450); Ref 1 Ch 16 p105; oracle Appendix A p200
(VA/VC/VD 121/170/213; down 15 / up -10 deg; SAFWD 1.3 / SAAFT 5.188 -> down
271.44 lb / up -180.96 lb @170 kt; pressure +0.484 / -0.323 lb/in^2).
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sloads import io
from sloads.modules.aileron import aileron_loads, build_aileron, run

REL = 1e-3  # ±0.1%

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
_GA = os.path.join(_EXAMPLES, "ga6_normal.project.json")


def test_aileron_oracle():
    """Appendix A p200 with the manual's exact entered speeds (121/170/213)."""
    r = aileron_loads(121.0, 170.0, 213.0, 15.0, 10.0, 1.3, 5.188)
    assert math.isclose(r.down_load_lb, 271.44, rel_tol=REL), r.down_load_lb
    assert math.isclose(r.up_load_lb, -180.96, rel_tol=REL), r.up_load_lb
    assert r.down_speed_kt == 170.0 and r.up_speed_kt == 170.0
    assert math.isclose(r.down_pressure_psi, 0.484, rel_tol=1e-3), r.down_pressure_psi
    assert math.isclose(r.up_pressure_psi, -0.323, rel_tol=2e-3), r.up_pressure_psi  # band: AILERON.BAS's q = V^2/295 (line 90) is 0.08 % high, and the page rounds -0.3227 to -0.323; replayed below
    # The listing replayed (Appendix C p450, lines 56, 90, 190): it prints the
    # page exactly, and sloads differs from its unrounded value by the constant.
    bas_up = 0.04 * (121.0 / 170.0 * -10.0) * (1.3 + 5.188) * 170.0 ** 2 / 295
    bas_up_psi = bas_up / (1.3 + 0.5 * 5.188) / 144
    assert f"{bas_up:.2f}" == "-180.96" and f"{bas_up_psi:.3f}" == "-0.323"
    assert math.isclose(r.up_pressure_psi, bas_up_psi, rel_tol=REL)


def test_aileron_pipeline():
    """The GA6 example flows STRSPEED VA/VC/VD into AILERON (VA ~ 121.3 computed)."""
    p = io.load_project(_GA)
    results = build_aileron(p)
    assert [r.case for r in results] == ["down aileron", "up aileron"]
    down = results[0]
    # The page's user entered VA as 121; STRSPEED computes 121.34, and the VC
    # deflection is (VA/VC) x full, so the load follows VA: +0.28 %, less the
    # 0.08 % of the program's V^2/295.
    assert math.isclose(down.load_lb, 271.44, rel_tol=4e-3), down.load_lb  # band: p200 was run with VA entered as 121; the computed VA is 121.34 (+0.28 %), less 0.08 % for the program's q = V^2/295
    from sloads.modules.structural_speeds import design_speed_values
    va = design_speed_values(p, p.speeds).va
    assert math.isclose(down.load_lb, 271.44 * (va / 121.0), rel_tol=REL)
    assert down.v_kt == 170.0
    # Chordwise profile: constant LE->hinge, zero at TE; three stations.
    assert len(down.stations) == 3
    assert down.stations[-1].psi == 0.0
    mod = run(p)
    assert mod.module == "aileron"
    # One condition per throw, each its own case (#526).
    assert [(c.case_ref.case_id, c.case_ref.load_type) for c in mod.conditions] == [
        ("W-50", "AILERON DOWN"), ("W-51", "AILERON UP")]


def test_the_up_throw_and_both_pressures_from_the_project():
    """**#530 row 7, end to end.** ``test_aileron_pipeline`` scores the down load
    from the project; the up load (-180.96 lb) and both pressures (+0.484 and -0.323
    lb/in^2, Appendix A p. 200) were scored only on the typed speeds 121/170/213.
    From the project, each sits where the page's does times the computed VA over the
    typed 121 (the VC deflection is (VA/VC) x full, so every VC figure follows VA),
    less the 0.08 % of the program's q = V^2/295; against the listing's unrounded
    figure that holds at ±0.1 %."""
    from sloads.modules.structural_speeds import design_speed_values

    p = io.load_project(_GA)
    down, up = build_aileron(p)
    assert (down.case, up.case) == ("down aileron", "up aileron")
    assert up.v_kt == 170.0
    va = design_speed_values(p, p.speeds).va
    assert math.isclose(up.load_lb, -180.96, rel_tol=4e-3), up.load_lb  # band: p200 was run with VA entered as 121; the computed VA is 121.34 (+0.28 %), less 0.08 % for the program's q = V^2/295
    assert math.isclose(up.load_lb, -180.96 * (va / 121.0), rel_tol=REL)
    up_psi, down_psi = up.stations[0].psi, down.stations[0].psi
    assert math.isclose(down_psi, 0.484, rel_tol=4e-3), down_psi  # band: the same VA (+0.28 %), less 0.08 % for q = V^2/295
    assert math.isclose(up_psi, -0.323, rel_tol=4e-3), up_psi  # band: the same VA, and the page rounds -0.3227 to -0.323
    # AILERON.BAS replayed on the page's inputs (Appendix C p450, lines 56, 90, 190),
    # unrounded, then carried to the computed VA.
    bas_down = 0.04 * 15.0 * (121.0 / 170.0) * (1.3 + 5.188) * 170.0 ** 2 / 295
    bas_up = 0.04 * (121.0 / 170.0 * -10.0) * (1.3 + 5.188) * 170.0 ** 2 / 295
    assert f"{bas_down:.2f}" == "271.44" and f"{bas_up:.2f}" == "-180.96"
    hinge = (1.3 + 0.5 * 5.188) * 144
    assert math.isclose(down_psi, bas_down / hinge * (va / 121.0), rel_tol=REL)
    assert math.isclose(up_psi, bas_up / hinge * (va / 121.0), rel_tol=REL)
    # The profile: constant from the leading edge to the hinge, zero at the trailing edge.
    assert up.stations[1].psi == up_psi and up.stations[-1].psi == 0.0


def test_each_throw_states_its_own_id_and_its_own_factor():
    """#526: one condition carried both throws under W-50 and the down throw's factor,
    so the up load, the larger on ``atr42_300`` and ``baron_58``, had no row in the case
    index and stated a factor that was not its load type's."""
    from sloads.models import SafetyFactorOverride, SafetyFactorPolicyInput

    p = io.load_project(_GA)
    p.safety_factors = SafetyFactorPolicyInput(overrides=[SafetyFactorOverride(
        load_type="AILERON UP", factor=1.75, basis="test: the up throw's own factor")])
    by_id = {c.case_ref.case_id: c for c in run(p).conditions}
    assert by_id["W-50"].safety_factor == 1.5 and by_id["W-51"].safety_factor == 1.75
    assert [v.key for v in by_id["W-51"].values] == [
        "critical_up_aileron_load", "up_aileron_speed", "pressure_fwd_of_hinge_up"]
    assert by_id["W-51"].values[0].value < 0.0 < by_id["W-50"].values[0].value


def test_the_package_files_the_up_throw_under_w51():
    """The delivered files: ``aileron_loads.csv``'s up rows carry W-51 and 1.750 with
    AILERON UP edited to 1.75, and ``case_index.csv`` has the W-51 row."""
    import csv

    from sloads.models import SafetyFactorOverride, SafetyFactorPolicyInput
    from sloads.models.report import default_spec
    from sloads.report.oracle_content import build_oracle_document

    p = io.load_project(_GA)
    p.safety_factors = SafetyFactorPolicyInput(overrides=[SafetyFactorOverride(
        load_type="AILERON UP", factor=1.75, basis="test: the up throw's own factor")])
    doc = build_oracle_document(p, default_spec(), fingerprint="test", fingerprint_version=1)
    files = {f.name: f.content for f in doc.data}

    def rows(name):
        return list(csv.DictReader(ln for ln in files[name].splitlines()
                                   if ln and not ln.startswith("#")))

    up = [r for r in rows("data/load_cases/aileron_loads.csv") if "up" in r["Quantity"].lower()]
    assert up and {r["ID"] for r in up} == {"W-51"}
    assert {r["SF"] for r in up if r["SF"]} == {"1.750"}
    down = [r for r in rows("data/load_cases/aileron_loads.csv") if r["ID"] == "W-50"]
    assert {r["SF"] for r in down if r["SF"]} == {"1.500"}
    index = {r["ID"]: r for r in rows("data/case_index.csv")}
    assert "W-50" in index and "W-51" in index


def test_aileron_io_roundtrip():
    """The aileron_loads slice round-trips; an older file without it still loads."""
    p = io.load_project(_GA)
    d = io.project_to_dict(p)
    p2 = io.project_from_dict(d)
    assert p2.aileron_loads.area_aft_hinge_sqft == 5.188
    assert p2.aileron_loads.down_deflection_deg == 15.0
    d.pop("aileron_loads", None)
    p3 = io.project_from_dict(d)
    assert p3.aileron_loads is None


def _profile_load(stations, area_sqin):
    """The load a chordwise profile carries over its surface: the piecewise-linear
    pressure through its stations (fractional chord, lb/in^2), averaged over the
    chord, times the area."""
    pts = sorted((s.x, s.psi) for s in stations)
    return area_sqin * sum(0.5 * (p0 + p1) * (x1 - x0) for (x0, p0), (x1, p1) in zip(pts, pts[1:]))


def test_the_chordwise_profile_integrates_to_the_load():
    """**Closure gate (#406).** The delivered profile -- constant ahead of the
    hinge, tapering to zero at the trailing edge -- integrated over the aileron's
    area is the load it is delivered with, for both throws. A profile and a load
    that disagree are two different answers to the stress team.
    """
    from sloads.modules.aileron import aileron_hinge_areas

    p = io.load_project(_GA)
    area = sum(aileron_hinge_areas(p)) * 144.0
    for r in build_aileron(p):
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

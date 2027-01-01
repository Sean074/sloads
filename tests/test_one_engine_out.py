"""One engine out vertical-tail loads (Step C9): ONENGOUT.BAS port (FAR 23.367).

The printed Appendix B (10-place twin turboprop) one-engine-out oracle is **absent**
from the available copy of Reference 1 (it carries only the Appendix A GA single; the FAA
User's Guide Ch 22 gives partial inputs and no output numbers). So C9 is locked at the
**sub-formula level** -- each algebraic step verified exactly against ONENGOUT.BAS
(engine thrust, windmill drag, AVT lift slope, EFFECTV, EF chart, density ratio) -- plus
**integration/physics closure** (recovery, yaw-rate peak, time-step convergence) and a
**refactor-parity** check that the shared v-tail helpers match SELECT's. The printed twin
oracle stays a deferred item.

The module was unrunnable on shipped data until 2026-08-13: ``atr42_300`` and
``dhc8_dash8`` entered the ``one_engine_out`` slice but no engine horsepower, so the whole
simulation path was exercised only on constructed inputs (backlog "ONENGOUT fixture data";
the ``tail_mass`` gap was the same class). Both fixtures now carry take-off and
max-continuous shaft power, and :func:`test_the_shipped_turboprops_execute_onengout` is the
gate that keeps the module's own deliverable path covered by CI.

Reference: ONENGOUT.BAS (Appendix C pp. 492-494); Reference 1 Ch 11 pp. 87-88;
FAA User's Guide (DOT/FAA/AR-96/46) Ch 22.
"""

import json
import math
import os
import sys
from dataclasses import replace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sloads import EngineLayout, OneEngineOutInput, io
from sloads.constants import FT_LB_S_PER_HP, KT_TO_FPS, RHO_SL, standard_atmosphere
from sloads.models import MassCase, MassResult, MissingInputError
from sloads.modules import one_engine_out as oeo
from sloads.modules import select as sel
from sloads.modules._vtail import (
    large_deflection_factor,
    lift_curve_slope,
    rudder_effectiveness,
)
from sloads.units import UnitSystem

REL = 1e-3  # ±0.1%

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
_GA = os.path.join(_EXAMPLES, "ga6_normal.project.json")


def _twin():
    """The GA6 example turned into a synthetic twin so ONENGOUT has a failed engine,
    mass/inertia and a 50%-MAC v-tail station (no oracle -- a closure fixture)."""
    p = io.load_project(_GA)
    e = p.engines[0]
    p.engines = [replace(e, engine_designation="LEFT", engine_cg=(22.0, -60.0, -10.0)),
                 replace(e, engine_designation="RIGHT", engine_cg=(22.0, 60.0, -10.0))]
    p.engine_layout = EngineLayout.TWIN_WING
    p.vtail_loads.xv50 = p.vtail_loads.xv25 + 12.0
    p.mass = MassResult(cases=[MassCase(name="gross", weight_lb=3400, cg_x=110.0, izz=3.0e7)])
    p.one_engine_out = OneEngineOutInput(
        thrust_decay_time_s=0.5, windmill_drag_time_s=1.5,
        rudder_travel_time_s=0.3, time_step_s=0.05)
    return p


# --------------------------------------------------------------------------- #
# Sub-formula exactness (each step locked to ONENGOUT.BAS)
# --------------------------------------------------------------------------- #
def test_thrust_and_windmill_drag_formula():
    """ONENGOUT.BAS 205-208: thrust = MAXHP*550*.85/VTFPS; drag = .85*.232*rho*VTFPS^2*DIA^2."""
    p = _twin()
    c = oeo._case_inputs(p, 150.0)
    thrust, drag, vtfps = oeo.engine_thrust_and_drag(c)
    sigma = standard_atmosphere(c.alt_ft)[1]
    exp_vtfps = (c.v_kt / sigma ** 0.5) * KT_TO_FPS
    exp_thrust = c.maxhp * FT_LB_S_PER_HP * 0.85 / exp_vtfps
    exp_drag = 0.85 * 0.232 * (RHO_SL * sigma) * exp_vtfps ** 2 * c.dia_ft ** 2
    assert math.isclose(vtfps, exp_vtfps, rel_tol=1e-12)
    assert math.isclose(thrust, exp_thrust, rel_tol=1e-12), thrust
    assert math.isclose(drag, exp_drag, rel_tol=1e-12), drag


def test_vtail_lift_slope_formula():
    """AVT = 2*pi/(1 + 2/ARVT)."""
    assert math.isclose(lift_curve_slope(1.5), 2.0 * math.pi / (1.0 + 2.0 / 1.5), rel_tol=1e-12)


def test_rudder_effectiveness_cubic():
    """EFFECTV = .014844 + 2.7358 r - 4.4679 r^2 + 3.0306 r^3 (r = SR/SV)."""
    r = 0.27
    exp = 0.014844 + 2.7358 * r - 4.4679 * r ** 2 + 3.0306 * r ** 3
    assert math.isclose(rudder_effectiveness(r), exp, rel_tol=1e-12)


#: Dommasch, Sherby & Connolly, *Airplane Aerodynamics*, figs 12:3 and 12:4
#: (pp. 384-385), digitised -- one owner, ``tests/data/dommasch_fig_12.json``,
#: which states its source and reading accuracy and is also what
#: ``scripts/render_theory_figures.py`` plots in chapter 5.
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data",
                       "dommasch_fig_12.json"), encoding="utf-8") as _fh:
    _DOMMASCH = json.load(_fh)
_FIG_12_3_DEFL = tuple(_DOMMASCH["fig_12_3"]["deflection_deg"])
_FIG_12_3 = {float(k): tuple(v) for k, v in _DOMMASCH["fig_12_3"]["delta_cl"].items()}


def _chart_misfit(surface: str, ratio: float) -> float:
    """RMS relative misfit of ``k * EF(d) * d`` to fig 12:3's curve, ``k`` the
    one free small-deflection slope (least squares)."""
    y = _FIG_12_3[ratio]
    m = [large_deflection_factor(d, ratio, surface=surface) * d for d in _FIG_12_3_DEFL]
    k = sum(a * b for a, b in zip(y, m)) / sum(b * b for b in m)
    return math.sqrt(sum(((k * b - a) / a) ** 2 for a, b in zip(y, m)) / len(y))


def test_the_rudder_chart_is_onengouts_own_listing():
    """ONENGOUT.BAS lines 10040-10070 (Appendix C, "SUBROUTINE TO ADJUST DA/DE
    FOR LARGE DEFLECT OF RUDDER"), replayed (#453). SELECT.BAS lists the same
    subroutine with other 0.15 and 0.30 curves; the march must not run on those."""
    for d in (0.0, 5.0, 12.0, 25.0):
        ef15 = 1.002429 - 9.214286e-4 * d - 2.84286e-4 * d ** 2
        ef30 = 1.009571 - 6.05794e-3 * d - 3.19524e-4 * d ** 2 + 3.555555e-6 * d ** 3
        ef40 = 1.010976 - 2.866663e-3 * d - 1.110476e-3 * d ** 2 + 2.266667e-5 * d ** 3
        assert math.isclose(large_deflection_factor(d, 0.15, surface="rudder"), ef15, rel_tol=1e-12)
        assert math.isclose(large_deflection_factor(d, 0.30, surface="rudder"), ef30, rel_tol=1e-12)
        assert math.isclose(large_deflection_factor(d, 0.35, surface="rudder"),
                            ef30 + 0.5 * (ef40 - ef30), rel_tol=1e-12)
    # The march itself asks for the rudder's curves, not merely the helper.
    import inspect
    assert 'surface="rudder"' in inspect.getsource(oeo)
    assert 'surface="elevator"' not in inspect.getsource(oeo)


def test_the_rudder_chart_closes_on_dommasch_fig_12_3():
    """**Closure gate (#453).** The listing is a fit of a published figure, so the
    figure is the independent reference a listing replay cannot be: each rudder
    curve, times one free small-deflection slope, reproduces fig 12:3's curve.
    Measured rms misfit: 0.15 2.8 %, 0.20 1.2 %, 0.30 1.4 %, 0.40 1.8 %."""
    for ratio in _FIG_12_3:
        assert _chart_misfit("rudder", ratio) < 0.035, ratio  # band: a cubic fit of a hand-digitised book figure, read to about ±0.01 in lift coefficient
    # And at the fixture set's rudder ratios the factor itself, slope taken
    # from the figure's first three points: within 0.02 of the chart to 25 deg.
    y, d = _FIG_12_3[0.30], _FIG_12_3_DEFL
    k = sum(a / b for a, b in zip(y[:3], d[:3])) / 3.0
    for defl, dcl in zip(d, y):
        if 6 < defl <= 26:
            assert abs(large_deflection_factor(defl, 0.30, surface="rudder") - dcl / (k * defl)) < 0.02, defl


def test_selects_elevator_curves_are_the_listed_ones_and_sit_below_the_figure():
    """The deliberate half of #453's decision, stated where it can be read:
    SELECT.BAS's own 0.30 curve is kept for the elevator although it does not
    follow fig 12:3 -- it loses a quarter of the effectiveness by 10 deg where
    the figure is still near linear. It is the curve Appendix A's unchecked
    manoeuvre loads were printed from, and above ratio 0.40, where the chart is
    extrapolated, it gives the larger factor."""
    y, d = _FIG_12_3[0.30], _FIG_12_3_DEFL
    k = sum(a / b for a, b in zip(y[:3], d[:3])) / 3.0
    chart_at_9 = y[d.index(9)] / (k * 9)
    assert large_deflection_factor(9.0, 0.30, surface="elevator") < chart_at_9 - 0.10
    for defl in (10.0, 20.0, 30.0):
        assert (large_deflection_factor(defl, 0.444, surface="elevator")
                > large_deflection_factor(defl, 0.444, surface="rudder"))


def test_the_small_deflection_cubic_sits_on_or_above_dommasch_fig_12_4():
    """EFFECTV, the cubic in the area ratio both listings carry, against the
    one published curve of the same quantity to hand: fig 12:4's flap
    effectiveness parameter divided by the section lift slope (0.09 per degree,
    the book's own worked example). The listings name no source for the cubic,
    so this is a comparison, not a derivation: within 5 % over ratios 0.30-0.38,
    and above the figure (the larger load) at smaller ratios, by 24 % at 0.15."""
    f = _DOMMASCH["fig_12_4"]
    a0 = _DOMMASCH["section_lift_slope_per_deg"]
    for ratio, slope in zip(f["chord_ratio"], f["dcl_ddelta_per_deg"]):
        tau, cubic = slope / a0, rudder_effectiveness(ratio)
        if ratio >= 0.30:
            assert math.isclose(cubic, tau, rel_tol=0.05), ratio  # band: a cubic of unnamed source against a digitised book figure; measured +4.7 % to -3.2 %
        else:
            assert tau < cubic < 1.25 * tau, ratio
    # The digitisation itself, against the one value the book prints (p386).
    assert math.isclose(f["dcl_ddelta_per_deg"][f["chord_ratio"].index(0.27)], 0.0405, abs_tol=1.5e-4)  # band: the digitised curve reads 0.0406, its own reading error


# --------------------------------------------------------------------------- #
# Refactor parity: the shared helpers must equal SELECT's private ones
# --------------------------------------------------------------------------- #
def test_shared_helpers_match_select():
    p = io.load_project(_GA)
    vt = p.vtail_loads
    assert math.isclose(sel._avt(vt), lift_curve_slope(vt.aspect_ratio_vtail), rel_tol=1e-12)
    assert math.isclose(sel._effectv(vt),
                        rudder_effectiveness(vt.rudder_area_sqft / vt.vtail_area_sqft), rel_tol=1e-12)
    for defl in (0.0, 5.0, 12.0, 25.0):
        for ratio in (0.0, 0.1, 0.2, 0.35, 0.5):
            assert math.isclose(sel._ef(defl, ratio),
                                large_deflection_factor(defl, ratio, surface="elevator"),
                                rel_tol=1e-12)


# --------------------------------------------------------------------------- #
# Integration / physics closure
# --------------------------------------------------------------------------- #
def test_recovery_and_peak_yaw_rate():
    """A controllable case recovers (THETA swings back through 0) and the yaw rate
    peaks before the rudder brings it back -- the basic 23.367 transient shape."""
    p = _twin()
    rows, s = oeo.simulate(oeo._case_inputs(p, float(p.speeds.chosen_vc)))
    assert s.recovered
    assert rows[-1].theta < 0.0                       # swung back through zero
    assert s.max_tail_load_lb > 0.0
    assert s.max_yaw_rate_deg_s > 0.0
    peak = max(range(len(rows)), key=lambda i: rows[i].theta_dot)
    assert rows[peak].theta_dot < rows[0].theta_dot or rows[-1].theta_dot < rows[peak].theta_dot
    assert math.isclose(rows[peak].theta_dot, s.max_yaw_rate_deg_s, rel_tol=REL)


def test_time_step_convergence():
    """Halving the Euler step changes the max tail load by only a few percent
    (first-order integration converges)."""
    p = _twin()
    _, s_coarse = oeo.simulate(oeo._case_inputs(p, float(p.speeds.chosen_vc)))
    p.one_engine_out.time_step_s = 0.025
    _, s_fine = oeo.simulate(oeo._case_inputs(p, float(p.speeds.chosen_vc)))
    assert math.isclose(s_coarse.max_tail_load_lb, s_fine.max_tail_load_lb, rel_tol=0.05), (  # band: Euler step halved
        s_coarse.max_tail_load_lb, s_fine.max_tail_load_lb)


def test_below_vmc_flagged_not_recovered():
    """At a low speed the rudder can't arrest the yaw; the run is bounded and flagged."""
    p = _twin()
    _, s = oeo.simulate(oeo._case_inputs(p, 50.0))
    assert not s.recovered
    assert s.time_to_recovery_s <= oeo._MAX_SIM_TIME_S


# --------------------------------------------------------------------------- #
# run() structure + time_history + io round-trip
# --------------------------------------------------------------------------- #
def test_run_structure():
    p = _twin()
    mr = oeo.run(p)
    assert mr.module == "one_engine_out"
    # One case per speed **per engine** (note 44 OR-173): failing one engine
    # loads the fin in one sense only, and a fin is sized for both.
    titles = [c.title for c in mr.conditions]
    assert len(titles) == 3 * len({c.case_ref.condition.split("engine ")[-1]
                                   for c in mr.conditions}) or len(titles) == 6
    assert titles[0].startswith("One engine out — VC (ultimate)")
    assert {t.split(" (engine")[0] for t in titles} == {
        "One engine out — VC (ultimate)", "One engine out — VD (limit)",
        "One engine out — VS"}
    keys = {v.key for v in mr.conditions[0].values}
    # ``fy_side``, not ``max_tail_load``: the case index maps loads by key, and
    # under the old key every 23.367 row reached the published case file with no
    # load in it at all (note 44 OR-180).
    assert {"fy_side", "max_yawing_velocity", "engine_thrust", "windmill_drag"} <= keys
    assert "max_tail_load" not in keys


def test_safety_factors_by_failure_mode():
    """M1-5 (review T7): the 23.367(a)(2) VC loads are ultimate (SF 1.0 -- limit
    treated as ultimate); the (a)(1) VD fuel-flow case and the VS (VMC substitute)
    case are limit (SF 1.5). See Ref 1 Ch 11 p87 / 14 CFR 23.367(a)(1)-(2)."""
    p = _twin()
    mr = oeo.run(p)
    sf = {c.title.split(" (engine")[0]: c.safety_factor for c in mr.conditions}
    assert sf["One engine out — VC (ultimate)"] == 1.0   # 23.367(a)(2) turbine failure -> ultimate
    assert sf["One engine out — VD (limit)"] == 1.5      # 23.367(a)(1) fuel-flow -> limit
    assert sf["One engine out — VS"] == 1.5              # VMC substitute -> limit
    # The regulatory basis is carried on each condition's note.
    vc = next(c for c in mr.conditions
              if c.title.split(" (engine")[0].endswith("VC (ultimate)"))
    assert "23.367(a)(2)" in vc.note and "ULTIMATE" in vc.note


def test_load_case_owns_sf_and_speed_range():
    """The SF is an attribute of the case definition (its LIMIT/ULTIMATE
    classification), not the speed; the case also carries the speed range it is
    considered over, and is evaluated at the range's critical (high) end."""
    p = _twin()
    cases = {lc.label: lc for lc in oeo._load_cases(p, p.one_engine_out)}
    vc, vd, vs = cases["VC (ultimate)"], cases["VD (limit)"], cases["VS"]
    # SF follows the case's classification, not its speed.
    assert (vc.load_class, vc.safety_factor) == ("ULTIMATE", 1.0)   # 23.367(a)(2)
    assert (vd.load_class, vd.safety_factor) == ("LIMIT", 1.5)      # 23.367(a)(1) -- a failure, still 1.5
    assert (vs.load_class, vs.safety_factor) == ("LIMIT", 1.5)
    # The case defines a speed range; it is evaluated at the critical (high) end.
    assert vc.v_hi_kt == float(p.speeds.chosen_vc)
    assert vd.v_hi_kt == float(p.speeds.chosen_vd)
    assert vc.v_lo_kt <= vc.v_hi_kt and vd.v_lo_kt <= vd.v_hi_kt  # VMC floor <= ceiling


def test_rendered_loads_are_limit_and_each_case_states_its_sf():
    """Each case's SF: the VC ultimate case at 1.0, the VD/VS limit cases at 1.5
    (M1-5).

    **This is note 49 OR-118a's worked example.** One-engine-out is a *mixed*
    table -- VC is computed already ultimate (23.367(a)(2), SF = 1.0) while VD
    and VS are limit at 1.5 -- so its shared column headers cannot state a
    single basis and are plain. The distinction is carried per row by the ``SF``
    cell, which is the job OR-116 gives that column: ``SF = 1.0`` reads "already
    ultimate, apply nothing further", anything else "limit, apply this in
    sizing". A header marked ``-ULT`` here would have claimed the VD and VS rows
    were ultimate too.
    """
    from sloads import report
    p = _twin()
    rows = {r["Condition"].split(" (engine")[0]: r
            for r in report.load_cases_to_rows(oeo.run(p).conditions)}
    vc = rows["one engine out — VC (ultimate)"]
    vd = rows["one engine out — VD (limit)"]
    assert vc["SF"] == "1.000" and vd["SF"] == "1.500"  # note 65 D-65.6
    load_cols = [k for k in vc if "load" in k.lower() or "moment" in k.lower() or "Thrust" in k]
    assert load_cols and not any("-ULT" in k for k in load_cols)
    # OR-180: and the row actually carries a load. Under the old key every one
    # of these rows had an ID, a regulation, a speed, a factor and nothing else.
    assert vc["Side load (lb)"] and vd["Side load (lb)"]


def test_time_history_matches_case():
    p = _twin()
    rows = oeo.time_history(p, "VC (ultimate)")
    rows2, _ = oeo.simulate(oeo._case_inputs(p, float(p.speeds.chosen_vc), mech_failure=True))
    assert len(rows) == len(rows2)
    assert math.isclose(rows[-1].lt, rows2[-1].lt, rel_tol=1e-12)


def test_missing_slice_raises():
    p = _twin()
    p.one_engine_out = None
    try:
        oeo.run(p)
        assert False, "expected ValueError"
    except ValueError:
        pass


#: The shipped fixtures that can execute ONENGOUT, with the engine each carries and
#: its EASA TCDS IM.E.041 issue 07 (20 Dec 2023) §5 sea-level ratings, converted from
#: the certificated kW at 745.7 W/shp and rounded to the nearest 10 shp:
#:
#:   PW120  max take-off 1491 kW = 1999.5 shp -> 2000; max continuous 1268 kW = 1700.4 -> 1700
#:   PW121  max take-off 1603 kW = 2149.7 shp -> 2150; max continuous 1454 kW = 1949.8 -> 1950
#:
#: Both fields are entered rather than left to ``_engine_power``'s fallback: which
#: rating a case runs at is the user's choice (``use_takeoff_power``), and a fallback
#: makes that choice silently when only one field is present.
_TURBOPROP_FIXTURES = {
    "atr42_300.project.json": (2000.0, 1700.0),
}


def test_no_propeller_disc_is_refused():
    """**M4-3(b) enforcement gate (issue #4).** The 23.367 model is propeller-only
    (:data:`PROPELLER_ONLY_NOTE`); with a 0-in disc the Glauert windmill term is
    identically zero and the transient never recovers, so a failed engine with no
    propeller diameter is *refused* rather than simulated. The gate is the disc, not
    ``engine_type`` -- ``EngineType`` has no turbofan member (the regional-jet
    fixture is entered as ``T`` with a 0-in disc). Both ``run`` and
    ``time_history`` share the choke point."""
    import pytest

    from sloads.models import MissingInputError

    p = io.load_project(os.path.join(_EXAMPLES, "atr42_300.project.json"))
    assert p.one_engine_out is not None
    p.engines[p.one_engine_out.failed_engine_index] = replace(
        p.engines[p.one_engine_out.failed_engine_index], prop_diameter_in=0.0)
    with pytest.raises(MissingInputError, match="no propeller diameter"):
        oeo.run(p)
    with pytest.raises(MissingInputError, match="PROPELLER"):
        oeo.time_history(p, "VC (ultimate)")
    # A shipped turbofan (0-in disc, entered as ``T``) is refused on the disc even
    # when a shaft-power surrogate is supplied -- the case that motivated the gate.
    jet = io.load_project(os.path.join(_EXAMPLES, "concept_regional_jet.project.json"))
    jet.engines = [replace(e, takeoff_hp=7000.0, max_cont_hp=6000.0) for e in jet.engines]
    jet.one_engine_out = replace(p.one_engine_out, failed_engine_index=0)
    jet.vtail_loads = jet.vtail_loads or p.vtail_loads
    with pytest.raises(MissingInputError, match="no propeller diameter"):
        oeo.run(jet)
    # The enforcement is part of the single-owner statement.
    assert "refuses to run" in oeo.PROPELLER_ONLY_NOTE


def test_the_shipped_turboprops_execute_onengout():
    """**The fixture-coverage gate.** ONENGOUT must run on shipped data, not only on
    constructed inputs — every engine carries both ratings, every speed case produces a
    positive tail load, and the high-speed cases recover.

    Every case recovers, VS included: until #389 the ATR's VS march ran to the
    60 s bound on a statistical fin half the airplane's (70 sq ft) and was
    stated in band as NOT recovered; on the measured fin (125.5 sq ft) it
    recovers at 23.6 deg of yaw. Asserted, so that a change which quietly
    stopped a case recovering has to say so here."""
    for name, (takeoff, max_cont) in _TURBOPROP_FIXTURES.items():
        p = io.load_project(os.path.join(_EXAMPLES, name))
        for e in p.engines:
            assert e.takeoff_hp == takeoff, (name, e.engine_designation, e.takeoff_hp)
            assert e.max_cont_hp == max_cont, (name, e.engine_designation, e.max_cont_hp)

        result = oeo.run(p)
        titles = [c.title for c in result.conditions]
        # Three speed cases for each of the two engines (OR-173).
        assert len(titles) == 6, (name, titles)
        for cond in result.conditions:
            values = {v.label: v.value for v in cond.values}
            # Signed by the failed engine's side now, so the *magnitude* is what
            # is positive: the sense is the fin's and is asserted below.
            assert abs(values["Max tail load"]) > 0.0, (name, cond.title)
            assert values["Engine thrust"] > 0.0 and values["Windmill drag"] > 0.0, (
                name, cond.title)
            assert "NOT recovered" not in cond.note, (name, cond.title)
        # Both senses present: the two engines sit either side of the centreline
        # and their failures load the fin opposite ways (OR-173).
        loads = [v.value for c in result.conditions for v in c.values
                 if v.key == "fy_side"]
        assert any(x > 0 for x in loads) and any(x < 0 for x in loads), (name, loads)


# --------------------------------------------------------------------------- #
# Applicability (#84, C210-43): the condition has to exist before it is simulated
# --------------------------------------------------------------------------- #
def _single(bl=0.0):
    """The GA6 single with a one_engine_out slice -- the C210's shape: one engine,
    on the centreline, with the transient inputs filled in."""
    p = _twin()
    e = p.engines[0]
    p.engines = [replace(e, engine_designation="ONLY", engine_cg=(22.0, bl, -10.0))]
    p.engine_layout = EngineLayout.SINGLE_NOSE
    return p


def test_a_single_engine_airplane_is_refused_not_simulated():
    """The C210-43 defect: with one engine the yaw forcing is ``thrust * 0``, so the
    march reported zero tail load, zero yaw rate and "NOT recovered ...
    uncontrollable" -- a false verdict about a condition the airplane cannot have."""
    import pytest

    from sloads.applicability import ENGINE_FAILURE_NA_LEAD, engine_failure_not_applicable
    from sloads.models import MissingInputError

    p = _single()
    reason = engine_failure_not_applicable(p)
    assert reason and reason.startswith(ENGINE_FAILURE_NA_LEAD), reason
    with pytest.raises(MissingInputError, match="does not apply"):
        oeo.run(p)
    with pytest.raises(MissingInputError, match="does not apply"):
        oeo.time_history(p, "VC (ultimate)")


def test_a_twin_whose_failed_engine_is_on_the_centreline_is_refused_too():
    """The half a ``len(engines) < 2`` test misses: two engines, but the *failed* one
    at BL 0 has no moment arm either, so the transient has no forcing in it."""
    import pytest

    from sloads.applicability import engine_failure_not_applicable
    from sloads.models import MissingInputError

    p = _twin()
    p.engines[0] = replace(p.engines[0], engine_cg=(22.0, 0.0, -10.0))
    p.one_engine_out = replace(p.one_engine_out, failed_engine_index=0)
    assert "BL 0" in (engine_failure_not_applicable(p) or "")
    with pytest.raises(MissingInputError, match="does not apply"):
        oeo.run(p)

    # ...and failing the *other* engine is a real condition again.
    p.one_engine_out = replace(p.one_engine_out, failed_engine_index=1)
    assert engine_failure_not_applicable(p) is None
    assert len(oeo.run(p).conditions) == 3


def test_applicability_does_not_speak_for_an_unfinished_project():
    """No engines and no layout is a project that is not done, not an airplane
    without the condition -- the module's own "needs Project.engines" refusal says
    that better, so the predicate stays silent and lets it."""
    from sloads.applicability import engine_failure_not_applicable

    p = _twin()
    p.engines = []
    p.engine_layout = None
    assert engine_failure_not_applicable(p) is None
    # With the layout stating a single, the answer is settled without engine rows.
    p.engine_layout = EngineLayout.SINGLE_NOSE
    assert "does not apply" in (engine_failure_not_applicable(p) or "")


def test_the_coverage_table_and_the_module_cannot_disagree():
    """Rule-3 tie: 23.367's coverage row reads the same predicate the module refuses
    on, so the report can never mark the condition analysable while the module
    declines it. (Coverage adds its own turbopropeller clause on top -- the
    regulation's scope, where this is the model's; ``PROPELLER_ONLY_NOTE``.)"""
    from sloads.applicability import engine_failure_not_applicable
    from sloads.report import coverage

    row = next(r for r in coverage.FAR23_SUBPART_C if r.far == "23.367")
    assert row.na_when is not None
    for name in ("atr42_300.project.json",):
        p = io.load_project(os.path.join(_EXAMPLES, name))
        assert engine_failure_not_applicable(p) is None, name
    for project in (_single(), _twin()):
        if engine_failure_not_applicable(project):
            assert row.na_when(project), "coverage must agree the condition is absent"


def test_io_roundtrip():
    """The one_engine_out slice (and VTailLoadsInput.xv50) round-trip; an older file
    without the slice still loads (None)."""
    p = io.load_project(_GA)
    assert io.project_from_dict(io.project_to_dict(p)).one_engine_out is None
    p.one_engine_out = OneEngineOutInput(thrust_decay_time_s=0.5, windmill_drag_time_s=1.0,
                                         rudder_travel_time_s=0.3, failed_engine_index=1)
    p.vtail_loads.xv50 = 270.0
    p2 = io.project_from_dict(io.project_to_dict(p))
    assert p2.one_engine_out.thrust_decay_time_s == 0.5
    assert p2.one_engine_out.failed_engine_index == 1
    assert p2.vtail_loads.xv50 == 270.0


# --------------------------------------------------------------------------- #
# #333: the low end, its altitude, the mass state, and the unrecovered statement
# --------------------------------------------------------------------------- #
def test_an_entered_vmc_replaces_vs_as_the_low_end():
    """#333 ruling 1: a cited VMC is the low end of both 23.367(a) ranges and
    its own LIMIT case, labelled VMC; blank keeps VS and the basis says it is
    the Method's substitute (Ref 1 Ch 11 p87)."""
    p = _twin()
    blank = {lc.label: lc for lc in oeo._load_cases(p, p.one_engine_out)}
    assert "VS" in blank and blank["VS"].low_end
    assert "substituted for VMC" in blank["VS"].basis
    p.one_engine_out.vmc_kt = 72.0
    cases = {lc.label: lc for lc in oeo._load_cases(p, p.one_engine_out)}
    assert set(cases) == {"VC (ultimate)", "VD (limit)", "VMC"}
    assert cases["VMC"].v_hi_kt == 72.0 and cases["VMC"].low_end
    assert cases["VMC"].safety_factor == 1.5
    assert cases["VC (ultimate)"].v_lo_kt == cases["VD (limit)"].v_lo_kt == 72.0


def test_a_non_positive_vmc_is_refused_by_name():
    p = _twin()
    for bad in (0.0, -80.0):
        p.one_engine_out.vmc_kt = bad
        try:
            oeo._load_cases(p, p.one_engine_out)
        except ValueError as exc:
            assert "minimum control speed" in str(exc)
        else:
            raise AssertionError(f"vmc_kt={bad} was accepted")


def test_the_low_end_flies_at_the_takeoff_altitude():
    """#333 ruling 1: VC/VD at the shoulder (Ref 1 p87), the low end at the
    take-off altitude -- and each condition states its own on ``CaseRef``,
    which is what ``tail_span`` and the deck read."""
    p = _twin()
    p.speeds.shoulder_altitude_ft = 8000.0
    p.one_engine_out.takeoff_altitude_ft = 1500.0
    for fc in oeo.vtail_cases(p):
        want = 1500.0 if fc.load_case.low_end else 8000.0
        assert fc.inputs.alt_ft == want, fc.title
    for c in oeo.run(p).conditions:
        want = 1500.0 if c.title.startswith("One engine out — VS") else 8000.0
        assert c.case_ref.altitude_ft == want, c.title
    for cond in oeo.vtail_conditions(p):
        assert oeo.condition_altitude_ft(cond) == cond.case_ref.altitude_ft


def test_the_mass_basis_is_the_heaviest_flight_loading_aft_most_among_ties():
    """#333 ruling 4, on the ATR and the rod basis, the original program's: eight
    FLIGHT cases, four at MTOW; the march
    takes ``aft gross`` (the aft-most of those), and its IZZ and CG are
    WTONECG's inertia of that loading's items -- not the all-items loading,
    17.6 % over MTOW."""
    from sloads.modules.weight_onecg import weights_and_inertia

    p = io.load_project(os.path.join(_EXAMPLES, "atr42_300.project.json"))
    p.weight.inertia_basis = "rod_estimate"
    cg, loading = oeo.mass_basis(p)
    assert cg.name == "aft gross"
    v = {lv.key: lv.value for lv in weights_and_inertia(list(loading.items)).values}
    for fc in oeo.vtail_cases(p):
        assert fc.mass_case == "aft gross"
        # The stored slice ONENGOUT reads is at twelve significant figures (#532).
        assert math.isclose(fc.inputs.izz, v["izz"], rel_tol=1e-11)
        assert math.isclose(fc.inputs.xcg, v["xbar_fus_station"], rel_tol=1e-11)
    ceiling = [c for c in p.mass.cases if c.ceiling]
    assert len(ceiling) == 1 and loading.weight_lb < ceiling[0].weight_lb  # the all-items state it replaced


def test_the_march_reads_its_mass_state_from_wtonecgs_one_owner():
    """Design note 70 G-70.3: ONENGOUT's mass state *is* the WTONECG row of the
    mass-basis case -- one owner, no second computation -- on every fixture
    that has a FLIGHT basis."""
    from sloads.modules.weight_onecg import case_mass_properties

    for name in ("atr42_300", "baron_58", "concept_regional_jet", "ga6_normal"):
        p = io.load_project(os.path.join(_EXAMPLES, f"{name}.project.json"))
        basis = oeo.mass_basis(p)
        if basis is None:
            continue
        state = oeo._mass_state(p)
        rows = {r.name: r for r in case_mass_properties(p).rows if not r.ceiling}
        assert state == rows[basis[0].name], name
        assert not state.ceiling


def test_the_march_and_the_deck_parent_share_one_mass_basis():
    """With no march loading named, the deck's OEI parent CG case is the mass basis
    (``engine_out_cases._heaviest_derivable`` delegates)."""
    from sloads.cg_cases import flight_cases
    from sloads.mass_distribution import derive_case_loadings
    from sloads.modules.balance.engine_out_cases import _heaviest_derivable

    for name in ("atr42_300", "baron_58"):
        p = io.load_project(os.path.join(_EXAMPLES, f"{name}.project.json"))
        loadings = {ld.name: ld for ld in derive_case_loadings(p)}
        cgs = {c.name: c for c in flight_cases(p)}
        assert _heaviest_derivable(p, loadings, cgs).name == oeo.mass_basis(p)[0].name


def test_no_derivable_flight_loading_is_refused_not_sized_on_all_items():
    """#333 ruling 4: with no FLIGHT case there is no stated airplane state, and
    falling back to the all-items loading would size above MTOW silently."""
    from sloads.models.enums import AnalysisKind

    p = _twin()
    for c in p.weight.cg_cases:
        c.analyses = {a for a in c.analyses if a != AnalysisKind.FLIGHT} or {AnalysisKind.GROUND}
    try:
        oeo.run(p)
    except MissingInputError as exc:
        assert "FLIGHT" in str(exc)
    else:
        raise AssertionError("ONENGOUT ran with no FLIGHT loading")
    p.one_engine_out.izz_slugft2, p.one_engine_out.xcg_in = 2000.0, 85.0
    assert oeo.run(p).conditions  # both entered: no mass basis needed


def test_an_unrecovered_case_is_stated_on_every_surface():
    """#333 ruling 2: a VS case that does not recover (here the ATR with its
    rudder throw cut to 8 deg, ``fixtures.unrecovered_turboprop``; the shipped
    ATR recovers at every speed since #389) is warned by name with its speed,
    altitude, fin incidence and load, and the deck's record names it with the
    same numbers in deck-safe units."""
    from fixtures import unrecovered_turboprop
    from sloads.modules.balance import build_balanced_cases
    from sloads.validation import consistency_warnings

    p = unrecovered_turboprop()
    lost = [fc for fc in oeo.vtail_cases(p) if not fc.recovered]
    assert [fc.load_case.label for fc in lost] == ["VS", "VS"]
    warned = [w for w in consistency_warnings(p) if w.code == "oei_case_not_recovered"]
    assert len(warned) == len(lost)
    for w, fc in zip(warned, lost):
        assert w.page == "one_engine_out"
        assert "KEAS at 0 ft" in w.message.render(UnitSystem.IMPERIAL).replace("0.0 ft", "0 ft")
        assert "enter the cited VMC" in w.message.render(UnitSystem.IMPERIAL)
    skipped = []
    build_balanced_cases(p, skipped)
    record = [s for s in skipped if s.code == "not-recovered"]
    assert len(record) == len(lost)
    for s in record:
        assert "KEAS at" in s.name and "deg fin incidence" in s.name
        assert " lb" not in s.detail  # rendered into the SI deck as written


def test_a_refused_vs_refuses_rather_than_dropping_the_low_end_case():
    """#344. With no VMC entered the low end is VS. A STRSPEED refusal of a
    present-but-invalid input used to read as "no VS", and the 23.367 low-end
    case vanished with nothing said; it now refuses by name. No aero (a
    ``MissingInputError``) is the documented gap and still runs without it."""
    from unittest import mock

    p = io.load_project(os.path.join(_EXAMPLES, "baron_58.project.json"))
    p = replace(p, one_engine_out=replace(p.one_engine_out, vmc_kt=None))
    where = "sloads.modules.structural_speeds.design_speed_values"
    with mock.patch(where, side_effect=ValueError("a stubbed STRSPEED refusal")):
        try:
            oeo.vtail_cases(p)
        except ValueError as err:
            assert "a stubbed STRSPEED refusal" in str(err)
        else:
            raise AssertionError("a refused VS was read as no VS")
    with mock.patch(where, side_effect=MissingInputError("no aero coefficients")):
        labels = {c.load_case.label for c in oeo.vtail_cases(p)}
    assert labels and "VS" not in labels, labels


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

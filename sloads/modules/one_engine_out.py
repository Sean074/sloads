"""One-engine-out vertical-tail loads (ONENGOUT.BAS, Reference 1 Ch 11).

FAR 23.367 (unsymmetrical loads due to engine failure). When the critical engine
fails on a multi-engine airplane, the residual thrust/windmill-drag asymmetry yaws
the airplane about its vertical axis; the pilot -- assumed to act at the peak yaw
rate but not earlier than 2 s after the failure (23.367(b)) -- applies full rudder
over a finite travel time and recovers. ONENGOUT integrates that yaw transient and
reports the **maximum vertical-tail load**.

This is a time-marching simulation (``time_step_s`` step), not a static
condition like SELECT's v-tail loads -- but it shares SELECT's v-tail aero terms
(``lift_curve_slope`` AVT, ``rudder_effectiveness`` EFFECTV, ``large_deflection_factor``
EF; see :mod:`sloads.modules._vtail`). Per ONENGOUT.BAS, with ``Q = V^2/295``:

    SLOPELT25 = AVT/57.3                                 # per deg
    VTFPS     = (V/sqrt(sigma)) * 1.15 * 88/60           # true airspeed, ft/s
    THRUST    = MAXHP*550*.85 / VTFPS                    # engine thrust, lb
    DRAG      = .85*.232*(.002378*sigma)*VTFPS^2*DIA^2   # windmill drag, lb (Glauert)
                # -- or C_D*q*pi*DIA^2/4 with an entered C_D (note 66 D-66.12b)
    LT25 = (THETA + damp)*SLOPELT25*Q*SVT/144            # angle-of-attack load (25% MAC)
    LT50 = EF*EFFECTV*SLOPELT25*RUD*Q*SVT/144            # camber/rudder load (50% MAC)
    MOM  = thrust/windmill schedule - LT25*(XT25-XCG) - LT50*(XT50-XCG)
    THETA2DOT = MOM/12/IZZ*57.3
    THETADOT  = THETADOT + THETA2DOT*DT                  # the rate first, then
    THETA     = THETA + THETADOT*DT + .5*THETA2DOT*DT^2  # the angle on the new rate
                # (Reference 1 Ch 11 p. 88), marched until recovery (THETA<0).

Units mirror the BASIC: vertical-tail/rudder areas in **square inches**, stations and
butt line in **inches**, ``IZZ`` in **slug-ft^2**, angles in **degrees**.

Validation note: Appendix B (the 10-place twin turboprop) -- the printed one-engine-out
oracle -- is **absent** from the available copy of Reference 1 (it carries only the
Appendix A GA single; the FAA User's Guide Ch 22 gives partial inputs and no output
numbers). C9 is therefore locked at the sub-formula level (each step exact to
ONENGOUT.BAS) plus integration/physics closure; the printed twin oracle stays a
deferred item. The shipped twin-turboprop fixture (``atr42_300``) executes
this module end to end -- it carries take-off and max-continuous shaft power
from EASA TCDS IM.E.041 -- and ``tests/test_one_engine_out.py`` gates that it
keeps doing so.

**Coverage limitation:** :data:`PROPELLER_ONLY_NOTE` -- the model is propeller-only.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import List, NamedTuple, Optional, Sequence, Tuple

from .. import load_types
from ..airplane_inertia import flight_inertias
from ..applicability import engine_failure_not_applicable
from ..case_ids import VTAIL_BAND_ONENGOUT, CaseIdAllocator, band_last
from ..cg_cases import flight_cases
from ..constants import (
    CORRECTIVE_DELAY_S,
    DEG_PER_RAD,
    FEATHERED_PROP_DRAG_COEFF,
    FT_LB_S_PER_HP,
    IN2_PER_FT2,
    IN_PER_FT,
    KT_TO_FPS,
    LBIN2_PER_SLUGFT2,
    OEI_SWEEP_POINTS,
    PROP_EFFICIENCY,
    RHO_SL,
    ULTIMATE_FACTOR,
    dynamic_pressure_psf,
    standard_atmosphere,
)
from ..mass_distribution import derive_case_loadings
from ..models import (
    CaseRef,
    ConditionResult,
    CriticalCondition,
    EngineInput,
    LoadValue,
    MassCase,
    MissingInputError,
    ModuleResult,
    OneEngineOutInput,
    Project,
    VTailLoadsInput,
)
from ..picks import extreme
from ..power import SUBSTITUTE_SUFFIX
from ..registry import register
from ..resolution import resolved
from ..units import Quantity, UnitText, format_value, unit_text
from ._vtail import large_deflection_factor, lift_curve_slope, rudder_effectiveness
from .weight_onecg import mass_basis

MODULE_NAME = "one_engine_out"

#: The 23.367 asymmetry model is **propeller-only**, and this is the single owner
#: of that statement (report stamp, spec and UI quote it rather than paraphrase).
#: Both terms of the yawing moment are propeller relations taken straight from
#: ONENGOUT.BAS: the live engine's thrust is ``HP*550*0.85/V`` (shaft power over
#: true airspeed) and the failed engine's drag is Glauert windmilling on the disc,
#: ``~DIA^2``. Neither has a turbofan/turbojet form here -- run against a fan
#: installation the thrust term is a shaft-power surrogate and the windmill term
#: collapses to zero with the propeller diameter, which understates the asymmetry
#: and mis-times it. FAR 23.367(a) is itself turbopropeller-specific (Ref 1 Ch 11
#: p87), so this is a gap in coverage rather than in accuracy. The statement is
#: **enforced** (M4-3(b), 2026-08-16): :func:`_case_inputs` refuses to simulate
#: when the failed engine carries no propeller disc (``prop_diameter_in <= 0``),
#: which is the one signal the model itself depends on -- ``EngineType`` has no
#: turbofan member (a fan installation is entered as ``T`` with a 0-in disc), so
#: engine type cannot be the gate. Reciprocating twins remain runnable: they are
#: propeller installations, and the regulatory turboprop scope of 23.367(a) is
#: carried by the coverage table (``report/coverage.py``), not by this module.
PROPELLER_ONLY_NOTE = (
    "the one-engine-out yaw transient (23.367) is modelled for PROPELLER "
    "installations only -- thrust is shaft power over true airspeed and the "
    "failed-engine drag is Glauert windmilling on the propeller disc, so a "
    "turbofan or turbojet installation is NOT covered and its asymmetry would be "
    "understated; the module refuses to run when the failed engine has no "
    "propeller diameter"
)

_MAX_SIM_TIME_S = 60.0   # bound the march; no recovery by here => uncontrollable (flag it)

#: The statement every case with a pilot feather carries (design note 74
#: D-74.3, owner ruling 2026-11-02): the one owner of its wording.
FEATHER_ASSUMPTION = (
    "The pilot initiates the feather 2 s after the failure (23.367(b); an owner "
    "assumption, since the 2 s is the earliest corrective action, not a "
    "conservative estimate), and the blades reach feather in the entered travel "
    "time; the drag then holds at the feathered propeller's (Torenbeek G-83).")


@dataclass
class HistoryRow:
    """One time step of the yaw transient (ONENGOUT.BAS history line)."""
    time: float
    theta: float          # yaw angle, deg
    theta_dot: float      # yaw rate, deg/s
    theta_2dot: float     # yaw accel, deg/s^2
    lt25: float           # angle-of-attack load (25% MAC), lb
    lt50: float           # camber/rudder load (50% MAC), lb
    lt: float             # total tail load, lb
    rudder_deg: float     # rudder deflection, deg
    moment: float         # net yaw moment, in-lb


@dataclass
class CaseInputs:
    """The resolved scalar inputs for one speed case (BASIC variable names)."""
    arvt: float
    svt_in2: float
    sr_in2: float
    defl_rud_max: float
    xcg: float
    xt25: float
    xt50: float
    v_kt: float
    alt_ft: float
    izz: float
    bleng: float
    maxhp: float
    dia_ft: float
    time2decay: float
    time2drag: float
    inctimerud: float
    dt: float
    #: The failed engine's entered windmilling disc drag coefficient, or
    #: ``None`` for the Glauert bound (note 66 D-66.12b): the drag the march is
    #: forced by and the balanced case applies at the hub, one number.
    windmill_cd: Optional[float] = None
    #: The blade travel time of the pilot's feather, s, or ``None`` for no
    #: feather (design note 74 D-74.3): the drag holds at the peak.
    feather_travel_s: Optional[float] = None
    #: The feathered propeller's disc drag coefficient
    #: (:func:`feathered_drag_cd`), set with ``feather_travel_s``.
    feathered_cd: Optional[float] = None


@dataclass
class CaseSummary:
    """The headline outputs of one one-engine-out speed case."""
    thrust_lb: float
    windmill_drag_lb: float
    max_yaw_rate_deg_s: float
    max_tail_load_lb: float
    lt25_at_peak_lb: float
    lt50_at_peak_lb: float
    time_to_recovery_s: float
    recovered: bool


def engine_thrust_and_drag(c: CaseInputs) -> Tuple[float, float, float]:
    """Engine thrust, windmill drag (lb) and true airspeed (ft/s) at the case speed.

    ONENGOUT.BAS lines 203-211: sea-level-equivalent ``V`` is converted to true
    airspeed via the density ratio, then thrust ``MAXHP*550*.85/VTFPS`` and the
    windmilling-propeller drag ``.85*.232*rho*VTFPS^2*DIA^2`` (Glauert)."""
    sigma = standard_atmosphere(c.alt_ft)[1]
    vtfps = (c.v_kt / sigma ** 0.5) * KT_TO_FPS
    thrust = c.maxhp * FT_LB_S_PER_HP * PROP_EFFICIENCY / vtfps
    rho = RHO_SL * sigma
    drag = 0.85 * 0.232 * rho * vtfps ** 2 * c.dia_ft ** 2
    return thrust, drag, vtfps


def simulate(c: CaseInputs) -> Tuple[List[HistoryRow], CaseSummary]:
    """Integrate the yaw transient for one speed case (ONENGOUT.BAS 203-410).

    Returns the full time history and the case summary (max tail load, max yaw rate,
    time to recovery). Mirrors the BASIC statement order exactly."""
    thrust, _, _ = engine_thrust_and_drag(c)
    drag = windmill_drag(c)
    mom_eng = thrust * c.bleng
    mom_windmill = drag * c.bleng
    slope_lt25 = lift_curve_slope(c.arvt) / DEG_PER_RAD          # per deg
    sr_over_sv = c.sr_in2 / c.svt_in2
    effectv = rudder_effectiveness(sr_over_sv)
    q = dynamic_pressure_psf(c.v_kt)

    theta = theta_dot = theta_2dot = 0.0
    theta_dot_max = lt_max = 0.0
    lt25 = lt50 = 0.0
    defl_rud = 0.0
    time = 0.0
    time_init_rud = time_rud_max = 1.0e9
    mark = False
    lt25_at_peak = lt50_at_peak = 0.0
    rows: List[HistoryRow] = []
    recovered = False
    max_steps = int(_MAX_SIM_TIME_S / c.dt) + 1

    for _ in range(max_steps):
        # Rudder ramp once corrective action has been initiated (line ~205).
        if (time >= CORRECTIVE_DELAY_S and theta_dot < theta_dot_max
                and time < time_rud_max and time >= time_init_rud):
            defl_rud = c.defl_rud_max * (time - time_init_rud) / c.inctimerud
        ef = large_deflection_factor(defl_rud, sr_over_sv, surface="rudder")
        vdamp_fps = theta_dot / DEG_PER_RAD * (c.xt25 - c.xcg) / IN_PER_FT
        vdamp_kt = vdamp_fps / KT_TO_FPS
        damp_angle = DEG_PER_RAD * math.atan(vdamp_kt / c.v_kt)
        slope_lt50 = ef * effectv * slope_lt25
        lt25 = (theta + damp_angle) * slope_lt25 * q * c.svt_in2 / IN2_PER_FT2
        lt50 = (slope_lt50 * defl_rud) * q * c.svt_in2 / IN2_PER_FT2
        lt = lt25 + lt50

        # Net yaw moment: thrust decay then windmill-drag buildup, less the tail loads.
        moment = _moment(time, c, mom_eng, mom_windmill, lt25, lt50)
        theta_2dot = moment / IN_PER_FT / c.izz * DEG_PER_RAD
        theta_dot = theta_dot + theta_2dot * c.dt
        theta = theta + theta_dot * c.dt + 0.5 * theta_2dot * c.dt ** 2

        if theta_dot > theta_dot_max:
            theta_dot_max = theta_dot
        if lt > lt_max:
            lt_max = lt
            lt25_at_peak, lt50_at_peak = lt25, lt50
        if time < CORRECTIVE_DELAY_S:
            defl_rud = 0.0
        # Initiate corrective action at the first t>=2 s where the yaw rate stops rising.
        if time >= CORRECTIVE_DELAY_S and theta_dot < theta_dot_max and not mark:
            time_init_rud = time
            time_rud_max = time_init_rud + c.inctimerud
            mark = True
        if time > time_rud_max:
            defl_rud = c.defl_rud_max

        rows.append(HistoryRow(time, theta, theta_dot, theta_2dot, lt25, lt50, lt,
                               defl_rud, moment))
        time = time + c.dt
        if theta < 0.0:           # recovery complete (yaw swings back through zero)
            recovered = True
            break

    # default: a march with no row took no time
    summary = CaseSummary(
        thrust_lb=thrust, windmill_drag_lb=drag,
        max_yaw_rate_deg_s=theta_dot_max, max_tail_load_lb=lt_max,
        lt25_at_peak_lb=lt25_at_peak, lt50_at_peak_lb=lt50_at_peak,
        time_to_recovery_s=rows[-1].time if rows else 0.0,
        recovered=recovered,
    )
    return rows, summary


#: The Glauert term's disc drag coefficient, ``0.85 * 0.232 * 8 / pi = 0.502``
#: at every speed and altitude: the manual's "can not be more than" (Ch 11 p88).
#: A blank ``EngineInput.windmill_drag_cd`` delivers it, stated as that bound;
#: an entered one above it is warned with both numbers (#343).
GLAUERT_DISC_CD_BOUND = 0.85 * 0.232 * 8.0 / math.pi


def entered_windmill_cd(eng: EngineInput, index: int) -> Optional[float]:
    """Engine ``index``'s entered windmilling disc drag coefficient, or ``None``
    for the Glauert bound -- the one reader of ``EngineInput.windmill_drag_cd``
    in the calc (D-66.12a).

    A coefficient that is not positive is refused by name (#343): a negative
    one turns the failed hub's drag into a forward thrust and zero delivers no
    drag at all, and either closes as cleanly as a right one. Blank is the way
    to the bound. A value above the bound is legal (conservative) and warned,
    ``validation.windmill_drag_cd_range``.
    """
    cd = eng.windmill_drag_cd
    if cd is not None and cd <= 0.0:
        from .engine import engine_name
        raise ValueError(
            f"{engine_name(index, eng)}: windmill_drag_cd is {format_value(cd)}: a windmilling "
            "propeller's disc drag coefficient must be positive -- a negative one "
            "delivers a forward thrust at the failed hub, zero delivers no drag. "
            "Enter the propeller's own value, or blank it to deliver the Glauert "
            f"bound {format_value(GLAUERT_DISC_CD_BOUND)} (#343).")
    return cd


def disc_drag_coefficient(c: CaseInputs, drag_lb: float) -> float:
    """The disc drag coefficient ``drag_lb`` is at the case's speed: the drag
    over the true dynamic pressure times the disc area ``pi * D^2 / 4``.

    Of the Glauert term it is :data:`GLAUERT_DISC_CD_BOUND`, the manual's
    "can not be more than" (Ch 11 p88), which the balanced case states; its
    inverse is :func:`windmill_drag_from_cd`. Both read the density and true
    airspeed :func:`engine_thrust_and_drag` does, so neither restates them.
    """
    return drag_lb / _disc_q_area(c)


def windmill_drag_from_cd(c: CaseInputs, cd: float) -> float:
    """The full windmill drag, lb, of a propeller whose windmilling disc drag
    coefficient is ``cd`` (``EngineInput.windmill_drag_cd``, design note 66
    D-66.12a), at the case's speed and altitude."""
    return cd * _disc_q_area(c)


def windmill_drag(c: CaseInputs) -> float:
    """The failed engine's full windmill drag, lb, at the case's speed -- the
    one owner of the drag the march is forced by (:func:`simulate`) and the
    balanced case applies at the hub (:func:`engine_forces_at`).

    The entered coefficient's :func:`windmill_drag_from_cd` when
    ``c.windmill_cd`` is set (note 66 D-66.12b, #334: 23.367(a) prescribes the
    drag of "a single malfunction of the propeller drag limiting system",
    substantiated under (a)(3)), else ONENGOUT's Glauert term, the bound.
    """
    if c.windmill_cd is not None:
        return windmill_drag_from_cd(c, c.windmill_cd)
    return engine_thrust_and_drag(c)[1]


def drag_power_ratio(c: CaseInputs) -> float:
    """The failed propeller's full windmill drag power over the engine's rated
    shaft power, ``D * V_TAS / (550 * HP)`` at the case's speed -- the
    plausibility statement the Glauert bound carries on a turboprop (design
    note 74 Q1 (a)): a windmilling propeller absorbing several times its
    engine's rating is a bound, not a propeller's drag."""
    _, _, vtfps = engine_thrust_and_drag(c)
    return windmill_drag(c) * vtfps / (c.maxhp * FT_LB_S_PER_HP)


def feathered_drag_cd(blades: int) -> float:
    """The feathered, stopped propeller's disc drag coefficient: Torenbeek
    App. G-8.2 Eq. G-83 p554, ``0.00125 * B_p * D_p^2`` of drag area over the
    disc area ``pi * D_p^2 / 4`` (design note 74 D-74.1), so it rides
    :func:`windmill_drag_from_cd` at the case's speed. ``blades`` is B_p, the
    number of blades per propeller (p555)."""
    return FEATHERED_PROP_DRAG_COEFF * blades * 4.0 / math.pi


def feather_start_s(c: CaseInputs) -> float:
    """When the pilot's feather begins, s after the failure: at the 23.367(b)
    2 s (design note 74 D-74.3), or once the thrust has decayed if that is
    later -- a propeller still giving thrust is not being feathered."""
    return max(CORRECTIVE_DELAY_S, c.time2decay)


def _feather_drag(time: float, c: CaseInputs, full: float, feathered: float) -> Optional[float]:
    """The failed propeller's drag at ``time`` while the pilot's feather acts,
    or ``None`` before it starts or with none entered -- the one owner of the
    feather ramp (design note 74 D-74.3, D-74.7), on whatever scale ``full``
    (the peak) and ``feathered`` (the G-83 end) are in, force or moment. From
    :func:`feather_start_s` it ramps linearly from its value there to the
    feathered drag over ``c.feather_travel_s``, then holds."""
    if c.feather_travel_s is None:
        return None
    start = feather_start_s(c)
    if time < start:
        return None
    if time >= start + c.feather_travel_s:
        return feathered
    at_start = _build_up(start, c, full)
    return at_start + (feathered - at_start) * (time - start) / c.feather_travel_s


def _build_up(time: float, c: CaseInputs, full: float) -> float:
    """ONENGOUT's windmill drag ramp at ``time``: zero to ``time2decay``,
    rising to ``full`` at ``time2drag``, then held."""
    if time <= c.time2decay:
        return 0.0
    if time < c.time2drag:
        return full * (time - c.time2decay) / (c.time2drag - c.time2decay)
    return full


def _disc_q_area(c: CaseInputs) -> float:
    """True dynamic pressure (psf) times the propeller disc area (ft^2)."""
    sigma = standard_atmosphere(c.alt_ft)[1]
    _, _, vtfps = engine_thrust_and_drag(c)
    return 0.5 * RHO_SL * sigma * vtfps ** 2 * math.pi * c.dia_ft ** 2 / 4.0


def engine_forces_at(time: float, c: CaseInputs) -> Tuple[float, float, float]:
    """``(live thrust, failed engine's remaining thrust, failed engine's windmill
    drag)`` in lb at ``time`` -- the one owner of the schedule :func:`_moment`
    turns into a yawing moment (ONENGOUT.BAS 282-286) and the balanced
    one-engine-out case applies at the hubs (design note 66, D-66.12).

    The failed engine's thrust falls from full to zero over ``time2decay``;
    its windmill drag then rises to full over ``[time2decay, time2drag]`` and
    holds. The live engine gives full thrust throughout. ``_moment`` is this
    times the engine arm: ``(live - remaining + drag) * bleng``.

    The full drag is :func:`windmill_drag`'s, the march's own forcing: the
    entered coefficient's when ``c.windmill_cd`` is set, else the Glauert bound
    (D-66.12b). A pilot feather (design note 74 D-74.3) takes it down to the
    feathered drag from :func:`feather_start_s`.
    """
    thrust = engine_thrust_and_drag(c)[0]
    drag = windmill_drag(c)
    if time <= 0.0:
        return thrust, thrust, 0.0
    remaining = thrust * (c.time2decay - time) / c.time2decay if time < c.time2decay else 0.0
    feathering = _feather_drag(time, c, drag, feathered_drag(c))
    windmill = feathering if feathering is not None else _build_up(time, c, drag)
    return thrust, remaining, windmill


def feathered_drag(c: CaseInputs) -> float:
    """The feathered propeller's drag, lb, at the case's speed (Torenbeek
    G-83, design note 74 D-74.1); zero for a case with no feather entered."""
    # default: no feather entered: no feathered drag (docstring)
    return windmill_drag_from_cd(c, c.feathered_cd) if c.feathered_cd is not None else 0.0


def _moment(time: float, c: CaseInputs, mom_eng: float, mom_windmill: float,
            lt25: float, lt50: float) -> float:
    """Net yaw moment about the CG at ``time`` (ONENGOUT.BAS 282-286, in-lb).

    Thrust ramps from its full value down to zero over ``time2decay``; windmill drag
    then ramps up over ``[time2decay, time2drag]`` and holds, until a pilot feather
    takes it to the feathered drag (:func:`_feather_drag`, design note 74). The
    vertical-tail loads (resolved at their fuselage stations) oppose the moment
    throughout."""
    tail = lt25 * (c.xt25 - c.xcg) + lt50 * (c.xt50 - c.xcg)
    if time <= 0.0:
        return 0.0
    feathering = _feather_drag(time, c, mom_windmill, feathered_drag(c) * c.bleng)
    if feathering is not None:
        return mom_eng + feathering - tail
    if time < c.time2decay:
        return mom_eng - mom_eng * (c.time2decay - time) / c.time2decay - tail
    if time == c.time2decay:
        return mom_eng - tail
    if time < c.time2drag:
        return (mom_eng + mom_windmill * (time - c.time2decay) / (c.time2drag - c.time2decay)
                - tail)
    return mom_eng + mom_windmill - tail


# --------------------------------------------------------------------------- #
# Project plumbing
# --------------------------------------------------------------------------- #
def _engine_power(eng: EngineInput, use_takeoff: bool) -> float:
    """Max horsepower of one engine (MAXHP). Prefers take-off or max-continuous per
    ``use_takeoff``, falling back to the other when one is unset."""
    primary = eng.takeoff_hp if use_takeoff else eng.max_cont_hp
    other = eng.max_cont_hp if use_takeoff else eng.takeoff_hp
    hp = primary if primary else other
    if not hp:
        raise MissingInputError(
            "one_engine_out needs the failed engine's horsepower "
            "(EngineInput.max_cont_hp or takeoff_hp)")
    return float(hp)


class _LoadCase(NamedTuple):
    """One 23.367 engine-failure design case.

    A load case is defined by its **failure condition**, and that definition -- not
    the speed -- owns two things:

    - ``safety_factor``: set by how the governing regulation *classifies* the load
      (``load_class`` LIMIT vs ULTIMATE), per 14 CFR 23.303. A LIMIT case renders at
      1.5; a case the rule defines as ULTIMATE (or an inherently-ultimate value) is
      SF 1.0 -- a "limit treated as ultimate". Being a *failure* case does **not**
      by itself reduce the factor (the fuel-flow failure below is a failure and is
      still LIMIT / 1.5); only the regulation's classification does.
    - the **speed range** ``[v_lo_kt, v_hi_kt]`` over which the case is considered.
      The case is marched at :data:`~sloads.constants.OEI_SWEEP_POINTS` speeds over
      it and delivered at the one with the largest peak fin load (design note 74
      D-74.6): the load grows with dynamic pressure, but the windmill drag and the
      live engine's thrust do not grow alike, so the top end is checked, not assumed.

    ``safety_factor`` and ``basis`` live here rather than defaulting at the
    ``ConditionResult`` level so each case's limit/ultimate status is explicit and
    traceable to its definition."""
    label: str
    far_reference: str
    load_class: str          # "LIMIT" | "ULTIMATE" -- set by the case definition, not the speed
    safety_factor: float     # follows from load_class / the regulation, independent of speed
    v_lo_kt: float           # speed range the case is considered over: low end (~VMC) ...
    v_hi_kt: float           # ... to high end = the critical, evaluated speed
    basis: str
    #: The case's row in ``sloads.load_types`` (design note 90 D-90.3).
    load_type: str
    #: The shared low end of both failure cases (VMC, or VS standing in for
    #: it). Flown at the take-off altitude rather than the shoulder (#333
    #: ruling 1): VMC is a take-off condition, and the live engine's thrust at
    #: one power is higher at the lower true airspeed of sea level.
    low_end: bool = False
    #: 23.367(a)(2), the mechanical failure: its own thrust decay, marched at a
    #: step that resolves it, and never a pilot feather (design note 74 D-74.5).
    mech_failure: bool = False


# 23.367(a) (TURBOPROPELLER airplanes -- gating on is_turboprop is backlog M4-3;
# Ref 1 Ch 11 p87) defines two failure-condition cases. Each case's DEFINITION fixes
# its safety factor (via how the rule classifies the load) AND the speed range it is
# considered over; the speed does not determine the factor. VMC is the minimum
# control speed, and the Method allows Vs or VSF to be substituted for it:
#   (a)(1) power failure from FUEL-FLOW INTERRUPTION -- LIMIT (SF 1.5), VMC->VD
#   (a)(2) COMPRESSOR-FROM-TURBINE DISCONNECTION / TURBINE-BLADE LOSS
#                                                   -- ULTIMATE (SF 1.0), VMC->VC
# The VMC-floor point is reported as a LIMIT design point (SF 1.5, decided
# 2026-07-20) -- the shared low end of both ranges. It is the entered VMC when
# the project cites one, else VS as the Method's substitute (#333 ruling 1),
# and it is flown at the take-off altitude.
_BASIS_VC = ("Case: disconnection of the engine compressor from the turbine or loss of "
             "the turbine blades (23.367(a)(2)). The case definition classifies these "
             "loads as ULTIMATE: limit treated as ultimate, with no further factor "
             "prescribed (the class is set by the case, not the speed). "
             "The thrust is lost abruptly, over the mechanical failure's own decay time "
             "(Lomax p151: 0.02-0.10 s), and the propeller drag holds at the windmill "
             "peak with no feather. Considered from VMC (minimum control speed) up to VC.")
_BASIS_VD = ("Case: power failure from fuel-flow interruption (23.367(a)(1)). The case "
             "definition classifies these loads as LIMIT -- a failure case that keeps "
             "the full safety factor. Considered from VMC up to VD.")
_BASIS_VS = ("VMC floor of the engine-failure cases: VS (clean 1-g stall, from CLmax per "
             "M1-1b) substituted for VMC (minimum control speed) per Ref 1 Ch 11 Method, "
             "because no minimum control speed is entered for this airplane. The "
             "substitution holds only where VS is at or above VMC. Flown at the "
             "take-off altitude, since VMC is a take-off condition; reported as a "
             "LIMIT design point.")
_BASIS_VMC = ("VMC floor of the engine-failure cases: the entered minimum control speed "
              "(cited to the flight manual or type certificate), the low end of both "
              "23.367(a) speed ranges. Flown at the take-off altitude, since VMC is a "
              "take-off condition; reported as a LIMIT design point.")
_BASIS_OVERRIDE = ("Explicit user-supplied speed; the case is taken as LIMIT "
                   "absent a failure-condition classification.")


def _load_cases(project: Project, oeo: OneEngineOutInput) -> List[_LoadCase]:
    """:func:`_defined_cases`, each stating the factor of its load type's row in
    the governing table (#528).

    The definitions below write the regulation's factor; an edited load type
    must reach every reader of ``VtailCase.load_case`` -- the report's two
    engine-out tables read it directly -- so the factor is taken from the one
    owner here, where the cases are minted, and the definition's is replaced.
    """
    from ..safety_factors import table_for

    table = table_for(project)
    return [case._replace(safety_factor=table.row(case.load_type).factor)
            for case in _defined_cases(project, oeo)]


def _defined_cases(project: Project, oeo: OneEngineOutInput) -> List[_LoadCase]:
    """The 23.367 engine-failure design cases, as a case-definition table.

    Each :class:`_LoadCase` declares its own ``load_class``/``safety_factor`` (from the
    case's regulatory classification -- see that class) and the speed range it is
    considered over; it is evaluated at the range's critical (high) end. The
    factor is stated with each case and applied nowhere (SL-1). Future
    23.367-adjacent cases (flight-test factors, a 14 CFR
    23.302/25.302 probability-interpolated factor of 1.0-1.5) slot in as new rows with
    their own classification and factor. ``oeo.speeds_kt`` overrides with an explicit
    speed list, each a LIMIT case at that single speed."""
    sp = project.speeds
    if oeo.speeds_kt:
        return [_LoadCase(f"V={v:g} kt", "23.367", "LIMIT", ULTIMATE_FACTOR,
                          float(v), float(v), _BASIS_OVERRIDE,
                          load_types.ENGINE_FAILURE["entered"])  # note 65 exempt: an identifier (the case label)
                for v in oeo.speeds_kt]
    if sp is None:
        raise MissingInputError("one_engine_out needs Project.speeds (or OneEngineOutInput.speeds_kt)")
    # The shared low end of both cases' speed ranges: the entered VMC, else VS
    # as the Method's substitute (Ref 1 Ch 11 p87; #333 ruling 1). VS is
    # derived from CLmax (M1-1b), available only when Project.aero_coeffs is.
    if oeo.vmc_kt is not None:
        if not oeo.vmc_kt > 0.0:
            raise ValueError(
                f"one_engine_out: the minimum control speed must be positive, "
                f"got {oeo.vmc_kt!r} kt; leave it blank to substitute VS")
        floor, floor_label, floor_basis = float(oeo.vmc_kt), "VMC", _BASIS_VMC
    # VC and VD are the design speeds (#522; 14 CFR 25.367(a)(1), "between VMC
    # and VD"): a blank chosen VD is the computed one, never a dropped case. No
    # aero coefficients means no STRSPEED and no VS -- the documented low-end
    # gap; a present-but-invalid STRSPEED input refuses there, by name (#344).
    from .structural_speeds import cruise_dive_stall
    vc, vd, vs = cruise_dive_stall(project, sp)
    if oeo.vmc_kt is None:
        # default: no aero coefficients, no VS: the documented low-end gap (comment above)
        floor, floor_label, floor_basis = float(vs or 0.0), "VS", _BASIS_VS
    cases: List[_LoadCase] = []
    if vc:
        v_hi = float(vc)
        cases.append(_LoadCase("VC (ultimate)", "23.367(a)(2)", "ULTIMATE", 1.0,
                               floor or v_hi, v_hi, _BASIS_VC,
                               load_types.ENGINE_FAILURE["mechanical"], mech_failure=True))
    if vd:
        v_hi = float(vd)
        cases.append(_LoadCase("VD (limit)", "23.367(a)(1)", "LIMIT", ULTIMATE_FACTOR,
                               floor or v_hi, v_hi, _BASIS_VD,
                               load_types.ENGINE_FAILURE["fuel"]))
    if floor:
        cases.append(_LoadCase(floor_label, "23.367", "LIMIT", ULTIMATE_FACTOR,
                               floor, floor, floor_basis,
                               load_types.ENGINE_FAILURE["low"], low_end=True))
    if not cases:
        raise MissingInputError("one_engine_out found no speeds; set chosen_vc/chosen_vd on Project.speeds")
    return cases


def case_altitude_ft(project: Project) -> float:
    """The altitude the VC and VD cases (and an entered speed list) are marched
    at: the entered one, else the shoulder altitude (Ref 1 Ch 11 p87, "VC and
    VD at shoulder point"), else sea level. The low end has its own altitude --
    :func:`load_case_altitude_ft` is the one owner of which a case flies at."""
    oeo = project.one_engine_out
    if oeo is not None and oeo.altitude_ft is not None:
        return float(oeo.altitude_ft)
    # default: no structural speeds: sea level, the model's own default altitude
    return float(project.speeds.shoulder_altitude_ft) if project.speeds else 0.0


def load_case_altitude_ft(project: Project, lc: _LoadCase) -> float:
    """The altitude one 23.367 case is marched at (#333 ruling 1): the low end
    (VMC, or VS standing in for it) at the take-off altitude, every other case
    at :func:`case_altitude_ft`. The march stamps it on each condition's
    ``CaseRef.altitude_ft``, which is what the balanced deck's parent search
    and the T-tail induced moment's Mach (design note 51 D-51.3b) read, so no
    consumer re-derives it."""
    oeo = project.one_engine_out
    if lc.low_end and oeo is not None:
        return float(oeo.takeoff_altitude_ft)
    return case_altitude_ft(project)


def condition_altitude_ft(cond: CriticalCondition) -> float:
    """The altitude a 23.367 fin condition was marched at, as its march stamped
    it on ``CaseRef.altitude_ft`` -- what a consumer reads instead of asking
    which case flies where a second time."""
    ref = cond.case_ref
    if ref is None or ref.altitude_ft is None:
        raise ValueError(f"{cond.label}: a one-engine-out condition with no march altitude")
    return float(ref.altitude_ft)


class MarchState(NamedTuple):
    """The airplane one march is flown with: a FLIGHT loading's CG (in) and yaw
    inertia (slug-ft^2), and where that inertia came from. ``loading`` is ``""`` when
    both are entered."""

    loading: str
    xcg: float
    izz: float
    inertia: str
    #: Whether the weight items can produce the loading, so a balanced case can.
    derivable: bool = True


def march_states(project: Project) -> List[MarchState]:
    """The loadings the transient is marched at, the mass basis first.

    On the distributed basis every FLIGHT case, each with its own CG and the yaw
    inertia of its placed masses (design note 86, owner's ruling 2026-12-27): a heavier
    loading resists the yaw more but recovers later, and which one governs is not
    predicted, so all are marched. A case whose loading cannot be derived takes the rod
    estimate at its entered CG (Q4). On the rod basis the one loading, or the entered
    values, the original program used (:func:`_mass_state`).

    The mass basis leads so that a tie, and a case that recovers at no loading, is
    delivered at the loading it always was. An entered ``xcg_in`` is the CG of all.

    Source: on the rod basis, ONENGOUT.BAS's one entered ``XCG`` and ``IZZ``,
    lines 54 and 70 (Appendix C p. 492). Marching every FLIGHT loading on the
    distributed basis is derived by hand (design note 86).
    """
    from .select import default_side_gust_izz

    oeo = project.one_engine_out
    assert oeo is not None                                  # caller-checked
    inertias = flight_inertias(project)
    if inertias is None:
        if oeo.izz_slugft2 and oeo.xcg_in:
            return [MarchState("", oeo.xcg_in, oeo.izz_slugft2, "the entered value")]
        case = _mass_state(project)
        return [MarchState(
            case.name, oeo.xcg_in or case.cg_x,
            oeo.izz_slugft2 or case.izz / LBIN2_PER_SLUGFT2,
            "the entered value" if oeo.izz_slugft2 else
            f"the weight data base's items at loading '{case.name}'")]
    loadings = {ld.name: ld for ld in derive_case_loadings(project, flight_cases(project))}
    basis = mass_basis(project, loadings)
    if basis is None:
        raise MissingInputError(_NO_BASIS)
    first = basis[0].name
    out: List[MarchState] = []
    for name, own in sorted(inertias.items(), key=lambda kv: kv[0] != first):
        izz = own.izz if own.izz is not None else default_side_gust_izz(project)
        if izz is None:
            raise MissingInputError(
                f"one_engine_out: loading '{name}' cannot be derived ({own.why_none}), and "
                "the rod estimate that stands in needs the wing span and the airplane "
                "length -- enter its loading, or the geometry")
        # An underivable loading carries the case's own entered CG.
        out.append(MarchState(name, oeo.xcg_in or loadings[name].cg_x, izz, own.statement,
                              derivable=own.izz is not None))
    return out


_NO_BASIS = (
    "one_engine_out: no FLIGHT weight/CG case has a loading the weight "
    "database can produce, so the airplane state the engine-failure "
    "cases are sized at is not defined -- add a FLIGHT case at the "
    "design weight, or enter its loading; or set weight.inertia_basis to "
    "rod_estimate and enter both izz_slugft2 and xcg_in")


def _mass_state(project: Project) -> MassCase:
    """The rod basis' airplane: the mass-basis loading's weight, CG and inertia, the row
    WTONECG's one owner, :func:`~sloads.modules.weight_onecg.case_mass_properties`,
    computes for that case (design note 70 D-70.2; G-70.3 holds the identity).
    Refused by name when no FLIGHT loading is derivable: the state the failure
    cases are sized at is then undefined, and falling back to the all-items
    loading would size them above MTOW without saying so (#333 ruling 4)."""
    from .weight_onecg import case_mass_properties

    basis = mass_basis(project)
    if basis is None:
        raise MissingInputError(_NO_BASIS)
    cg, _loading = basis
    for row in case_mass_properties(project).rows:
        if row.name == cg.name and not row.ceiling:
            return row
    raise MissingInputError(  # pragma: no cover -- the basis derives, so its row exists
        f"one_engine_out: WTONECG produced no row for the mass-basis case '{cg.name}'")


def _case_inputs(project: Project, v_kt: float,
                 engine_index: Optional[int] = None, *,
                 alt_ft: Optional[float] = None,
                 mass: Optional[MarchState] = None,
                 mech_failure: bool = False) -> CaseInputs:
    """Assemble the scalar simulation inputs for one speed from the project slices.

    ``engine_index`` selects which engine fails; ``None`` takes the input slice's
    ``failed_engine_index``, which is what every single-case caller wants. It is
    passed explicitly by :func:`run`, which fails **each** entered engine in turn
    (note 44 OR-173): one engine gives the fin one sense of load, and a fin is
    sized for both. ``alt_ft`` is the case's :func:`load_case_altitude_ft`
    (``None``: :func:`case_altitude_ft`); ``mass`` is the loading marched
    (``None``: the first of :func:`march_states`).
    ``mech_failure`` marks the 23.367(a)(2) case: the thrust decays over
    ``mech_failure_decay_time_s`` at a step of at most half of it, and no
    feather is credited (design note 74 D-74.5).
    """
    oeo = project.one_engine_out
    # Through SELECT's effective v-tail inputs (#95, C210-5): a blank rudder
    # area SR derives from its hinge halves there, and the 23.367 simulation
    # must size the same rudder SELECT does.
    from .select import effective_vtail_inputs

    vt: Optional[VTailLoadsInput] = effective_vtail_inputs(project)
    if oeo is None:
        raise MissingInputError("one_engine_out needs the 'one_engine_out' input slice")
    if vt is None:
        raise MissingInputError("one_engine_out needs Project.vtail_loads (vertical-tail geometry)")
    if not project.engines:
        raise MissingInputError("one_engine_out needs Project.engines (the failed engine)")
    # The condition has to exist before it can be simulated. Without this the
    # march ran with ``thrust * bleng == 0`` -- no forcing at all -- and reported
    # zero tail load, zero yaw rate and "NOT recovered ... uncontrollable" for an
    # airplane that cannot have an engine-out case (#84, C210-43). The predicate
    # is ``applicability``'s, shared with the coverage table and the GUI, so the
    # three cannot answer differently.
    na = engine_failure_not_applicable(project)
    if na:
        raise MissingInputError(f"one_engine_out: {na}")
    index = oeo.failed_engine_index if engine_index is None else int(engine_index)
    if not (0 <= index < len(project.engines)):
        raise ValueError(f"failed_engine_index {index} out of range")
    from .engine import effective_engine
    eng = effective_engine(project, project.engines[index])
    if not eng.prop_diameter_in or eng.prop_diameter_in <= 0:
        raise MissingInputError(
            f"one_engine_out: engine {index} "
            f"({eng.engine_designation or 'unnamed'}) has no propeller diameter -- "
            + PROPELLER_ONLY_NOTE)

    state = mass if mass is not None else march_states(project)[0]
    izz, xcg = state.izz, state.xcg
    alt = case_altitude_ft(project) if alt_ft is None else float(alt_ft)
    if izz <= 0:
        raise MissingInputError(
            "one_engine_out needs a non-zero IZZ (a FLIGHT loading's, or izz_slugft2 on the rod basis)")

    decay, dt = oeo.thrust_decay_time_s, oeo.time_step_s
    if not dt > 0.0:
        # Rule 9 (#477): a zero step was a bare ZeroDivisionError from the march.
        raise ValueError(
            f"one_engine_out.time_step_s: the march needs a positive time step, got "
            f"{format_value(dt)} s")
    if mech_failure:
        decay = oeo.mech_failure_decay_time_s
        if not decay > 0.0:
            raise ValueError(
                f"one_engine_out: mech_failure_decay_time_s must be positive, got "
                f"{format_value(decay)} s (Lomax p151: 0.02-0.10 s)")
        dt = min(dt, decay / 2.0)
    travel = None if mech_failure else eng.feather_travel_time_s
    feathered_cd = None
    if travel is not None:
        from .engine import engine_name
        if not travel > 0.0:
            raise ValueError(
                f"{engine_name(index, eng)}: feather_travel_time_s must be positive, got "
                f"{format_value(travel)} s; blank it for no feather (design note 74)")
        if eng.prop_blades <= 0:
            raise MissingInputError(
                f"{engine_name(index, eng)}: the feathered propeller's drag (Torenbeek "
                "G-83) needs the blade count, prop_blades")
        feathered_cd = feathered_drag_cd(eng.prop_blades)

    return CaseInputs(
        arvt=vt.aspect_ratio_vtail,
        svt_in2=vt.vtail_area_sqft * IN2_PER_FT2,
        sr_in2=vt.rudder_area_sqft * IN2_PER_FT2,
        defl_rud_max=vt.rudder_deflection_deg,
        xcg=xcg,
        xt25=vt.xv25,
        xt50=vt.xv50,
        v_kt=v_kt,
        alt_ft=alt,
        izz=izz,
        bleng=abs(eng.engine_cg[1]),
        maxhp=_engine_power(eng, oeo.use_takeoff_power),
        dia_ft=eng.prop_diameter_in / IN_PER_FT,
        time2decay=decay,
        time2drag=oeo.windmill_drag_time_s,
        inctimerud=oeo.rudder_travel_time_s,
        dt=dt,
        windmill_cd=entered_windmill_cd(eng, index),
        feather_travel_s=travel,
        feathered_cd=feathered_cd,
    )


#: The sense a fin load is published in, and the reason it is not the march's.
#: ``simulate`` reports ``LT`` as a magnitude about the failed engine's own side,
#: because the BASIC integrated one engine's failure and never had a second to
#: compare it with. A fin is one surface: failing the port engine and failing the
#: starboard engine load it in *opposite* senses, and an envelope that saw only
#: one of them would size a fin for half the cases it must carry. So the sign is
#: taken from the engine's butt line, which is what makes note 44 OR-173 a
#: physical statement rather than a doubling of rows.
#:
#: **``+y`` engine, ``+y`` fin load** (corrected at design note 66, #285). The
#: starboard engine's failure yaws the nose to starboard, and the fin load that
#: resists it pushes the tail to starboard -- ``+y`` in airplane axes, the sense
#: SELECT's own static fin conditions use (YAW 15 NEUTRAL: nose-left sideslip,
#: ``beta = +15``, restoring ``LT25 = -4461``). OR-173 stated the reverse, and
#: every one-engine-out condition published a fin load that *added* to its own
#: engine's yaw -- invisible while each engine's case was delivered alone (the
#: fin envelope saw both signs either way), and found when the balanced case
#: put the fin beside the engine pair and its yaw came out 0.3 deg/s^2 against
#: ONENGOUT's 52.6. The yaw angle keeps its own sense: ``beta_deg`` is
#: ``-sense * theta`` (nose toward the failed engine).
def _vtail_sense(engine_cg_y: float) -> float:
    return 1.0 if engine_cg_y > 0.0 else -1.0


class VtailCase(NamedTuple):
    """One engine's failure at one speed: the march, its peak and its identity.

    The single enumeration :func:`run` and :func:`vtail_conditions` both walk, so
    the section's printed cases and the envelope's admitted ones cannot come from
    two different sets (note 44 OR-172/OR-174).
    """
    engine_index: int
    engine_label: str
    load_case: _LoadCase
    inputs: CaseInputs
    summary: CaseSummary
    peak: HistoryRow
    sense: float
    case_id: str
    #: The FLIGHT case the march's IZZ and CG come from (:func:`march_states`, the
    #: governing one); ``""`` when both are entered on the rod basis.
    mass_case: str = ""
    #: Where the yaw inertia came from (``MarchState.inertia``).
    inertia: str = ""
    #: How many loadings were marched, and which of them did not recover.
    loadings_marched: int = 1
    not_recovered_at: Tuple[str, ...] = ()
    #: The speed sweep's statement (design note 74 D-74.6), ``""`` unswept.
    sweep_note: str = ""
    #: On a **substitute** (design note 88 D-88.5): the governing case it stands in for,
    #: whose loading the weight items cannot produce. ``engine_label`` then ends in
    #: ``SUBSTITUTE_SUFFIX``, so every label made from it says so.
    stands_in_for: Optional["VtailCase"] = None
    #: Whether the weight items can produce ``mass_case``, and whether a substitute was
    #: found for one they cannot but the id band had no room for it.
    derivable: bool = True
    substitute_cut: bool = False

    @property
    def case_label(self) -> str:
        """The speed case, marked when this is a substitute: the report's table cell."""
        return self.load_case.label + (SUBSTITUTE_SUFFIX if self.stands_in_for else "")

    @property
    def statements(self) -> str:
        """What the case says beyond its basis: the loadings, the sweep, then the
        feather assumption when one acts (``FEATHER_ASSUMPTION``)."""
        parts = [t for t in (self.loading_note, self.sweep_note) if t]
        if self.inputs.feather_travel_s is not None:
            parts.append(FEATHER_ASSUMPTION)
        return " ".join(parts)

    @property
    def loading_note(self) -> str:
        """Which loading governs, and any that did not recover (design note 86)."""
        if self.loadings_marched < 2:
            return ""
        lost = ", ".join(f"'{n}'" for n in self.not_recovered_at)
        if self.stands_in_for is not None:
            # No case id: the reflected twin carries this text for the other engine.
            return (f"SUBSTITUTE: the weight items cannot produce the governing loading "
                    f"'{self.stands_in_for.mass_case}', and this is the largest fin load over "
                    f"the FLIGHT loadings they can, at '{self.mass_case}'." + self._lost(lost))
        if not self.recovered:
            return (f"Marched at each of the {self.loadings_marched} FLIGHT loadings and "
                    f"recovered at none; stated at '{self.mass_case}'.")
        return (f"Marched at each of the {self.loadings_marched} FLIGHT loadings; "
                f"'{self.mass_case}' governs."
                + self._lost(lost))

    @staticmethod
    def _lost(names: str) -> str:
        return (f" The yaw did NOT recover at loading {names}, which is referred to "
                "stability and control and sets no load here." if names else "")

    @property
    def recovered(self) -> bool:
        return self.summary.recovered

    @property
    def vtail_alpha_deg(self) -> float:
        """The effective fin angle of attack at the peak load, a magnitude: the
        yaw angle plus the damping angle the yaw rate makes at the 25 % station.
        Taken back out of ``LT25`` rather than recomputed from the history row,
        and exactly: the march stores each row *after* its rate-and-angle update, so the
        stored theta and theta-dot are not the pair the load was formed from.
        Dividing the load by its own coefficient cannot disagree with it."""
        c = self.inputs
        denom = (lift_curve_slope(c.arvt) / DEG_PER_RAD * dynamic_pressure_psf(c.v_kt)
                 * c.svt_in2 / IN2_PER_FT2)
        # default: no denominator: no ratio to show
        return self.summary.lt25_at_peak_lb / denom if denom else 0.0

    @property
    def title(self) -> str:
        return f"One engine out — {self.load_case.label}{self.engine_label}"


def _failed_engine_indices(project: Project) -> List[int]:
    """Every entered engine whose failure produces a yawing moment, in order.

    An engine on the centreline has ``bleng == 0`` and its failure forces nothing
    -- the defect ``applicability`` was written for (#84, C210-43) -- so it is
    skipped rather than marched to a false uncontrollability verdict. With no
    such engine at all the applicability predicate refuses the whole module,
    which is the statement a reader needs; this function only picks among engines
    on an airplane that *has* the condition.
    """
    from .engine import effective_engine

    out: List[int] = []
    for index, entered in enumerate(project.engines or []):
        try:
            eng = effective_engine(project, entered)
        except ValueError:
            eng = entered
        if eng.engine_cg[1] != 0.0:
            out.append(index)
    return out


def _engine_label(project: Project, index: int, count: int) -> str:
    """The suffix that distinguishes one engine's cases from another's.

    Empty when only one engine is failed, so a twin's titles do not acquire a
    tag a single-case airplane would not have and every existing caller matching
    on the speed label alone keeps working.

    **The index and nothing else.** The first build put the engine *designation*
    in here too, which read well in a table and broke the decks: a case label is
    carried into the free-field card comments, and ``ONE ENGINE OUT — VC
    (ultimate) (engine 0, PRATT & WHITNEY CANADA PW120 (LH))`` does not fit the
    card width -- ``test_export_equilibrium`` caught it on all four turboprop
    decks. The designation is a property of the engine, not of the case, and it
    is printed once against the index in Section 11.1's input table, which is
    where a reader looks it up.

    **1-based**, because the engine-loads section numbers the same engines
    "Engine 1 / Engine 2" and one physical engine must not answer to two
    numbers in one document (#231; OR-15 admission 2026-09-08). ``index`` is
    still the 0-based position in ``project.engines``; only the printed name
    shifts.
    """
    del project
    return f" (engine {index + 1})" if count >= 2 else ""


def vtail_cases(project: Project) -> List[VtailCase]:
    """Every engine's failure at every speed, recovered or not -- the public
    face of :func:`_vtail_cases` the balanced one-engine-out family reads
    (design note 66): the same enumeration :func:`run` and
    :func:`vtail_conditions` walk, so the deck cannot see a different set.

    Source: the transient per speed is ONENGOUT.BAS (Appendix C pp. 492-494;
    Reference 1 Ch 11 pp. 87-88) for 14 CFR 23.367(a). Enumerating every
    engine's failure is derived by hand (design note 66).
    """
    return _vtail_cases(project)


def _vtail_cases(project: Project) -> List[VtailCase]:
    """:func:`_march_all`, once per resolution scope: every loading is marched, and
    validation, the report and the deck each ask."""
    return list(resolved(project, "vtail_cases", lambda: _march_all(project)))


def _march_all(project: Project) -> List[VtailCase]:
    """Every engine's failure at every speed, marched, with its case ID minted.

    The order is engine-major so that one engine's speed sweep reads as a block
    in the case index, and the IDs come from ONENGOUT's own disjoint band.
    """
    oeo = project.one_engine_out
    if oeo is None:
        raise MissingInputError("one_engine_out needs the 'one_engine_out' input slice")
    if oeo.thrust_decay_time_s <= 0 or oeo.windmill_drag_time_s <= 0 or oeo.rudder_travel_time_s <= 0:
        raise ValueError(
            "one_engine_out needs positive thrust_decay_time_s, windmill_drag_time_s "
            "and rudder_travel_time_s")
    indices = _failed_engine_indices(project) or [oeo.failed_engine_index]
    # Own allocator, scoped to this run: ONENGOUT's dynamic 23.367 case is not one
    # of SELECT's vtail-critical conditions, so it is a different case object with
    # its own ID -- seeded into its own disjoint band (VTAIL_BAND_ONENGOUT) rather
    # than sharing SELECT's counter. Before M4-2 it started at VT-01 like SELECT's
    # own sequence, so the two minted the *same* id for different physical cases
    # (M4-2 decision 5); tests/test_case_ids.py is the guard.
    allocator = CaseIdAllocator()
    allocator.seed("vtail", VTAIL_BAND_ONENGOUT)
    from .engine import effective_engine

    # The loadings are derived once for every case; an airplane with no
    # engine-failure case is left to :func:`_case_inputs` to refuse.
    states: Sequence[Optional[MarchState]] = (
        march_states(project) if not engine_failure_not_applicable(project) else [None])

    cases: List[VtailCase] = []
    stand_ins: List[VtailCase] = []
    for index in indices:
        label = _engine_label(project, index, len(indices))
        entered = project.engines[index] if 0 <= index < len(project.engines or []) else None
        # A refused engine refuses the march by name (#344): it flew with the
        # right-hand fin sense before, masked only by ``_case_inputs`` refusing next.
        # default: an index with no engine row is refused by _case_inputs on the next lines
        sense = _vtail_sense(effective_engine(project, entered).engine_cg[1]) if entered else 1.0
        for lc in _load_cases(project, oeo):
            top = _case_inputs(project, lc.v_hi_kt, index,
                               alt_ft=load_case_altitude_ft(project, lc), mass=states[0],
                               mech_failure=lc.mech_failure)
            marches = [(s, _swept(replace(top, izz=s.izz, xcg=s.xcg), lc, oeo))
                       for s in states if s is not None]
            # The largest recovered peak governs. A loading that does not recover
            # sets no load (OR-174) and is named on the case (``not_recovered_at``).
            back = [m for m in marches if m[1][2].recovered]
            governs = extreme(back, lambda m: m[1][2].max_tail_load_lb) if back else marches[0]

            def delivered(march, engine_label: str = label, lc: _LoadCase = lc,
                          index: int = index, sense: float = sense,
                          marches=marches) -> VtailCase:
                state, (c, rows, summary, sweep_note) = march
                # OR-175: the chordwise split is the pair standing together at the
                # instant of greatest *total* load, not each quantity's own maximum
                # -- which would combine two instants the airplane never occupies.
                # ``picks.extreme`` for the tie rule, as every published pick uses.
                peak = extreme(rows, lambda r: r.lt) if rows else HistoryRow(
                    0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
                return VtailCase(
                    engine_index=index, engine_label=engine_label, load_case=lc, inputs=c,
                    summary=summary, peak=peak, sense=sense, case_id="",
                    mass_case=state.loading, inertia=state.inertia, derivable=state.derivable,
                    loadings_marched=len(marches),
                    not_recovered_at=tuple(s.loading for s, m in marches if not m[2].recovered),
                    sweep_note=sweep_note)

            case = delivered(governs)._replace(case_id=allocator.next_id("vtail"))
            cases.append(case)
            # No balanced case can carry a loading the weight items cannot produce, so
            # the largest load over those they can stands in for it, stated (design note
            # 88 D-88.5: one rule for one cause).
            real = [m for m in back if m[0].derivable]
            if back and not governs[0].derivable and real:
                stand_ins.append(delivered(
                    extreme(real, lambda m: m[1][2].max_tail_load_lb),
                    label + SUBSTITUTE_SUFFIX)._replace(stands_in_for=case))
    # After every governing case, so no governing case's id depends on them, and only
    # as far as the band goes: the smallest loads are cut, and their cases say so.
    room = max(band_last("vtail", VTAIL_BAND_ONENGOUT) - VTAIL_BAND_ONENGOUT + 1 - len(cases), 0)
    left = list(stand_ins)
    for _ in range(min(room, len(left))):
        left.remove(extreme(left, lambda s: s.summary.max_tail_load_lb))
    cut = {s.stands_in_for.case_id for s in left if s.stands_in_for}
    return [c._replace(substitute_cut=c.case_id in cut) for c in cases] + [
        s._replace(case_id=allocator.next_id("vtail")) for s in stand_ins
        if s.stands_in_for and s.stands_in_for.case_id not in cut]


def substitutes(cases: Sequence[VtailCase]) -> List[Tuple[VtailCase, VtailCase]]:
    """``(governing case, its substitute)`` for each case that has one."""
    return [(c.stands_in_for, c) for c in cases if c.stands_in_for is not None]


def substitute_statement(critical: VtailCase, stand_in: VtailCase) -> UnitText:
    """Both fin loads, both loadings and the difference (design note 88 D-88.5): the one
    wording the deck and the case index use."""
    was = critical.sense * critical.summary.max_tail_load_lb
    now = stand_in.sense * stand_in.summary.max_tail_load_lb
    return unit_text(f"{stand_in.case_id} on '{stand_in.mass_case}' in place of "
                     f"'{critical.mass_case}', fin load ", Quantity(now, "lb"), " against ",
                     Quantity(was, "lb"), ", difference ", Quantity(now - was, "lb"))


def sweep_speeds_kt(lc: _LoadCase, oeo: OneEngineOutInput) -> List[float]:
    """The speeds one case is marched at (design note 74 D-74.6): the range
    ``[v_lo, v_hi]`` at :data:`OEI_SWEEP_POINTS` equal steps, ends exact; the
    top end alone for the low-end point, an entered speed list, or a range
    with no width."""
    if oeo.speeds_kt or lc.low_end or not lc.v_lo_kt < lc.v_hi_kt:
        return [lc.v_hi_kt]
    step = (lc.v_hi_kt - lc.v_lo_kt) / (OEI_SWEEP_POINTS - 1)
    return [lc.v_lo_kt + i * step for i in range(OEI_SWEEP_POINTS - 1)] + [lc.v_hi_kt]


def _swept(top: CaseInputs, lc: _LoadCase, oeo: OneEngineOutInput
           ) -> Tuple[CaseInputs, List[HistoryRow], CaseSummary, str]:
    """March ``top`` (the case's inputs at ``v_hi``) over the sweep and
    return the governing speed's inputs, history, summary and statement.

    The governing speed is the recovered one with the largest peak fin load,
    the top end winning a tie. A top end that did not recover is delivered as
    it is, with its uncontrollability statement (OR-174), and the sweep is not
    consulted: a recovered speed below it is no substitute for saying so."""
    rows, summary = simulate(top)
    speeds = sweep_speeds_kt(lc, oeo)
    if len(speeds) == 1 or not summary.recovered:
        return top, rows, summary, ""
    best = (top, rows, summary)
    for v in reversed(speeds[:-1]):
        c = replace(top, v_kt=v)
        r, s = simulate(c)
        if s.recovered and s.max_tail_load_lb > best[2].max_tail_load_lb:
            best = (c, r, s)
    c, rows_best, s_best = best
    span = (f"Swept over {len(speeds)} speeds from {format_value(speeds[0], 'kt')} to "
            f"{format_value(speeds[-1], 'kt')} kt EAS")
    if c is top:
        note = f"{span}; the top end governs."
    else:
        note = (f"{span}; governs at {format_value(c.v_kt, 'kt')} kt, where the peak "
                f"fin load exceeds the top end's {format_value(summary.max_tail_load_lb, 'lb')} lb.")
    return c, rows_best, s_best, note


def vtail_conditions(project: Project) -> List[CriticalCondition]:
    """The 23.367 cases as fin design conditions, for the v-tail critical set.

    **Why this exists** (note 44 OR-172). Measured 2026-09-07, LIMIT against
    LIMIT: the one-engine-out case is the *governing* fin load on every twin in
    the fixture set -- 1.6x ``baron_58``'s largest SELECT case, 2.6x
    the ATR's, 3.3x ``dhc8_dash8``'s -- and until this function existed the
    fin was sized without it in Section 6, the chordwise and spanwise
    distributions, Appendix E and the exported deck. The march already publishes
    the ``LT25``/``LT50`` split at the same ``xv25``/``xv50`` stations SELECT
    uses, which is what ``taildist`` and ``tail_span`` distribute from, so
    nothing downstream needs to know these cases are different in kind.

    **A case that did not recover is not returned** (OR-174). The march bounds
    itself at 60 s; a load at that bound is where the integration stopped, not a
    design load, and an envelope that absorbed one would have accepted a number
    nobody has. Those cases are printed in full by :func:`run`, with the
    uncontrollability statement and the referral to stability and control, and
    they reach no envelope, no distribution, no appendix and no deck.

    ``case`` is ``None``: a 23.367 condition names no V-n point, because it is a
    transient rather than a point on the manoeuvre envelope. The consequence is
    stated rather than worked around -- ``tail_span._case_weight`` returns zero
    for such a condition, so the fin's own lateral inertia relief is switched off
    on exactly these cases. That relief is *unconservative* and worth 0.7-1.8 %
    by its owner's own docstring, so its absence is safe, and it is reported in
    Section 11 rather than silently obtained by inventing a weight (OR-179).
    """
    from .select import effective_vtail_inputs, rudder_load_parts

    vt = effective_vtail_inputs(project)
    out: List[CriticalCondition] = []
    for fc in _vtail_cases(project):
        if not fc.recovered:
            continue
        s, c = fc.summary, fc.inputs
        sense = fc.sense
        q = dynamic_pressure_psf(c.v_kt)
        # The effective fin angle of attack the method actually used.
        alpha = fc.vtail_alpha_deg
        # OR-132/G-OR-86: what the rudder itself carries, through SELECT's own
        # producer and not a second copy of the arithmetic. The split is the same
        # shape -- a camber term from the rudder load and an angle-of-attack term
        # from the fin load -- so a 23.367 row states this column like every
        # other fin condition instead of printing a dash on the governing case.
        on_rudder = None
        if vt is not None:
            cam, att = rudder_load_parts(sense * s.lt50_at_peak_lb,
                                         sense * s.lt25_at_peak_lb, vt)
            on_rudder = cam + att
        # ``total_tail_load``, which is what every other fin condition calls this
        # and what Section 6's table reads -- **not** ``fy_side``. The two are the
        # same number under two consumers' names: ``fy_side`` is the case index's
        # key and belongs on the :class:`ConditionResult` :func:`run` publishes,
        # which is where OR-180 put it. A condition that answered to both would be
        # one load with two names in one object.
        loads = [
            LoadValue("Total tail load", sense * s.max_tail_load_lb, "lb",
                      key="total_tail_load"),
            LoadValue("V (EAS)", c.v_kt, "kt(EAS)", key="v_eas"),
        ]
        if on_rudder is not None:
            loads.append(LoadValue("Load on rudder", on_rudder, "lb",
                                   key="load_on_rudder"))
        out.append(CriticalCondition(
            component="vtail",
            label=f"ONE ENGINE OUT — {fc.load_case.label}{fc.engine_label}",
            far_reference=fc.load_case.far_reference,
            case=None,
            loads=loads,
            lt25=sense * s.lt25_at_peak_lb,
            lt50=sense * s.lt50_at_peak_lb,
            case_ref=CaseRef(
                case_id=fc.case_id, component="vtail",
                condition=f"one engine out — {fc.load_case.label}{fc.engine_label}",
                cg=fc.mass_case, speed_kt=c.v_kt, altitude_ft=c.alt_ft,
                far_reference=fc.load_case.far_reference,
                load_type=fc.load_case.load_type),
            safety_factor=fc.load_case.safety_factor,
            beta_deg=-sense * fc.peak.theta,      # nose toward the failed engine
            alpha_tail_deg=sense * alpha,
            delta_deg=sense * fc.peak.rudder_deg,
            q_psf=q,
            note=(f"{fc.load_case.basis} "
                  + (f"{fc.statements} " if fc.statements else "")
                  + f"Distributed from the instant of peak total "
                  f"load, t = {format_value(fc.peak.time, 's')} s. The fin's own lateral inertia "
                  f"relief is not applied: this condition names no V-n point, so "
                  f"its case weight is zero and the relief -- which is "
                  f"unconservative -- is switched off rather than guessed at."),
        ))
    return out


def time_history(project: Project, speed_label: str,
                 engine_index: Optional[int] = None) -> List[HistoryRow]:
    """The full time history for one named speed case (for the UI re-run).

    ``speed_label`` matches a :class:`_LoadCase` label (e.g. ``"VC (ultimate)"``)
    or a whole :class:`ConditionResult` title produced by :func:`run`, which on a
    multi-engine airplane carries the engine tag as well (OR-173). Both are
    accepted so the GUI's existing selectbox keeps working unchanged.
    """
    oeo = project.one_engine_out
    if oeo is None:
        raise MissingInputError("one_engine_out needs the 'one_engine_out' input slice")
    wanted = speed_label.strip()
    cases = _vtail_cases(project)
    if engine_index is None:
        # A bare speed label is the input slice's failed engine, at the speed
        # the sweep delivered (design note 74 D-74.6).
        for fc in cases:
            if fc.load_case.label == wanted and fc.engine_index == oeo.failed_engine_index:
                return simulate(fc.inputs)[0]
    for fc in cases:
        if engine_index is not None and fc.engine_index != engine_index:
            continue
        if wanted in (fc.load_case.label, fc.title,
                      f"{fc.load_case.label}{fc.engine_label}"):
            return simulate(fc.inputs)[0]
    raise ValueError(f"unknown one-engine-out speed case {speed_label!r}")


def run(project: Project) -> ModuleResult:
    """Run ONENGOUT: the one-engine-out maximum vertical-tail load at each speed.

    One :class:`ConditionResult` per speed **per engine** (note 44 OR-173): engine
    thrust, windmill drag, maximum yawing velocity, **maximum tail load**, the
    25%/50% MAC loads at the peak, and the time to recovery (FAR 23.367). Failing
    one engine gives the fin one sense of load and a fin is sized for both, so
    every entered engine whose failure produces a yawing moment is marched.

    Every case the module produces is published here, **including one that did
    not recover** -- the load at the simulation bound, with the uncontrollability
    statement and the referral to stability and control beside it. What such a
    case does not do is reach an envelope: :func:`vtail_conditions` is the filter,
    and OR-174 is why the two lists differ.
    """
    conditions: List[ConditionResult] = []
    for fc in _vtail_cases(project):
        c, s = fc.inputs, fc.summary
        # The butt line as entered, signed: echoed at the entry's own spelling (#231).
        butt_line = f"{fc.sense * c.bleng:g}"  # note 65 exempt: an entered value's echo
        conditions.append(ConditionResult(
            title=fc.title,
            far_reference=fc.load_case.far_reference,
            safety_factor=fc.load_case.safety_factor,
            case_ref=CaseRef(
                case_id=fc.case_id, component="vtail",
                condition=f"one engine out — {fc.load_case.label}{fc.engine_label}",
                cg=fc.mass_case, speed_kt=c.v_kt, altitude_ft=c.alt_ft,
                far_reference=fc.load_case.far_reference,
                load_type=fc.load_case.load_type),
            values=[
                LoadValue("V (EAS)", c.v_kt, "kt(EAS)", key="v_eas"),
                LoadValue("Engine thrust", s.thrust_lb, "lb", key="engine_thrust"),
                LoadValue("Windmill drag", s.windmill_drag_lb, "lb", key="windmill_drag"),
                LoadValue("Max yawing velocity", s.max_yaw_rate_deg_s, "deg/s", key="max_yawing_velocity"),
                # Keyed ``fy_side`` because it *is* the fin's side load, and the
                # case index maps loads by key: under ``max_tail_load`` every
                # 23.367 row reached the published case file with an ID, a
                # regulation, a speed, a factor and no load at all (OR-180).
                LoadValue("Max tail load", fc.sense * s.max_tail_load_lb, "lb", key="fy_side"),
                LoadValue("Load at 25% MAC (at peak)", fc.sense * s.lt25_at_peak_lb, "lb",
                          key="load_at_25_pct_mac_at_peak"),
                LoadValue("Load at 50% MAC (at peak)", fc.sense * s.lt50_at_peak_lb, "lb",
                          key="load_at_50_pct_mac_at_peak"),
                LoadValue("Time to recovery", s.time_to_recovery_s, "s", key="time_to_recovery"),
            ],
            note=(f"{fc.load_case.basis} "
                  + (f"{fc.statements} " if fc.statements else "")
                  # 1-based and signed, like every other statement of the failed
                  # engine's identity and side (#231; OR-15 admission widened to
                  # this line 2026-09-08): the march runs on the magnitude and
                  # publishes the side through ``sense``, so the entered butt
                  # line is recovered the same way the report recovers it.
                  + f"Failed engine {fc.engine_index + 1} at butt line "
                  f"{butt_line} in; "
                  f"IZZ {format_value(c.izz, 'slug-ft^2')} slug-ft^2 from {fc.inertia}"
                  + (", CG as entered" if project.one_engine_out is not None
                     and project.one_engine_out.xcg_in else
                     f", CG of loading '{fc.mass_case}'")
                  + f"; marched at {format_value(c.alt_ft, 'ft')} ft. "
                  f"Peak total load at t = {format_value(fc.peak.time, 's')} s."
                  + ("" if s.recovered else
                     f" NOT recovered within {format_value(_MAX_SIM_TIME_S, 's')} s — the airplane is "
                     "uncontrollable at this speed"
                     + (" (VS stands in for VMC here, and is likely below it)"
                        if fc.load_case.label == "VS" else "")
                     + "; the tail load and "
                     "yaw rate are the values at the simulation limit. This case is "
                     "referred to stability and control for assessment and is EXCLUDED "
                     "from the vertical-tail design envelope, its load distributions and "
                     "the exported deck (design note 44 OR-174).")),
        ))
    return ModuleResult(module=MODULE_NAME, conditions=conditions)


register(MODULE_NAME, run)

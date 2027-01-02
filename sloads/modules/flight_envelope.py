"""Flight envelope (V-n diagram) + balancing tail loads, from FLTLOADS.BAS.

FLTLOADS balances the airplane at every corner of the FAR 23.333 maneuver and
gust flight envelope: at each point it finds the angle of attack that produces
the required normal load factor and the horizontal-tail load that zeroes the
pitching moment about the CG. The balanced matrix (one row per condition x CG x
altitude) is the core of the loads analysis -- SELECT prunes it to the critical
points and WINGINER/NETLOADS consume the wing loads (Reference 1 Ch 8).

The balance (FLTLOADS.BAS subroutine 3900) takes the airplane-*less-tail*
aerodynamic coefficients as polynomials (produced by the Ch 7 aero-coefficients
program and entered as input here -- AIRLOADS/Step C1 does not yet emit them):

    CL = C0 + (C1*a + C2*a^2 + C3*a^3 + C4*a^4) * G/Gmn        (a = AoA, deg)
    CD = D0 + D1*CL + D2*CL^2 + D3*CL^3 + D4*CL^4
    CM = M0 + (M1*a + M2*a^2 + M3*a^3 + M4*a^4) * G/Gmn

with the Glauert compressibility factor ``G = 1/sqrt(1 - M^2)`` applied relative
to the reference Mach ``Mn`` at which the coefficients were obtained. Wing forces
relative to the wind and rotated into the airplane reference:

    L = CL*Q*S,  D = CD*Q*S,  M = CM*Q*S*MAC,   Q = V^2/295   (V in KEAS)
    LZ = L*cos(a) + D*sin(a),  DX = D*cos(a) - L*sin(a)

The balancing horizontal-tail load takes moments about the CG (Ch 8 "Equations"):

    LT = [MM + LZ*(Xcg - Xw) - DX*(Zcg - Zw)] / (XT - Xcg)
    NZ = (LZ + LT) / W

where ``Xw``/``Zw`` are the station/waterline of 25% wing MAC and ``XT`` the tail
centre of pressure (``XTC`` ~ 5% tail MAC flaps-up, ``XTF`` ~ 25% flaps-down; the
Ch 8 "Assumption" -- SELECT later refines this rationally). The angle of attack
is iterated until ``NZ`` matches the required load factor; for stall-line
conditions the dynamic pressure is then iterated until ``CL`` equals the
Mach-adjusted stall ``CL``. The stall CL varies with Mach by a least-squares fit
to the CLmax-vs-Mach curve of an AR-6 23016/23009 wing (Ch 8).

Gust load factors (FAR 23.341, subroutine 4864):

    mu = 2(W/S) / (rho * (MAC/12) * a * g),   Kg = 0.88*mu / (5.3 + mu)
    NZ = 1 + NG * Kg * Ude * V * a / (498 * W/S)

with ``a`` the wing lift-curve slope per degree (C1, Glauert-corrected) and the
derived gust velocity ``Ude`` 50 fps at VC / 25 fps at VD (tapering above
20,000 ft). The maneuver/gust corner set per category follows FLTLOADS.BAS lines
1000-1594 (cruise configuration).

Reference: FLTLOADS.BAS (Appendix C p421-428), Ref 1 Ch 8; worked example
Appendix A "V-n Data" p179-180 (cruise, CG1: MAN A V 121.3 / NZ +3.80 / LZW
+12419 / LT +493; GUST +C NZ +3.96; BAL A LT +18).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Callable, List, NamedTuple, Optional

from .. import load_types
from ..aero_curves import clmax_curve as _clmax_curve
from ..aero_curves import drag_cd, lift_cl, moment_cm
from ..cg_cases import flight_cases
from ..constants import (
    DEG_PER_RAD,
    GUST_LOAD_FACTOR_DIVISOR,
    IN_PER_FT,
    NZ_BALANCE_TOL,
    RAD_PER_DEG,
    RHO_SL,
    G,
    dynamic_pressure_psf,
    eas_from_dynamic_pressure,
    gust_alleviation_factor,
    gust_ude_fps,
    other_side_percent,
    standard_atmosphere,
)
from ..convergence import SolveState, solver_failure
from ..derived_geometry import (
    WingReference,
    require_wing_reference,
    wing_reference,
)
from ..models import (
    CATEGORIES,
    AeroCoeffSet,
    CgCase,
    ConditionResult,
    EnvelopeResult,
    FlightLoadsInput,
    LoadValue,
    MissingInputError,
    ModuleResult,
    Project,
    TailBalanceLoad,
    VnPoint,
    normalise_code,
)
from ..power import STATE_ON, PitchTerms, pitch_terms, power_label, power_on, rated_thrusts
from ..registry import register
from ..units import format_value
from .structural_speeds import design_speeds, design_weight_lb, maneuver_load_factors

# 23.345 = high-lift devices (the flaps-down envelope, n<=2 at sea level).
_FAR = "23.333/23.337/23.341/23.345/23.421"

# Trip bounds on the balance's two iterations (FLTLOADS.BAS spun both without a
# bound). Named because the refusals quote them: exhausting either is a defect,
# not a tuning knob -- no shipped fixture takes more than 6 outer trips, and the
# only solve that ever reaches the bound is a clamped one, which now breaks out.
_OUTER_TRIPS = 200
_INNER_TRIPS = 400


# --------------------------------------------------------------------------- #
# Atmosphere & compressibility (FLTLOADS.BAS subroutine 3900)
# --------------------------------------------------------------------------- #
# Both the density ratio (M4-23) and the speed of sound are *read* from the one
# shared atmosphere in ``constants``. FLTLOADS.BAS carried its own speed-of-sound
# constants (518.688 deg R at sea level, 575 kt above the tropopause, vs the shared
# law's 518.4 / 574.94): +0.03 % in ``a``, measured 2026-08-17 to move no printed
# oracle (only the SELECT regression pins and the frozen digest), so per the
# exact-by-default policy the private atmosphere was retired (review C-7).
def density_ratio(alt_ft: float) -> float:
    return standard_atmosphere(alt_ft)[1]


def _speed_of_sound(alt_ft: float) -> float:
    return standard_atmosphere(alt_ft)[0]


# The coefficient polynomials and the CLmax-vs-Mach fit live in
# ``sloads.aero_curves`` (M4-5) so the Aerodynamic Data page's plotted curve and
# this balance evaluate one authority; the arithmetic is unchanged (bit-for-bit,
# Appendix A oracle-locked).


# --------------------------------------------------------------------------- #
# The balance (FLTLOADS.BAS subroutine 3900)
# --------------------------------------------------------------------------- #
@dataclass
class _Balanced:
    v_eas: float
    nz: float
    alpha: float
    g: float
    cl: float
    mm: float
    lz: float
    lt: float
    dx: float
    #: How the dynamic-pressure iteration ended (:mod:`sloads.convergence`).
    #: Only ``CONVERGED`` or ``CLAMPED`` is ever returned -- ``FAILED`` is raised.
    state: SolveState = SolveState.CONVERGED
    #: The thrust the point was balanced with (power on), ``None`` power off.
    terms: Optional[PitchTerms] = None


def _balance(n: float, v_init: float, mach_cap: float, config: AeroCoeffSet,
             cg: CgCase, fl: FlightLoadsInput, wr: WingReference,
             altitude_ft: float,
             thrust: Optional[Callable[[float], PitchTerms]] = None) -> _Balanced:
    """Balance one flight condition: solve AoA for load factor ``n`` (subr 3900).

    ``v_init`` is the equivalent airspeed (a guess for stall-line conditions,
    where the dynamic pressure is then iterated until CL hits the stall limit).

    Both loops report how they ended (#33, :mod:`sloads.convergence`). The
    angle-of-attack loop has one acceptable end -- the load factor inside its
    ±0.005 band -- and **raises** otherwise. The dynamic-pressure loop has two:
    CL on the (Mach-adjusted) stall line, or a **clamped** solve, where the Mach
    cap pins the true airspeed so ``q`` returns to the same value every trip and
    the iteration has no lever. Clamped is a real flight state, not a defect
    (decision **D-30**): the airplane is stall-limited at that altitude, which
    **23.333(b)** excludes from the manoeuvring envelope rather than owing. It is
    detected as an exact fixed point in ``q``, so breaking on it is arithmetically
    the same as spinning out the remaining trips -- every one of them recomputes
    the identical inner solve from the identical ``q``. Exhausting the trips with
    ``q`` still moving is neither, and raises.

    **Power on** (design note 21 §10, #226). ``thrust`` gives the engines' share
    of the balance about this CG at an equivalent airspeed
    (:func:`sloads.power.pitch_terms` of the P-14 rating there); it adds its
    moment to the tail-load numerator and its normal force to ``NZ``:

        LT = [MM + LZ*(Xcg - Xw) - DX*(Zcg - Zw) + M_T] / (XT - Xcg)
        NZ = (LZ + LT + F_zT) / W

    re-rated on every dynamic-pressure trip. A fixed-speed condition keeps its
    speed (P-10); a stall-line condition stays on the stall line, the thrust's
    tail download moving its speed a little (§10.4 P-10 clarified), since the
    wing cannot fly above its CLmax. ``None`` is FLTLOADS' own balance,
    arithmetic unchanged.
    """
    xt = fl.xtf if config.flaps_down else fl.xtc
    s = wr.s_sqft
    mac = wr.mac
    gmn = 1.0 / math.sqrt(1.0 - fl.mn ** 2)
    kmn = _clmax_curve(fl.mn)
    sig = density_ratio(altitude_ft)
    a_sound = _speed_of_sound(altitude_ft)

    q = dynamic_pressure_psf(v_init)
    last: Optional[_Balanced] = None
    q_prev: Optional[float] = None
    for _ in range(_OUTER_TRIPS):  # outer: dynamic-pressure iteration (stall line)
        v = eas_from_dynamic_pressure(q)
        vt = v / math.sqrt(sig)
        mh = vt / a_sound
        if mh > mach_cap:
            mh = mach_cap
        vt = mh * a_sound
        v = vt * math.sqrt(sig)
        q = dynamic_pressure_psf(v)
        g = 1.0 / math.sqrt(1.0 - mh ** 2)
        stall_cl = config.stall_cl * _clmax_curve(mh) / kmn
        neg_stall_cl = config.neg_stall_cl * _clmax_curve(mh) / kmn
        # The Mach cap above pins ``v`` (and so ``q``) to one value; if this trip
        # asks the inner solve the same question as the last, no further trip can
        # answer it differently. That is the clamp, tested exactly.
        no_lever = q == q_prev
        q_prev = q
        terms = thrust(v) if thrust is not None else None

        al = -10.0 if n < 0 else 10.0
        da = 10.0
        cl = lz = dx = mm = 0.0
        for _ in range(_INNER_TRIPS):  # inner: angle-of-attack iteration
            cl = lift_cl(config, al, g, gmn)
            cd = drag_cd(config, cl)
            cm = moment_cm(config, al, g, gmn)
            ll = cl * q * s
            d = cd * q * s
            mm = cm * q * s * mac
            lz = ll * math.cos(al * RAD_PER_DEG) + d * math.sin(al * RAD_PER_DEG)
            dx = d * math.cos(al * RAD_PER_DEG) - ll * math.sin(al * RAD_PER_DEG)
            lt = _tail_load(lz, dx, mm, cg, wr, xt, terms)
            nz = ((lz + lt) / cg.weight_lb if terms is None
                  else (lz + lt + terms.fz) / cg.weight_lb)
            if n - NZ_BALANCE_TOL <= nz <= n + NZ_BALANCE_TOL:
                break
            da = 0.75 * da
            if nz > n + NZ_BALANCE_TOL:
                al -= da
            elif nz < n - NZ_BALANCE_TOL:
                al += da
            if da < 0.005:
                da = 0.005
        else:  # trips exhausted with NZ outside its band -- no balance exists here
            raise solver_failure(
                "the flight-envelope angle-of-attack iteration",
                trips=_INNER_TRIPS,
                detail=(f"target n={n:.4g}, reached NZ={nz:.6g} at alpha={al:.6g} deg, "
                        f"V={v:.6g} kt(EAS), {altitude_ft:.0f} ft, CG '{cg.name}', "
                        f"config '{config.name}'"),
            )
        last = _Balanced(v_eas=v, nz=nz, alpha=al, g=g, cl=cl, mm=mm, lz=lz,
                         lt=_tail_load(lz, dx, mm, cg, wr, xt, terms),
                         dx=dx, terms=terms)

        # Dynamic-pressure iteration to bring CL onto the (Mach-adjusted) stall line.
        if neg_stall_cl - 0.005 <= cl <= stall_cl + 0.005:
            break
        if no_lever:  # q is a fixed point off the stall line: stall-limited (D-30)
            last.state = SolveState.CLAMPED
            break
        nw = n * cg.weight_lb
        if cl > stall_cl + 0.005:
            q = q + 0.75 * (-q / ((cl - stall_cl) * s * q / nw - 1.0) - q)
        elif cl < neg_stall_cl - 0.005:
            q = q + 0.75 * (-q / ((cl - neg_stall_cl) * s * q / nw - 1.0) - q)
    else:  # trips exhausted with q still moving: neither on the stall line nor pinned
        raise solver_failure(
            "the flight-envelope dynamic-pressure iteration",
            trips=_OUTER_TRIPS,
            detail=(f"CL={cl:.6g} against a stall band [{neg_stall_cl:.6g}, "
                    f"{stall_cl:.6g}] at n={n:.4g}, V={v:.6g} kt(EAS), "
                    f"{altitude_ft:.0f} ft, CG '{cg.name}', config '{config.name}'"),
        )
    assert last is not None
    return last


def _tail_load(lz: float, dx: float, mm: float, cg: CgCase, wr: WingReference,
               xt: float, thrust: Optional[PitchTerms]) -> float:
    """The balancing tail load about the CG (Ch 8 "Equations"), with the
    power-on thrust moment when there is one (design note 21 §10)."""
    if thrust is None:
        return (lz * (cg.xcg - wr.xw) - dx * (cg.zcg - wr.zw) + mm) / (xt - cg.xcg)
    return (lz * (cg.xcg - wr.xw) - dx * (cg.zcg - wr.zw) + mm + thrust.moment) / (xt - cg.xcg)


def _gust_load_factor(ng: int, v: float, mach_cap: float, ref: str, config: AeroCoeffSet,
                      cg: CgCase, fl: FlightLoadsInput, wr: WingReference,
                      altitude_ft: float) -> float:
    """Gust normal load factor (FAR 23.341, subroutine 4864).

    ``ref`` is the speed the gust is applied at ("C" = VC, "D" = VD, "F" = VF),
    selecting the derived gust velocity Ude.
    """
    h = altitude_ft
    sig = density_ratio(h)
    ude = gust_ude_fps(ref, h)
    vt = v / math.sqrt(sig)
    a_sound = _speed_of_sound(h)
    mh = vt / a_sound
    if mh > mach_cap:
        mh = mach_cap
    vt = mh * a_sound
    v = vt * math.sqrt(sig)
    g = 1.0 / math.sqrt(1.0 - mh ** 2)
    gmn = 1.0 / math.sqrt(1.0 - fl.mn ** 2)
    c1 = config.lift[1] * g / gmn          # lift-curve slope per deg, Glauert-corrected
    rho = RHO_SL * sig
    ws = cg.weight_lb / wr.s_sqft
    ug = 2.0 * ws / (rho * wr.mac / IN_PER_FT * c1 * DEG_PER_RAD * G)
    kg = gust_alleviation_factor(ug)
    return 1.0 + ng * kg * ude * v * c1 * DEG_PER_RAD / (GUST_LOAD_FACTOR_DIVISOR * ws)


def gust_at_vf(project: Project) -> Optional[float]:
    """The flaps-extended gust load factor NG the envelope itself computes at
    its GUST VF corner, or ``None`` when the envelope cannot answer (note 36,
    OV-6; C210-39, owner directive).

    **The derivation owner** ``flap_loads.gust_load_factor`` falsy-derives
    from: the maximum positive GUST VF load factor over exactly the corner set
    :func:`build_envelope` runs -- the same :func:`_gust_load_factor` /
    :func:`~sloads.constants.gust_ude_fps` internals ("F" reference, Ude 25 fps), the same
    flaps-down configuration(s) x FLIGHT CG cases, under the same
    flaps-at-sea-level-only rule (FLTLOADS.BAS line 3000) -- so the derived NG
    is exactly the **target** factor the envelope's own GUST VF case balances
    to (gate G-OV-2). The balanced case lands within the balance's ±0.005 NZ
    stop of it, not on it: 2.3041 against 2.3007 on ga6_normal (CG4,
    Chapter 3's worked example). Deliberately not a re-spelling via ``vn_diagram`` (whose
    ``GustInputs`` has no "F" branch): a second chain would be the drift this
    note cures. ``None`` -- and the consumer's blank field then stays 0, the
    pre-note behaviour -- when there is no flaps-down coefficient set, no
    sea-level altitude in play, or the inputs the balance itself needs are
    absent. :func:`gust_at_vf_absence` says which.
    """
    return _gust_at_vf(project)[0]


def gust_at_vf_absence(project: Project) -> Optional[str]:
    """Why :func:`gust_at_vf` has no answer, as a clause, or ``None`` when it
    has one (#361). Read from the same precondition walk, so the stated reason
    and the ``None`` cannot disagree."""
    return _gust_at_vf(project)[1]


def _gust_at_vf(project: Project) -> "tuple[Optional[float], Optional[str]]":
    """``(NG, None)``, or ``(None, reason)`` -- :func:`gust_at_vf`'s one walk."""
    fl = project.flight_loads
    if fl is None:
        return None, "there is no flight-loads input"
    if project.speeds is None:
        return None, "there are no design speeds"
    wr = wing_reference(project)
    if wr is None:
        return None, "there is no integrable wing planform"
    try:
        flapped = [c for c in balance_configs(project.aero_coeffs) if c.flaps_down]
    # refusal: a coefficient set the balance cannot use derives no NG; the
    # reason is the refusal's own sentence, naming the field (#515)
    except MissingInputError as exc:
        return None, f"the aerodynamic coefficient sets cannot be used ({exc})"
    if not flapped:
        return None, "the project has no flaps-down aerodynamic coefficient set"
    cgs = flight_cases(project)
    if not cgs:
        return None, "there is no flight CG case"
    alts = [a for a in fl.altitudes_ft if a <= 0.0]
    if not alts:
        return None, "no sea-level altitude is analysed (flaps are balanced at sea level only)"
    try:
        di = design_inputs(project)
    # refusal: no design inputs, no derived NG; the reason names the refusal,
    # and FLAPLOAD's own STRSPEED read raises it
    except (MissingInputError, ValueError) as exc:
        return None, f"the design speeds cannot be resolved ({exc})"
    best: Optional[float] = None
    for alt in alts:
        for config in flapped:
            for cg in cgs:
                if cg.weight_lb <= 0.0:
                    continue
                n = _gust_load_factor(1, di.vf, di.mc, "F", config, cg, fl, wr, alt)
                if best is None or n > best:
                    best = n
    if best is None:
        return None, "no flight CG case has a positive weight"
    return best, None


# --------------------------------------------------------------------------- #
# Design speeds / load factors (read from STRSPEED, the owner)
# --------------------------------------------------------------------------- #
@dataclass
class _DesignInputs:
    va: float
    vc: float
    vd: float
    vf: float
    mc: float
    md: float
    n_pos: float
    n_neg: float
    category: str


def design_inputs(project: Project) -> _DesignInputs:
    """Pull VA/VC/VD/VF, MC/MD and the limit load factors from STRSPEED."""
    sp = project.speeds
    if sp is None:  # both callers have already refused; the same refusal for direct callers
        raise MissingInputError("flight_envelope needs 'speeds' (STRSPEED) for the design speeds")
    vals = {}
    for cond in design_speeds(project, sp):
        for lv in cond.values:
            vals[lv.key] = lv.value
    cat = normalise_code(sp.category, CATEGORIES, "FAR 23 category")
    n_pos, _, n_neg, _ = maneuver_load_factors(cat, design_weight_lb(project, sp), sp.chosen_n, sp.chosen_nneg)
    return _DesignInputs(
        va=vals["maneuver_speed_va"], vc=vals["cruise_speed_vc"],
        vd=vals["dive_speed_vd"], vf=vals["flap_speed_vf"],
        mc=vals["cruise_mach_mc"], md=vals["dive_mach_md"],
        n_pos=n_pos, n_neg=n_neg, category=cat,
    )


# --------------------------------------------------------------------------- #
# Cruise maneuver + gust corner set (FLTLOADS.BAS lines 1000-1594)
# --------------------------------------------------------------------------- #
def _config_points(config: AeroCoeffSet, cg: CgCase, fl: FlightLoadsInput,
                   wr: WingReference, alt: float, di: _DesignInputs,
                   case: int, targets: Optional[List[_Target]] = None,
                   ) -> "tuple[List[VnPoint], int, List[int]]":
    """The cruise maneuver+gust V-n corner points for one config / CG / altitude.

    Returns the points, the running case counter, and the case numbers whose
    balance came back **clamped** (#33) -- the stall-limited corners. When
    ``targets`` is given, each point's target load factor and Mach cap are
    appended to it, for its power-on twin (:func:`_power_on_twins`).
    """
    w = cg.weight_lb
    s = wr.s_sqft
    pts: List[VnPoint] = []
    clamped: List[int] = []
    state = {"v9": 0.0}

    def stall_v(n: float, clmax: float) -> float:
        # FLTLOADS.BAS: V = 0.9*sqrt(N*W*295/(CLmax*S)); N and CLmax share a sign.
        return 0.9 * eas_from_dynamic_pressure(n * w / (clmax * s))

    def add(cond: str, n: float, v: float, cap: float) -> _Balanced:
        nonlocal case
        b = _balance(n, v, cap, config, cg, fl, wr, alt)
        case += 1
        if b.state is SolveState.CLAMPED:
            clamped.append(case)
        pts.append(VnPoint(
            case=case, condition=cond, config=config.name, cg=cg.name, altitude_ft=alt,
            v_eas_kt=b.v_eas, nz=b.nz, alpha_deg=b.alpha, g_corr=b.g, cl=b.cl,
            m_wf=b.mm, lzw=b.lz, lt=b.lt, dx=b.dx,
        ))
        if targets is not None:
            targets.append(_Target(case=case, n=n, cap=cap, config=config, cg=cg))
        return b

    def add_gust(cond: str, ng: int, v: float, cap: float, ref: str) -> _Balanced:
        n = _gust_load_factor(ng, v, cap, ref, config, cg, fl, wr, alt)
        return add(cond, n, v, cap)

    cat = di.category
    np_, nneg = di.n_pos, di.n_neg
    scl, ncl = config.stall_cl, config.neg_stall_cl

    add("STALL 1G", 1.0, stall_v(1.0, scl), di.md)
    state["v9"] = add("STALL +N", np_, stall_v(np_, scl), di.md).v_eas
    add("MAN A", np_, di.va, di.mc)
    add("MAN C", np_, di.vc, di.mc)
    add("MAN D", np_, di.vd, di.md)
    add("MAN -D", -1.0 if cat in ("U", "A") else 0.0, di.vd, di.md)
    add("MAN -C", nneg, di.vc, di.mc)
    add("STALL -N", nneg, stall_v(nneg, ncl), di.md)
    add("STALL -1G", -1.0, stall_v(-1.0, ncl), di.md)
    add_gust("GUST +C", 1, di.vc, di.mc, "C")
    add_gust("GUST +D", 1, di.vd, di.md, "D")
    add_gust("GUST -D", -1, di.vd, di.md, "D")
    add_gust("GUST -C", -1, di.vc, di.mc, "C")
    add("BAL A", 1.0, di.va, di.mc)
    add("BAL C", 1.0, di.vc, di.mc)
    add("BAL D", 1.0, di.vd, di.md)
    add("ST ROL A", 2.0 * np_ / 3.0, di.va, di.mc)
    add("ST ROL C", 2.0 * np_ / 3.0, di.vc, di.mc)
    add("ST ROL D", 2.0 * np_ / 3.0, di.vd, di.md)
    # FAR 23.349(a): the airplane balanced at the average of the 100 % and p %
    # sides of condition A (design note 52, D-52.1/D-52.11/D-52.13) -- ``p``
    # from its one owner, which refuses an acrobatic project by name.
    p = other_side_percent(w, cat)
    add("AC ROLL", np_ * (100.0 + p) / 200.0, state["v9"], di.mc)
    return pts, case, clamped


def _flap_config_points(config: AeroCoeffSet, cg: CgCase, fl: FlightLoadsInput,
                        wr: WingReference, alt: float, di: _DesignInputs,
                        case: int) -> "tuple[List[VnPoint], int, List[int]]":
    """The flaps-extended (LANDING) V-n corner set at the flap speed VF
    (FLTLOADS.BAS subroutine 3000): the flap envelope is limited to n=2 (FAR 23.345)
    and investigated at sea level only. Conditions: stall at 2/3 g / 1 g / 2 g, the
    n=2 and n=0 maneuver points at VF, the +/- gusts at VF (Ude 25 fps), and the VF /
    1.4 Vs balancing points.

    BAL 1.4VSF balances the airplane at 1.4x the **1-g flaps-down stall (STALL 1GL)**
    speed -- FLTLOADS.BAS (Code.pdf p300-302) saves the STALL 1GL speed for this
    condition, and Appendix A p178 case 9 prints V 83.6 kt / LT -430 lb (landing-config
    polynomials p176). (Earlier code balanced at 1.4x the STALL 2G speed, giving a
    balance speed ~1.4x too high and a tail load ~2.2x too large -- review finding T2.)"""
    w, s = cg.weight_lb, wr.s_sqft
    scl = config.stall_cl
    pts: List[VnPoint] = []
    clamped: List[int] = []

    def stall_v(n: float) -> float:
        return 0.9 * eas_from_dynamic_pressure(n * w / (scl * s))

    def add(cond: str, n: float, v: float, cap: float) -> _Balanced:
        nonlocal case
        b = _balance(n, v, cap, config, cg, fl, wr, alt)
        case += 1
        if b.state is SolveState.CLAMPED:
            clamped.append(case)
        pts.append(VnPoint(
            case=case, condition=cond, config=config.name, cg=cg.name, altitude_ft=alt,
            v_eas_kt=b.v_eas, nz=b.nz, alpha_deg=b.alpha, g_corr=b.g, cl=b.cl,
            m_wf=b.mm, lzw=b.lz, lt=b.lt, dx=b.dx,
        ))
        return b

    def add_gust(cond: str, ng: int, v: float, cap: float) -> _Balanced:
        n = _gust_load_factor(ng, v, cap, "F", config, cg, fl, wr, alt)
        return add(cond, n, v, cap)

    add("STAL 2/3G", 2.0 / 3.0, stall_v(2.0 / 3.0), di.mc)
    v_1gl = add("STALL 1GL", 1.0, stall_v(1.0), di.mc).v_eas
    add("STALL 2G", 2.0, stall_v(2.0), di.mc)
    add("MAN 2G VF", 2.0, di.vf, di.mc)
    add("MAN 0G VF", 0.0, di.vf, di.mc)
    add_gust("GUST VF", 1, di.vf, di.mc)
    add_gust("GUST -VF", -1, di.vf, di.mc)
    add("BAL VF", 1.0, di.vf, di.mc)
    add("BAL 1.4VSF", 1.0, 1.4 * v_1gl, di.mc)
    return pts, case, clamped


# --------------------------------------------------------------------------- #
# Envelope builder + Project entry point
# --------------------------------------------------------------------------- #
def balance_configs(aero) -> List[AeroCoeffSet]:
    """The airplane-less-tail coefficient sets the balance runs over.

    The cruise (flaps-up) set first, then the flaps-down set. Step G4 folds the
    off-by-default Munk fuselage ``dCm/dalpha`` increment into each config's M1 on a
    *local copy* -- the stored raw coefficients are left untouched, and a disabled
    (or zero) increment is a no-op so the Appendix A/B oracles stay bit-for-bit.
    Shared by :func:`build_envelope` and :func:`trim_sweep` so both see the same
    (fuselage-augmented) coefficients -- which makes it the one place to refuse a
    set whose stall CL is zero (#81). Every stall speed here is
    ``sqrt(n·W / (CL·S))``, so a zero stall CL is not a small number but a
    division by zero, and the message it used to raise -- "cannot run yet --
    float division by zero" -- named neither the quantity nor the page. The fill
    that produces the value is ``AeroCoefficientsInput.normalize``; this is the
    guard for any writer that gets past it, stated the way STRSPEED already
    states the same missing input.

    It is also where a set with **no alpha lever** is refused (#144). The inner
    balance moves alpha until ``NZ`` lands in its ``NZ_BALANCE_TOL`` band; if ``C1..C4`` are
    all zero, ``CL`` (and with it ``LZ``, ``MM`` and the tail load) is the same
    number at every alpha, so no trip can answer differently and the loop
    exhausts as "did not converge in 400 iterations ... reached NZ=0 at
    alpha=41.3861 deg" -- a solver failure naming no input, on a page that was
    working a moment earlier. The zero-slope set is not a poor fit but an
    unsolvable one, which is why it is refused here rather than warned: a
    *negative* or implausible slope still balances, and stays the
    ``aero_lift_slope_sign`` ``ConsistencyWarning`` it is today.

    **The ruling on the other two polynomials: only lift is guarded.** An
    all-zero drag or moment polynomial is a legitimate entry -- a set may
    honestly carry no drag polar or no ``CM`` fit, and the balance solves
    perfectly well without either (``CD = 0`` and ``CM = 0`` are values, not
    voids). An all-zero lift polynomial is not the same statement: it says the
    set carries no airplane, and there is no flight condition it can describe.
    """
    configs: List[AeroCoeffSet] = []
    if aero is not None:
        if aero.cruise is not None:
            configs.append(aero.cruise)
        if aero.flaps_down is not None:
            configs.append(aero.flaps_down)
        for config in configs:
            if not config.stall_cl:
                raise MissingInputError(
                    f"flight_envelope: the '{config.name}' coefficient set has no "
                    "stall CL, and every stall speed divides by it. Set the maximum "
                    "lift coefficients (clmax_clean / clmax_flap) on the Aerodynamic "
                    "Data page, or enter this set's own stall CL."
                )
            # The flaps-up corners fly STALL -N and STALL -1G, and each stall
            # speed divides by the negative stall CL; a flaps-down set flies no
            # negative stall point. Refused by name, not as a bare
            # ZeroDivisionError (#330) -- the #81 class, one sign further.
            if not config.flaps_down and not config.neg_stall_cl:
                raise MissingInputError(
                    f"flight_envelope: the '{config.name}' coefficient set has no "
                    "negative stall CL, and the STALL -N and STALL -1G speeds "
                    "divide by it. Set clmax_clean_neg on the Aerodynamic Data "
                    "page, or enter this set's own negative stall CL."
                )
            if not any(config.lift[1:]):
                raise MissingInputError(
                    f"flight_envelope: the '{config.name}' coefficient set's lift "
                    "polynomial has no alpha term (C1..C4 all zero), so CL cannot "
                    "move and no angle of attack balances any load factor. Enter "
                    "the set's lift coefficients on the Aerodynamic Data page, or "
                    "remove the set."
                )
        fm = aero.fuselage_moment
        if fm is not None and fm.enabled and fm.d_cm_dalpha:
            configs = [
                replace(c, moment=(c.moment[0], c.moment[1] + fm.d_cm_dalpha,
                                   c.moment[2], c.moment[3], c.moment[4]))
                for c in configs
            ]
    return configs


def build_envelope(project: Project) -> EnvelopeResult:
    """Compute the full balanced V-n matrix + balancing tail loads (the
    :class:`EnvelopeResult` payload for ``Project.envelope``).

    Source: Reference 1 Ch 8 pp. 59-66; FLTLOADS.BAS (Appendix C pp. 421-431),
    the balance iteration lines 4022-4135 (p. 428); 14 CFR 23.333, 23.341
    and 23.345.
    """
    fl = project.flight_loads
    if fl is None:
        raise MissingInputError("Project has no 'flight_loads' inputs for the flight_envelope module")
    wr = require_wing_reference(project)
    if project.speeds is None:
        raise MissingInputError("flight_envelope needs 'speeds' (STRSPEED) for the design speeds")
    configs = balance_configs(project.aero_coeffs)
    if not configs:
        raise MissingInputError(
            "flight_envelope needs 'aero_coeffs' (cruise and/or flaps-down coefficient sets)"
        )
    cg_cases = flight_cases(project)
    if not cg_cases:
        raise MissingInputError("flight_envelope needs at least one CG case")
    # A case with no weight is not a light case -- every stall speed here is
    # sqrt(n*W/(CL*S)) and every balance divides by W, so it is a division by
    # zero that takes the whole envelope (and SELECT with it) down. It arrives
    # from any writer that creates a case before it is filled in: the oracle
    # GUI's row counter attaches a blank `FLIGHT`-tagged CG case the moment it
    # is added, which read as "cannot run yet" on a page that had been working
    # a second earlier. Named here, at the point that divides, for every writer.
    weightless = [c.name or f"case {i + 1}" for i, c in enumerate(cg_cases)
                  if c.weight_lb <= 0.0]
    if weightless:
        raise MissingInputError(
            "flight_envelope: weight/CG case(s) "
            + ", ".join(f"'{n}'" for n in weightless)
            + " carry no weight, and every balance divides by it. Enter the "
            "weight and CG on the Weight & Mass page, or delete the case."
        )
    # A tail CP at the datum is never a real airplane -- xtc/xtf feed the tail
    # arm (xt - xcg) directly, so the field's 0.0 default puts the tail CP tens
    # of inches *ahead* of the CG, sign-flips the arm, and balances cleanly to a
    # plausible-looking, silently wrong matrix (C210-21). Refused by name here,
    # at the point that consumes it, for every writer; warned pre-run by
    # ``validation._check_tail_cp_stations``. Only stations a config in play
    # will actually read are required: xtf matters only when a flaps-down set
    # exists and a sea-level altitude admits it (FLTLOADS.BAS line 3000).
    unset = []
    if any(not c.flaps_down for c in configs) and fl.xtc <= 0.0:
        unset.append("xtc (flaps up)")
    if (any(c.flaps_down for c in configs)
            and any(alt <= 0.0 for alt in fl.altitudes_ft) and fl.xtf <= 0.0):
        unset.append("xtf (flaps down)")
    if unset:
        raise MissingInputError(
            "flight_envelope: tail centre-of-pressure station(s) "
            + " and ".join(unset)
            + " are 0 / unset. A tail CP at the datum sign-flips the tail arm "
            "and balances silently wrong -- enter the station(s) on the Flight "
            "Envelope page."
        )

    di = design_inputs(project)
    vn: List[VnPoint] = []
    tail: List[TailBalanceLoad] = []
    clamped: List[int] = []
    targets: Optional[List[_Target]] = [] if power_on(project) else None
    case = 0
    for alt in fl.altitudes_ft:
        for config in configs:
            # Flapped (landing/take-off) envelopes are investigated at sea level
            # only (FLTLOADS.BAS line 3000).
            if config.flaps_down and alt > 0:
                continue
            xt = fl.xtf if config.flaps_down else fl.xtc
            corner = _flap_config_points if config.flaps_down else _config_points
            for cg in cg_cases:
                if config.flaps_down:
                    pts, case, cl_cases = corner(config, cg, fl, wr, alt, di, case)
                else:
                    pts, case, cl_cases = _config_points(config, cg, fl, wr, alt, di, case,
                                                         targets)
                vn.extend(pts)
                clamped.extend(cl_cases)
                for p in pts:
                    tail.append(TailBalanceLoad(
                        case=p.case, condition=p.condition, tail_load_lb=p.lt,
                        tail_cp_station=xt, flaps_down=config.flaps_down,
                    ))
    if targets:
        _power_on_twins(project, targets, vn, tail, clamped, fl, wr, case)
    return EnvelopeResult(vn=vn, tail_balance=tail, clamped_cases=sorted(clamped))


class _Target(NamedTuple):
    """What a flaps-up point was asked for: its case, target load factor and
    Mach cap, configuration and CG -- the inputs its power-on twin repeats."""
    case: int
    n: float
    cap: float
    config: AeroCoeffSet
    cg: CgCase


def _power_on_twins(project: Project, targets: List[_Target], vn: List[VnPoint],
                    tail: List[TailBalanceLoad], clamped: List[int],
                    fl: FlightLoadsInput, wr: WingReference, case: int) -> None:
    """Append every flaps-up point's power-on twin (design note 21 §10, #226).

    After the whole power-off matrix, so no power-off case number moves (G10-1).
    Each twin repeats its point's target ``n``, from the point's converged
    speed, with every engine at its P-14 rated thrust along its line (P-17),
    and carries the condition label ``"... -P"`` (P-15): a fixed-speed point
    keeps its speed, a stall-line point stays on the stall line (P-10, as
    clarified in note 21 §10.4)."""
    by_case = {p.case: p for p in vn}
    for t in targets:
        off = by_case[t.case]

        def at(v_eas: float, cg: CgCase = t.cg, alt: float = off.altitude_ft) -> PitchTerms:
            return pitch_terms(rated_thrusts(project, v_eas, alt), cg)

        b = _balance(t.n, off.v_eas_kt, t.cap, t.config, t.cg, fl, wr, off.altitude_ft,
                     thrust=at)
        terms = b.terms if b.terms is not None else at(b.v_eas)
        case += 1
        if b.state is SolveState.CLAMPED:
            clamped.append(case)
        vn.append(VnPoint(
            case=case, condition=power_label(off.condition), config=off.config, cg=off.cg,
            altitude_ft=off.altitude_ft, v_eas_kt=b.v_eas, nz=b.nz, alpha_deg=b.alpha,
            g_corr=b.g, cl=b.cl, m_wf=b.mm, lzw=b.lz, lt=b.lt, dx=b.dx,
            power_state=STATE_ON, thrust_lb=terms.thrust_lb, thrust_fx=terms.fx,
            thrust_fz=terms.fz, thrust_m=terms.moment,
        ))
        tail.append(TailBalanceLoad(
            case=case, condition=power_label(off.condition), tail_load_lb=b.lt,
            tail_cp_station=fl.xtc, flaps_down=False,
        ))


def balance_point(project: Project, *, case: int, condition: str, n: float,
                  v_eas_kt: float, altitude_ft: float, config: str, cg: str,
                  power_on: bool = False) -> VnPoint:
    """One flight point balanced at a stated condition, outside the V-n matrix
    (design note 92 D-92.8): the same balance every matrix point is built by
    (:func:`_balance`, FLTLOADS subroutine 3900), at the load factor ``n``, the
    equivalent airspeed, altitude, configuration and weight/CG case given.

    Refused by name: a configuration or a weight/CG case the project does not
    have. A point the balance would move is refused too -- up the stall line
    where the wing cannot hold the load factor at the stated speed, or down to
    the dive Mach cap where the speed is past it (a clamped solve) -- since a
    stated condition is flown as stated or not at all. ``power_on`` balances with every
    engine at its rated thrust, as a power-on matrix point is (design note 21
    §10).
    """
    fl = project.flight_loads
    if fl is None:
        raise MissingInputError("a flight point needs 'flight_loads' (FLTLOADS inputs)")
    wr = require_wing_reference(project)
    configs = {c.name: c for c in balance_configs(project.aero_coeffs)}
    if config not in configs:
        raise ValueError(f"config: {config!r} is not a configuration of this project "
                         f"(it has: {', '.join(configs) or 'none'})")
    cases = {c.name: c for c in flight_cases(project)}
    if cg not in cases:
        raise ValueError(f"mass_state: {cg!r} is not a flight weight/CG case of this "
                         f"project (it has: {', '.join(cases) or 'none'})")
    cg_case = cases[cg]

    def at(v_eas: float) -> PitchTerms:
        return pitch_terms(rated_thrusts(project, v_eas, altitude_ft), cg_case)

    b = _balance(n, v_eas_kt, design_inputs(project).md, configs[config], cg_case, fl, wr,
                 altitude_ft, thrust=at if power_on else None)
    held = f"{format_value(n, 'g')} g at {format_value(v_eas_kt, 'kt')} KEAS"
    if b.state is SolveState.CLAMPED or b.v_eas < v_eas_kt * (1.0 - 1e-9):
        # The dive Mach number caps the true airspeed: the balance pinned the
        # point there (a matrix corner records it as clamped, decision D-30).
        raise ValueError(
            f"v_eas_kt: {held} is past the design dive Mach number at "
            f"{format_value(altitude_ft, 'ft')} ft; the cap is "
            f"{format_value(b.v_eas, 'kt')} KEAS there")
    if not math.isclose(b.v_eas, v_eas_kt, rel_tol=1e-9):
        raise ValueError(
            f"v_eas_kt: the wing cannot hold {held} in configuration {config!r} at "
            f"{cg!r}; the stall line puts that load factor at "
            f"{format_value(b.v_eas, 'kt')} KEAS")
    point = VnPoint(
        case=case, condition=condition, config=config, cg=cg, altitude_ft=altitude_ft,
        v_eas_kt=b.v_eas, nz=b.nz, alpha_deg=b.alpha, g_corr=b.g, cl=b.cl,
        m_wf=b.mm, lzw=b.lz, lt=b.lt, dx=b.dx)
    if power_on:
        terms = b.terms if b.terms is not None else at(b.v_eas)
        point = replace(point, power_state=STATE_ON, thrust_lb=terms.thrust_lb,
                        thrust_fx=terms.fx, thrust_fz=terms.fz, thrust_m=terms.moment)
    return point


# --------------------------------------------------------------------------- #
# Trim sweep -- balancing tail load vs CG station (Step G5, GUI plot support)
# --------------------------------------------------------------------------- #
@dataclass
class TrimCurve:
    """Balancing tail load LT vs CG station for one BAL (1-g trim) condition.

    ``lt_lb`` is the **LIMIT** balancing tail load (the safety factor is
    stated and applied nowhere). One entry per station in
    ``xcg_in``; ``nz``/``v_eas_kt`` are the converged load factor and EAS at each.
    """
    condition: str
    xcg_in: List[float]
    lt_lb: List[float]
    nz: List[float]
    v_eas_kt: List[float]


def trim_sweep(project: Project, *, weight_lb: float, zcg: float,
               xcg_stations: List[float], altitude_ft: float = 0.0) -> List[TrimCurve]:
    """Balancing tail load LT vs CG station for the BAL (1-g trim) conditions.

    Re-runs the FLTLOADS balance (:func:`_balance`, subroutine 3900) at each CG
    station in ``xcg_stations`` -- holding weight, waterline ``zcg`` and every other
    flight-loads / speeds input fixed -- for the three balanced trim conditions
    (BAL A at VA, BAL C at VC, BAL D at VD, all at ``n = 1``). Pure calc: it adds no
    load equations, only sweeps the existing balance across CG, so the returned
    ``lt_lb`` at a station that coincides with a project CG case reproduces that
    case's :func:`build_envelope` BAL load exactly (the Step G5 trim plot's
    traceability guarantee). Uses the cruise (flaps-up) coefficient set, including
    the Step G4 fuselage-moment increment when enabled. LIMIT output.
    """
    fl = project.flight_loads
    if fl is None:
        raise MissingInputError("trim_sweep needs 'flight_loads' inputs")
    wr = require_wing_reference(project)
    if project.speeds is None:
        raise MissingInputError("trim_sweep needs 'speeds' (STRSPEED) for the design speeds")
    cruise = next((c for c in balance_configs(project.aero_coeffs) if not c.flaps_down), None)
    if cruise is None:
        raise MissingInputError("trim_sweep needs a flaps-up (cruise) aero coefficient set")
    di = design_inputs(project)
    specs = (("BAL A", di.va, di.mc), ("BAL C", di.vc, di.mc), ("BAL D", di.vd, di.md))
    curves: List[TrimCurve] = []
    for cond, v, cap in specs:
        xs: List[float] = []
        lts: List[float] = []
        nzs: List[float] = []
        vs: List[float] = []
        for x in xcg_stations:
            cg = CgCase(name="sweep", weight_lb=weight_lb, xcg=x, zcg=zcg)
            b = _balance(1.0, v, cap, cruise, cg, fl, wr, altitude_ft)
            xs.append(x)
            lts.append(b.lt)
            nzs.append(b.nz)
            vs.append(b.v_eas)
        curves.append(TrimCurve(condition=cond, xcg_in=xs, lt_lb=lts, nz=nzs, v_eas_kt=vs))
    return curves


def _point_conditions(env: EnvelopeResult, concept: bool) -> List[ConditionResult]:
    """Render each V-n point as a reportable :class:`ConditionResult`."""
    note = ("Concept mode -- unverified extrapolation past the FAR23 band; the "
            "envelope uses the user load factors." if concept else "")
    out: List[ConditionResult] = []
    for p in env.vn:
        # The title is a key: report.oracle_sections._split_case parses it into the envelope's block.
        out.append(ConditionResult(
            title=f"{p.config} {p.cg} @ {p.altitude_ft:.0f} ft, case {p.case}: {p.condition}",  # note 65 exempt: a key
            far_reference=_FAR,
            load_type=load_types.flight_point(p.condition),
            values=[
                LoadValue("V (EAS)", p.v_eas_kt, "kt(EAS)", key="v_eas"),
                LoadValue("Load factor NZ", p.nz, key="load_factor_nz"),
                LoadValue("Angle of attack", p.alpha_deg, "deg", key="angle_of_attack"),
                LoadValue("Compressibility G", p.g_corr, key="compressibility_g"),
                LoadValue("Wing CL", p.cl, key="wing_cl"),
                LoadValue("Pitching moment M(W+F)", p.m_wf, "lb-in", key="pitching_moment_m_w_f"),
                LoadValue("Lift less tail LZW", p.lzw, "lb", key="lift_less_tail_lzw"),
                LoadValue("Balancing tail load LT", p.lt, "lb", key="balancing_tail_load_lt"),
                LoadValue("Drag DX", p.dx, "lb", key="drag_dx"),
            ] + ([LoadValue("Thrust T", p.thrust_lb, "lb", key="thrust_t")]
                 if p.power_state == STATE_ON else []),
            note=note,
        ))
    return out


MODULE_NAME = "flight_envelope"


def run(project: Project) -> ModuleResult:
    """Run FLTLOADS against a :class:`Project`'s flight-loads + speeds inputs."""
    env = build_envelope(project)
    return ModuleResult(module=MODULE_NAME,
                        conditions=_point_conditions(env, project.is_concept))


register(MODULE_NAME, run)

# --------------------------------------------------------------------------- #
# Public surface (M4-12b). Names not listed here are module-private: an
# underscore-free name outside this list is still not an import contract, and
# ``app/`` must import nothing underscored from ``sloads``.
# --------------------------------------------------------------------------- #
__all__ = [
    "MODULE_NAME",
    "TrimCurve",
    "balance_point",
    "build_envelope",
    "density_ratio",
    "design_inputs",
    "run",
    "trim_sweep",
]

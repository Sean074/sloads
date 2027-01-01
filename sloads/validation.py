"""Input-consistency validation -- pure, unit-testable predicates over a Project.

A companion to :mod:`sloads.applicability`: where that module reports whether an
airplane exceeds the FAR 23 *applicability* band, this one reports whether the
definition inputs are self-consistent. Both are pure (no Streamlit, no file
access); the definition pages surface the returned warnings as ``st.warning``.

The checks are deliberately conservative -- each yields a warning only on a clear
inconsistency and is silent on well-formed input (in particular, it yields no
warnings on the Appendix-A GA fixture). Each :class:`ConsistencyWarning` carries a
``page`` tag so a view renders only the subset it owns (see
``consistency_warnings`` below and ``GUI_design.md`` §8.3).

A warning that names an engine names it through
:func:`sloads.modules.engine.engine_name` -- ``engine 1``, numbered from 1 as
the engine-loads section and the case labels number it (#367).

Checks (14 CFR / Reference-1 context in each predicate):
- ``taper_gt_1``          -- taper ratio (tip/root chord) above 1 (WINGGEOM/TAU).
- ``nonpositive_area``    -- a wing/reference area that is zero or negative.
- ``le_te_ordering``      -- a surface whose leading edge is not forward of its
                             trailing edge, or edge polylines not ordered inboard->out.
- ``area_mismatch``       -- Configuration & Layout wing area disagreeing with the
                             WINGGEOM planform area by more than a tolerance.
- ``cg_outside_envelope`` -- the WTONECG centre of gravity outside the WTENV
                             structural CG envelope (14 CFR 23.23; Reference 1 Ch 3).
                             Silent when the rows together weigh more than MTOW:
                             that sum is no loading of the airplane (#111).
- ``fuel_tank_invalid`` / ``fuel_tank_assumed`` / ``fuel_tank_no_capacity`` /
  ``fuel_tanks_overlap`` / ``fuel_tank_moves_row`` / ``fuel_without_tank``
                          -- the fuel tanks and the rows that name them (design
                             note 86). See ``_check_fuel_tanks``.
- ``cg_case_without_weight`` -- a weight/CG case stating no weight, which every
                             balance divides by (the flight envelope refuses to
                             run while one is present). See
                             ``_check_cg_cases_have_weight``.
- ``landing_section_moment_mismatch`` -- the wing's landing section data and the
                             flaps-down coefficient set describe different pitching
                             moments (design note 89 D-89.9). See
                             ``_check_landing_section_moment``.
- ``landing_section_drag_mismatch`` -- the same two descriptions state different
                             flap drags (#495). See ``_check_landing_section_drag``.
- ``tail_cp_station_unset`` -- a FLIGHT case present with the tail
                             centre-of-pressure station (``xtc``/``xtf``) at its
                             load-bearing 0.0 default: a tail CP at the datum
                             sign-flips the tail arm and balances silently wrong
                             (C210-21). See ``_check_tail_cp_stations``;
                             ``flight_envelope.build_envelope`` refuses it by name.
- ``mass_item_outside_body`` -- a fuselage-carried weight item whose station lies
                             ahead of the fuselage outline's nose or behind its
                             tail (decision D-27, 2026-08-17): the three-view's
                             claim that the mass sits inside the body, made
                             structural. Fore/aft extent only -- wheels hang
                             below the belly and the three-section outline has
                             no height at a pointed nose, so ``y``/``z`` are
                             the sketch's to show, not this check's to refuse.
- ``operational_target_infeasible`` -- an operational placard target (VNE/VNO/VMO/
                             MMO/VFE) the chosen design speeds cannot achieve (M2-10;
                             14 CFR 23.1505/23.335(b)(4)). Advisory; no load changes.
- ``safety_factor_out_of_range`` -- a per-case ``safety_factor`` that is not a
                             positive number (design note 90 Q3; the factor
                             is the case's load type's).
                             Advisory companion to ``io._safety_factor``'s
                             read-time coercion (M4-14).
- ``safety_factor_override_unknown_load_type`` / ``safety_factor_override_without_basis`` /
  ``safety_factor_override_out_of_range`` / ``safety_factor_below_regulation`` /
  ``safety_factor_below_limit``
                          -- the load type table's override layer (design note
                             90 D-90.4; 14 CFR 23.303). Every row is
                             user-editable, so an override must name a load type,
                             state a basis, and -- when it sits below the value the
                             regulation derives, or below 1.0 -- say so.
                             See ``_check_safety_factor_overrides``.
- ``aero_clmax_unreachable`` / ``aero_lift_slope_sign`` / ``aero_drag_negative`` /
  ``aero_drag_polar_shape`` / ``aero_clmax_neg_sign`` / ``aero_flap_neg_stall_unset``
                          -- coefficient-entry checks on the airplane-less-tail
                             polynomials (M4-5; Ref 1 Ch 7/Ch 8). See
                             ``_check_aero_coefficients``.
- ``flap_slipstream_skipped`` -- the FAR 23.457(b) slipstream band geometry
                             entered on the Flap Loads page with no engine record
                             to drive the term, so the slipstream case is skipped
                             and the flap is sized on the gust-combined load alone
                             (#83; Ref 1 Ch 17). See ``_check_flap_slipstream``.
- ``windmill_drag_cd_range`` -- an entered windmilling disc drag coefficient
                             that is not positive (refused by name in the
                             one-engine-out cases, ``one_engine_out.entered_windmill_cd``)
                             or above the Glauert bound the manual says it
                             cannot exceed (delivered as entered). See
                             ``_check_windmill_drag_cd`` (#343).
- ``windmill_drag_bound`` -- a turboprop's one-engine-out cases carry the
                             Glauert windmill bound (no ``windmill_drag_cd``),
                             stated with its drag power against the engine's
                             rating at the 23.367(a)(1) case (design note 74
                             Q1 (a), review A-3). See ``_check_windmill_drag_bound``.
- ``entered_inertia_ignored`` / ``inertia_rod_fallback`` -- an entered yaw inertia the
                             distributed basis does not read, and a FLIGHT case that
                             takes the rod estimate because its loading cannot be
                             derived (design note 86 D-86.9, Q4). See
                             ``_check_inertia_basis`` (#487).
- ``flap_ng_fallback``    -- the flaps-extended gust load factor fell back to 0
                             (blank ``gust_load_factor`` and no envelope answer),
                             so the 23.345 gust at VF condition is not critical;
                             the reason named, the same sentence the flap result
                             states (``flap.ng_fallback_reason``). See
                             ``_check_flap_ng_fallback`` (#361).
- ``zero_never_a_value``   -- a field holds a zero that is never a value of it (a
                             tail area, a tyre diameter): the field named, on the
                             page that edits it. The delivery refuses on the same
                             sentence (``field_registry.zero_refusals``, design
                             note 93).
- ``input_not_entered``    -- an optional section the project lacks (no tail
                             section: no tail case is delivered) or a wing table
                             that holds no point (no twist): what the delivery
                             then is, on the page that enters it (#538). The
                             deck header and the case index say the same.
- ``chosen_value_replaced`` -- an entered design speed or load factor that is not
                             the one used: below its regulatory minimum and raised
                             to it, or a VA above VC. The field and both numbers
                             named (``structural_speeds.replaced_entries``, #477).
- ``gross_ge_max_landing`` / ``landing_light_le_max`` / ``landing_cg_ordering`` /
  ``landing_cg_below_axle`` / ``landing_cg_names`` -- the LANDLOAD weight/CG
                             hierarchy (M4-17d; 14 CFR 23.473-23.499). See
                             ``_check_landing_hierarchy``.

Two public helpers here are *not* checks and are consumed by ``app/``:
``wtenv_cg_limits`` (the weight-agnostic structural CG hull) and
``wtenv_fwd_cg_limit_at_weight`` (the forward limit interpolated at one weight).
:func:`landing_reaction_warnings` is a **post-compute** sanity pass over a solved
LANDLOAD reaction table -- deliberately outside :func:`consistency_warnings`,
which must stay input-only so no definition page pays for a gear solve.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Dict, List, Optional

from . import cg_cases, mass_distribution
from .constants import ULTIMATE_FACTOR
from .cross_check import CROSS_CHECK_REL, cross_check_disagrees
from .fuel_tanks import placed_rows, rows_in, tank_faults, untanked_fuel, usable, weight_rows
from .fuselage_panel import fuselage_strips
from .models import (
    GROUND_CASE_ROLE_ORDER,
    REFUSALS,
    AeroCoeffSet,
    AeroSurfaceInput,
    AnalysisKind,
    GearCarrier,
    MassComponent,
    MassItemKind,
    MissingInputError,
    Project,
    same_name,
)
from .modules.wing_geometry import interp_x
from .picks import extreme
from .units import Quantity, UnitText, format_value, unit_text

if TYPE_CHECKING:  # pragma: no cover - typing only
    from .models import GearReactionCase

# Pages that render consistency warnings (the ``page`` tag on each warning).
#
# Every value here is a **page key the GUI carries** -- ``workflow.gui_pages()``
# is the nav SSOT, so a tag naming anything else names a page no GUI has. Two did
# until #82: ``weight_cg_inertia`` (the weights page has been ``weight_mass``
# since Step G3) and ``wing_geometry`` (merged into ``configuration_layout`` at
# Step G1). They survived because two views in the retired ``app/`` compared
# against the old strings by hand, so 19 checks -- 14 of them the weights ones,
# the largest group in this module -- were reachable only through a hardcoded
# literal, and were dark everywhere else. ``tests/test_validation.py`` asserts
# the whole set against ``workflow.gui_pages()``.
#
# The set was step keys alone until #270, when ``export_report`` retired with the
# front-end that carried it (note 57, D-57.6). Its five checks are all statements
# about what the *deliverable* carries, so they re-point at the page that writes
# the deliverable -- the Report page, which is a page and not a step.
PAGE_CONFIGURATION = "configuration_layout"
PAGE_STRUCTURAL_SPEEDS = "structural_speeds"
PAGE_WEIGHT_CG = "weight_mass"
PAGE_REPORT = "report"
PAGE_LANDING = "landing_loads"
PAGE_AERO_COEFFS = "aero_coefficients"
PAGE_FLAP = "flap_loads"
PAGE_FLIGHT = "flight_envelope"
PAGE_ENGINE = "engine_mount"
PAGE_TAIL = "tail_loads"
PAGE_ONE_ENGINE_OUT = "one_engine_out"

# The three canonical LANDLOAD loadings, in the order LANDLOAD consumes them (UG
# fig 18.2). Since decision G-3a the *contract* is ``CgCase.role``, not the name --
# these survive as the display names the GUI seeds a new project with and as the
# source the v46 migration reads a legacy file's roles from.
LANDING_CG_NAMES = ("aft max landing", "fwd max landing", "fwd light")

@dataclass(frozen=True)
class ConsistencyWarning:
    """One input-consistency finding.

    ``code`` is a stable slug (for tests); ``message`` is the human-readable
    ``st.warning`` text, a :class:`~sloads.units.UnitText` so its lengths,
    weights, forces and areas print in the unit system of the page that shows
    it (#339) -- render it with ``message.render(system)``; ``page`` is the
    **workflow step key** of the page that should render it -- a key from
    ``sloads.workflow.STEPS``, nothing else, so the page set and the finding
    resolve against the same nav SSOT (#82).
    """
    code: str
    message: UnitText
    page: str


def _in(value: float) -> Quantity:
    """A length or station, in (mm in SI)."""
    return Quantity(value, "in")


def _lb(value: float, apart: str = "") -> Quantity:
    """A weight, lb (kg in SI); ``apart`` names a print-apart group (#243)."""
    return Quantity(value, "lb", "mass", apart)


def _lbf(value: float) -> Quantity:
    """A force, lb (N in SI)."""
    return Quantity(value, "lb")


def _sqft(value: float) -> Quantity:
    """An area, ft^2 (m^2 in SI)."""
    return Quantity(value, "ft^2")


def _wing_geometry_area_sqft(project: Project) -> Optional[float]:
    """WINGGEOM planform total area (ft^2) for the 'wing' surface, or None."""
    from .derived_geometry import planform_area_sqft
    try:
        return planform_area_sqft(project, "wing")
    # refusal: a half-entered planform has nothing to compare; WINGGEOM names it
    except ValueError:
        # Half-entered planform: nothing to compare, not a warning. Narrowed
        # with #71 -- the refusal is a named `ValueError` at every sweep now.
        return None


def _check_taper(project: Project) -> List[ConsistencyWarning]:
    out: List[ConsistencyWarning] = []
    if project.aero is not None:
        for s in project.aero.surfaces:
            if s.taper_ratio and s.taper_ratio > 1.0:
                out.append(ConsistencyWarning(
                    "taper_gt_1",
                    unit_text(f"Aero surface '{s.name}' taper ratio {format_value(s.taper_ratio)} is "
                    "greater than 1 (tip chord exceeds root chord)."),
                    PAGE_CONFIGURATION))
    return out


def _check_area(project: Project) -> List[ConsistencyWarning]:
    out: List[ConsistencyWarning] = []
    geo_area = _wing_geometry_area_sqft(project)
    if geo_area is not None and geo_area <= 0.0:
        out.append(ConsistencyWarning(
            "nonpositive_area",
            unit_text("WINGGEOM planform area is zero or negative -- check the wing "
            "leading-/trailing-edge points."),
            PAGE_CONFIGURATION))
    return out


def _check_le_te_ordering(project: Project) -> List[ConsistencyWarning]:
    out: List[ConsistencyWarning] = []
    if project.geometry is None:
        return out
    for surf in project.geometry.surfaces:
        le = surf.leading_edge
        te = surf.trailing_edge
        if not le or not te or len(le) != len(te):
            continue
        # The leading edge must be forward of (lower fuselage station X than) the
        # trailing edge at each matching butt line (WINGGEOM edge polylines).
        bad_chord = any(lx >= tx for (lx, _ly), (tx, _ty) in zip(le, te))
        # Edge points are prompted inboard -> outboard (increasing |Y|).
        ys = [y for _x, y in le]
        bad_order = any(b < a for a, b in zip([abs(v) for v in ys], [abs(v) for v in ys][1:]))
        if bad_chord:
            out.append(ConsistencyWarning(
                "le_te_ordering",
                unit_text(f"Surface '{surf.name}': a leading-edge station is not forward of "
                "the trailing edge (LE fuselage station X must be less than TE)."),
                PAGE_CONFIGURATION))
        if bad_order:
            out.append(ConsistencyWarning(
                "le_te_ordering",
                unit_text(f"Surface '{surf.name}': edge points are not ordered inboard→outboard "
                "(butt line |Y| should increase)."),
                PAGE_CONFIGURATION))
    return out


def _wtenv_stations(project: Project) -> Optional[Dict[str, float]]:
    """``{label: value}`` from a successful WTENV run, or None when it cannot run.

    Shared by :func:`wtenv_cg_limits` and :func:`wtenv_fwd_cg_limit_at_weight`; the
    guards and the swallowed-exception set are the originals from ``wtenv_cg_limits``.
    """
    if project.weight is None or project.weight.envelope is None:
        return None
    if project.geometry is None or project.geometry.by_name("wing") is None:
        return None
    from .modules.weight_envelope import envelope as compute_envelope
    try:
        results = compute_envelope(project, project.weight.envelope)
    # refusal: WTENV refuses; its own page names why
    except (ValueError, ZeroDivisionError, KeyError):
        return None
    return {v.label: v.value for r in results for v in r.values}


def wtenv_cg_limits(project: Project) -> Optional["tuple[float, float]"]:
    """(forward-most, aft-most) structural CG station (in) from WTENV, or None.

    Needs the WTENV envelope slice and the wing geometry it reads XLEMAC/MAC from;
    returns None (check skipped) when either is absent or the calc cannot run.

    This is the weight-agnostic **outer hull** -- the forward station is the
    forward-most reached at *any* weight (``min`` of the gross and regardless
    stations), which is what an envelope-containment check wants. For the forward
    limit *at a given weight* (what a landing case wants) use
    :func:`wtenv_fwd_cg_limit_at_weight`.

    Public (M2R-5): also seeds the Landing Loads CG-case editor and the Weight/CG
    grid overlay, so it is imported by ``app/`` -- hence a public name (M4-12: ``app/``
    must not import ``sloads`` underscore symbols).
    """
    limits = _wtenv_stations(project)
    if limits is None:
        return None
    fwd_candidates = [limits[k] for k in ("Forward gross station", "Forward regardless station")
                      if k in limits]
    aft = limits.get("Aft gross station")
    if not fwd_candidates or aft is None:
        return None
    return min(fwd_candidates), aft


def wtenv_fwd_cg_limit_line(project: Project) -> Optional[Callable[[float], Optional[float]]]:
    """The WTENV forward-limit line as **one callable**, ``weight_lb -> station``.

    :func:`wtenv_fwd_cg_limit_at_weight` reads WTENV once per call; a search
    that asks the limit at thousands of weights (``cg_cases.seed_flight_cases``'
    zero-fuel and full-fuel seeds, design note 63 D-63.5) resolves the line
    here once and evaluates it. Same anchors, same clamp, same ``None`` cases;
    the callable returns ``None`` for a non-positive weight.
    """
    limits = _wtenv_stations(project)
    if limits is None:
        return None
    fwd_s = limits.get("Forward gross station")
    reg_s = limits.get("Forward regardless station")
    if fwd_s is None or reg_s is None:
        return None
    env = project.weight.envelope if project.weight is not None else None
    if env is None:  # _wtenv_stations has already returned None in this case
        return None
    w_gross, w_reg = env.gross_weight, env.fwd_regardless_weight
    if not w_gross or not w_reg or w_gross <= 0 or w_reg <= 0:
        return None
    if w_gross == w_reg:
        return lambda w: fwd_s if w > 0 else None
    # Anchor by weight, not by name, so a swapped envelope clamps instead of running away.
    (w_lo, s_lo), (w_hi, s_hi) = (
        ((w_reg, reg_s), (w_gross, fwd_s)) if w_reg < w_gross
        else ((w_gross, fwd_s), (w_reg, reg_s)))

    def at(weight_lb: float) -> Optional[float]:
        if weight_lb <= 0:
            return None
        if weight_lb <= w_lo:
            return s_lo
        if weight_lb >= w_hi:
            return s_hi
        return s_lo + (weight_lb - w_lo) / (w_hi - w_lo) * (s_hi - s_lo)
    return at


def wtenv_fwd_cg_limit_at_weight(project: Project, weight_lb: float) -> Optional[float]:
    """The WTENV **forward** structural CG limit (fuselage station, in) at ``weight_lb``.

    WTENV's forward limit is a two-point line in the weight/CG envelope (Ref 1 Ch 3;
    14 CFR 23.23): the *forward-regardless* station applies at
    ``envelope.fwd_regardless_weight`` and the *forward-gross* station at
    ``envelope.gross_weight``, with the limit linear in weight between them. The
    manual reads it **at the landing weight** -- Appendix A p230 pairs the 3230 lb
    max landing weight with 76.12 in, between 72.643 in @ 2800 lb and 77.490 in @
    3400 lb. (``wtenv_cg_limits`` returns the weight-agnostic hull, 72.643 in, which
    is the right answer for a containment check and the wrong one for a landing
    case -- pairing it with the max landing weight was the M4-17c seed defect.)

    **Clamped, never extrapolated**: at or below the lighter anchor the lighter
    anchor's station is returned, at or above the heavier anchor the heavier one's,
    so a mis-entered envelope cannot run the limit off the end of the line.

    Returns ``None`` -- and the caller must then leave the cell blank rather than
    fabricate a station (M4-17c) -- when ``weight_lb <= 0``, when the envelope or
    wing geometry is absent, when WTENV cannot run, or when either anchor weight or
    station is missing.

    Public (M4-17c): the Landing Loads CG-case seed imports it, and ``app/`` must not
    import ``sloads`` underscore symbols (M4-12).
    """
    line = wtenv_fwd_cg_limit_line(project)
    return line(weight_lb) if line is not None else None


def _check_cg_envelope(project: Project) -> List[ConsistencyWarning]:
    if project.weight is None or not project.weight.items:
        return []
    limits = wtenv_cg_limits(project)
    if limits is None:
        return []
    fwd, aft = limits
    from .modules.weight_onecg import weights_and_inertia
    try:
        result = weights_and_inertia(weight_rows(project))
    # refusal: WTONECG refuses; its own page names why
    except (ValueError, ZeroDivisionError):
        return []
    xbar = next((v.value for v in result.values if v.key == "xbar_fus_station"), None)
    if xbar is None:
        return []
    # Every row aboard is a loading only when it weighs no more than the airplane may
    # (note 70): the Baron's rows sum to 6,540 lb on a 5,500 lb airplane.
    mtow = cg_cases.max_takeoff_weight(project, required=False)
    aboard = math.fsum(it.weight_lb for it in project.weight.items)
    if mtow and aboard > mtow + mass_distribution.echo_weight_tolerance(mtow):
        return []
    if xbar < fwd - 1e-6 or xbar > aft + 1e-6:
        return [ConsistencyWarning(
            "cg_outside_envelope",
            unit_text("Loading CG at station ", _in(xbar), " is outside the WTENV structural "
                      "CG envelope (", _in(fwd), " – ", _in(aft), "). Adjust the loading or the "
                      "envelope limits (14 CFR 23.23)."),
            PAGE_WEIGHT_CG)]
    return []


def _check_cg_cases_have_weight(project: Project) -> List[ConsistencyWarning]:
    """A weight/CG case that states no weight is not a case yet.

    Every balance divides by the case weight, so a zero-weight case does not
    produce a light airplane -- it stops the flight envelope (and SELECT with it)
    with a division by zero, which the GUI reported as "cannot run yet" on a page
    that had been working a moment earlier. A row counter creates such a case the
    instant it is added, so the state is reachable in one click and is *saved*.
    Warned here, before anything runs; ``flight_envelope.build_envelope`` refuses
    it by name when it does.
    """
    if project.weight is None or not project.weight.cg_cases:
        return []
    blank = [c.name or f"case {i + 1}"
             for i, c in enumerate(project.weight.cg_cases) if c.weight_lb <= 0.0]
    if not blank:
        return []
    named = ", ".join(f"`{n}`" for n in blank)
    return [ConsistencyWarning(
        "cg_case_without_weight",
        unit_text(f"Weight/CG case(s) {named} carry no weight. Every balance divides by the "
        "case weight, so the Flight Envelope and SELECT refuse to run at all while "
        "one is present — enter the weight and CG, or remove the case."),
        PAGE_WEIGHT_CG)]


def _check_tail_cp_stations(project: Project) -> List[ConsistencyWarning]:
    """A tail centre-of-pressure station left at the 0.0 default (C210-21).

    ``xtc``/``xtf`` feed the tail arm ``xt - xcg`` directly
    (``flight_envelope`` reads whichever the config's flap state selects), so a
    zero station is load-bearing: it puts the tail CP at the datum -- tens of
    inches *ahead* of the CG on any real airplane -- sign-flips the arm, and
    the balance runs clean and plausible-looking. Warned here for the field
    each config in play will actually read; ``flight_envelope.build_envelope``
    refuses it by name when it runs (the ``cg_case_without_weight`` pattern).
    """
    fl = project.flight_loads
    if fl is None or not cg_cases.flight_cases(project):
        return []
    from .modules.flight_envelope import balance_configs
    try:
        configs = balance_configs(project.aero_coeffs)
    except MissingInputError:
        # A set with no stall CL is its own refusal (#81) -- this check stays
        # silent rather than guessing which configs would have been in play.
        return []
    unset = []
    if any(not c.flaps_down for c in configs) and fl.xtc <= 0.0:
        unset.append("`xtc` (flaps up)")
    if (any(c.flaps_down for c in configs)
            and any(alt <= 0.0 for alt in fl.altitudes_ft) and fl.xtf <= 0.0):
        unset.append("`xtf` (flaps down)")
    if not unset:
        return []
    return [ConsistencyWarning(
        "tail_cp_station_unset",
        unit_text("Tail centre-of-pressure station(s) " + " and ".join(unset)
        + " are 0 / unset. A tail CP at the datum sign-flips the tail arm, so "
        "the balance would run clean and silently wrong — the Flight Envelope "
        "refuses to run while one is unset. Enter the fuselage station of the "
        "horizontal-tail centre of pressure."),
        PAGE_FLIGHT)]


#: The mean error of DATCOM's flap pitching-moment method, in wing CM about the quarter
#: chord ([AFWAL-TR-83-3048] p. 6.1.5.1-1): two honest descriptions of one flap can
#: differ by this much, so a larger difference is an entry to check.
FLAP_MOMENT_CM_BAND = 0.053


def _alpha_at_cl(cfg: AeroCoeffSet, cl: float) -> Optional[float]:
    """Angle of attack (deg) where ``cfg``'s lift curve reaches ``cl``; ``None`` if it does not."""
    from .aero_curves import lift_cl

    lo, hi = -40.0, 40.0
    if not lift_cl(cfg, lo) <= cl <= lift_cl(cfg, hi):
        return None
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if lift_cl(cfg, mid) < cl else (lo, mid)
    return 0.5 * (lo + hi)


def _check_landing_section_moment(project: Project) -> List[ConsistencyWarning]:
    """D-89.9: the landing section data against the flaps-down coefficient set.

    Both describe one wing. What the airplane-less-tail moment keeps after the wing's
    own is the fuselage's, which a flap does not change: Appendix A prints one line for
    both configurations (pp. 177-178). So at one CL the flaps-up and flaps-down
    remainders agree, and a difference beyond :data:`FLAP_MOMENT_CM_BAND` would be
    lumped on the fuselage of every flaps-down case as a moment nothing applies.
    """
    sets, aero_in, geometry = project.aero_coeffs, project.aero, project.geometry
    if (sets is None or sets.cruise is None or sets.flaps_down is None
            or aero_in is None or geometry is None):
        return []
    surface = project.wing_mass.surface if project.wing_mass is not None else "wing"
    aero, geom = aero_in.by_name(surface), geometry.by_name(surface)
    if aero is None or geom is None or aero.flaps_down is None:
        return []
    from .aero_curves import moment_cm
    from .constants import dynamic_pressure_psf
    from .derived_geometry import require_wing_reference, wing_plane
    from .modules.airloads import air_load_distribution, flaps_down_aero

    try:
        landing, ref = flaps_down_aero(aero), require_wing_reference(project)
        plane = wing_plane(project, surface)

        def remainder(cfg: AeroCoeffSet, row: AeroSurfaceInput, cl: float) -> Optional[float]:
            alpha = _alpha_at_cl(cfg, cl)
            if alpha is None:
                return None
            air = air_load_distribution(geom, row, cl, 100.0, *plane)
            wing = 2.0 * math.fsum(
                s.myy_free + (s.z - ref.zw) * s.fx - (s.x - ref.xw) * s.fz for s in air.stations)
            return moment_cm(cfg, alpha) - wing / (dynamic_pressure_psf(100.0) * ref.s_sqft * ref.mac)

        worst = (0.0, 0.0)
        for cl in (0.0, 0.5, 1.0):
            up, down = remainder(sets.cruise, aero, cl), remainder(sets.flaps_down, landing, cl)
            if up is not None and down is not None and abs(down - up) > abs(worst[0]):
                worst = (down - up, cl)
    except REFUSALS:
        return []      # the analysis refuses the input itself, by name
    if abs(worst[0]) <= FLAP_MOMENT_CM_BAND:
        return []
    return [ConsistencyWarning(
        "landing_section_moment_mismatch",
        unit_text(
            f"The wing's landing section data and the {sets.flaps_down.name} coefficient set "
            f"disagree on the pitching moment by CM {format_value(worst[0], signed=True)} at "
            f"CL {format_value(worst[1])}, more than {format_value(FLAP_MOMENT_CM_BAND)}, the "
            "mean error of DATCOM's flap moment method. The difference would act on the "
            "fuselage of every flaps-down case. Check the landing section cm and twist "
            "against M0 and M1 of the set."),
        PAGE_AERO_COEFFS)]


#: The share of the flap's induced drag two descriptions of one flap may differ by.
#: The check exists to find a coefficient set built without that drag, which differs
#: by all of it; ``ga6_normal``'s two descriptions, both Reference 1's, differ by 11 %.
FLAP_INDUCED_DRAG_SHARE = 0.5


def _check_landing_section_drag(project: Project) -> List[ConsistencyWarning]:
    """#495: the flap's drag in the landing section data against the flaps-down set's.

    The drag the airplane-less-tail polar keeps after the wing's own is the body's,
    which a flap does not change, so at one CL the flaps-up and flaps-down remainders
    agree. The wing's flap drag is its profile drag and the induced drag of the span
    load its twist adds (AIRLOADS' ``cl*ai/57.3``); a set that holds only the first
    leaves the balance and the wing strips of every flaps-down case with different
    drags. The band is :data:`FLAP_INDUCED_DRAG_SHARE` of the induced part.
    """
    sets, aero_in, geometry = project.aero_coeffs, project.aero, project.geometry
    if (sets is None or sets.cruise is None or sets.flaps_down is None
            or aero_in is None or geometry is None):
        return []
    surface = project.wing_mass.surface if project.wing_mass is not None else "wing"
    aero, geom = aero_in.by_name(surface), geometry.by_name(surface)
    if aero is None or geom is None or aero.flaps_down is None:
        return []
    from dataclasses import replace

    from .aero_curves import drag_cd
    from .constants import DEG_PER_RAD, dynamic_pressure_psf
    from .derived_geometry import require_wing_reference, wing_plane
    from .modules.airloads import air_load_distribution, flaps_down_aero, schrenk_distribution

    try:
        landing, ref = flaps_down_aero(aero), require_wing_reference(project)
        plane = wing_plane(project, surface)

        def wing_cd(row: AeroSurfaceInput, cl: float) -> float:
            # The strips' forces are in airplane axes: turned back by the wing's
            # angle to the waterline, the fore-and-aft part is the drag.
            table = schrenk_distribution(geom, row)
            angle = (cl / table.m_wing - table.awo) / DEG_PER_RAD
            air = air_load_distribution(geom, row, cl, 100.0, *plane)
            drag = 2.0 * math.fsum(s.fx * math.cos(angle) + s.fz * math.sin(angle)
                                   for s in air.stations)
            return drag / (dynamic_pressure_psf(100.0) * ref.s_sqft)

        clean_profile = replace(landing, profile_drag=aero.profile_drag)
        worst = (0.0, 0.0, 0.0)
        for cl in (0.0, 0.5, 1.0):
            clean = wing_cd(aero, cl)
            induced = wing_cd(clean_profile, cl) - clean
            apart = ((drag_cd(sets.flaps_down, cl) - wing_cd(landing, cl))
                     - (drag_cd(sets.cruise, cl) - clean))
            if induced > 0.0 and abs(apart) / induced > abs(worst[0]) / (worst[2] or 1.0):
                worst = (apart, cl, induced)
    except REFUSALS:
        return []      # the analysis refuses the input itself, by name
    band = FLAP_INDUCED_DRAG_SHARE * worst[2]
    if abs(worst[0]) <= band:
        return []
    return [ConsistencyWarning(
        "landing_section_drag_mismatch",
        unit_text(
            f"The wing's landing section data and the {sets.flaps_down.name} coefficient set "
            f"disagree on the flap's drag by CD {format_value(worst[0], signed=True)} at "
            f"CL {format_value(worst[1])}, more than {format_value(band)}, half the induced "
            "drag of the span load the flap adds. A set built without that induced drag "
            "differs by all of it. The difference is a fore-and-aft force the balance and "
            "the wing strips of every flaps-down case disagree on. Check D0 to D4 of the "
            "set against the landing profile drag and twist."),
        PAGE_AERO_COEFFS)]


def _check_mass_items_in_body(project: Project) -> List[ConsistencyWarning]:
    """D-27: every ``fuselage``-carried item sits within the outline's fore/aft
    extent. Wing/tail-carried items sit on their own surfaces and are exempt;
    without an outline there is no extent to check against and the check is
    silent (the outline itself is what a user enters to make this claim)."""
    weight = project.weight
    geometry = project.geometry
    if weight is None or geometry is None or geometry.fuselage is None:
        return []
    sections = geometry.fuselage.sections
    if not sections:
        return []
    nose = min(sec.x for sec in sections)
    tail = max(sec.x for sec in sections)
    out: List[ConsistencyWarning] = []
    for item in weight_rows(project):
        if item.component != MassComponent.FUSELAGE:
            continue
        if item.x < nose - 1e-6 or item.x > tail + 1e-6:
            out.append(ConsistencyWarning(
                "mass_item_outside_body",
                unit_text(
                    f"Weight item '{item.name}' at station ", _in(item.x), " lies "
                    f"{'ahead of the nose' if item.x < nose else 'behind the tail'} of "
                    "the fuselage outline (", _in(nose), " – ", _in(tail), "). A fuselage-"
                    "carried mass belongs inside the body it is carried by: move the "
                    "item, extend the outline, or tag it to the surface that carries it."),
                PAGE_WEIGHT_CG))
    return out


def _check_operational_targets(project: Project) -> List[ConsistencyWarning]:
    """Warn when an operational placard *target* is infeasible for the chosen
    design speeds (M2-10). Advisory: nothing here changes a speed or a load.

    Reads the same ladder inversion as the Design Speeds page
    (``operational_target_checks``); silent when no targets are set or the design
    speeds cannot be computed (e.g. CLmax not entered yet).
    """
    speeds = project.speeds
    if speeds is None:
        return []
    if not any((speeds.target_vne, speeds.target_vno, speeds.target_vmo,
                speeds.target_mmo, speeds.target_vfe)):
        return []
    from .modules.structural_speeds import (
        design_speed_values,
        operational_target_checks,
    )
    try:
        ds = design_speed_values(project, speeds)
    # refusal: STRSPEED refuses; the Design Speeds page names why
    except (ValueError, KeyError):
        return []
    out: List[ConsistencyWarning] = []
    for c in operational_target_checks(speeds, ds):
        if not c.feasible:
            # A Mach target is dimensionless; a speed is in knots EAS.
            u = "" if c.units == "Mach" else c.units
            out.append(ConsistencyWarning(
                "operational_target_infeasible",
                unit_text(f"Operational target {c.target_label} = {format_value(c.target, u)} {c.units} needs "
                f"{c.driver_label} ≥ {format_value(c.required, u)} {c.units}, but the chosen "
                f"{c.driver_label.split(' ')[0]} = {format_value(c.actual, u)} {c.units}. Raise the "
                "design speed or lower the target (advisory only — 14 CFR 23.1505/"
                "23.335(b)(4); design speeds and loads are unchanged)."),
                PAGE_STRUCTURAL_SPEEDS))
    return out


def _check_dive_speed_basis(project: Project) -> List[ConsistencyWarning]:
    """Surface what the 25.335(b) dive-speed route implies (F25-2).

    Three findings, all advisory -- none changes a speed or a load:

    ``mach_margin_reduced``
        the margin requirement was declared below 0.07 M on a rational-analysis
        basis. Legal under 25.335(b)(2), but it must never pass silently.
    ``mach_margin_below_ratio_floor``
        informational: the margin route put VD below 1.25*VC. That is the whole
        point of the route, and it is surfaced so a reviewer comparing against a
        FAR 23 habit is never surprised by it.
    ``vb_above_vc``
        VB (25.335(d)) is at or above VC, which inverts the 25.335(a) ordering.

    Silent when the design speeds cannot be computed yet, like every other check
    here -- a half-filled project is not a defect.
    """
    speeds = project.speeds
    if speeds is None:
        return []
    from .models import VdBasis
    from .modules.structural_speeds import MACH_MARGIN_DEFAULT, design_speed_values

    try:
        ds = design_speed_values(project, speeds)
    # refusal: STRSPEED refuses; the Design Speeds page names why
    except (ValueError, KeyError):
        return []

    out: List[ConsistencyWarning] = []
    if ds.vd_basis is VdBasis.MACH_MARGIN:
        if ds.mach_margin_reduced:
            out.append(ConsistencyWarning(
                "mach_margin_reduced",
                unit_text(f"The MC→MD Mach margin is set to {format_value(ds.mach_margin_required)} M, "
                f"below the {MACH_MARGIN_DEFAULT} M default. 14 CFR 25.335(b)(2) "
                "permits this only on a rational analysis including the effects of "
                "automatic systems (a credited high-speed protection function): it "
                "requires significant justification and represents a certification "
                f"risk. Basis on file: “{(speeds.mach_margin_basis or '').strip()}”. "
                "AC 25.335-1A treats 0.07 M as sufficient without further "
                "investigation; 0.05 M is an absolute floor."),
                PAGE_STRUCTURAL_SPEEDS))
        if ds.vd < ds.vd_ratio_floor - 1e-9:
            out.append(ConsistencyWarning(
                "mach_margin_below_ratio_floor",
                unit_text(f"VD = {format_value(ds.vd, 'kt(EAS)')} kt sits below the 1.25·VC speed-ratio floor "
                f"({format_value(ds.vd_ratio_floor, 'kt(EAS)')} kt) because the Mach-margin route was "
                "selected. 14 CFR 25.335(b) offers the two routes disjunctively, so "
                "this is expected — but note the margin check covers only the "
                "(b)(2) Mach term, not the (b)(1) upset criterion, which this suite "
                "does not implement."),
                PAGE_STRUCTURAL_SPEEDS))
    if speeds.vb_kt and speeds.vb_kt >= ds.vc:
        out.append(ConsistencyWarning(
            "vb_above_vc",
            unit_text(f"The rough-air speed VB = {format_value(speeds.vb_kt, 'kt(EAS)')} kt is at or above "
            f"VC = {format_value(ds.vc, 'kt(EAS)')} kt. 14 CFR 25.335(a)(2) requires VC ≥ VB + 1.32·U_ref, "
            "so VC must exceed VB. (Only the ordering is checked here — the "
            "1.32·U_ref term needs the 25.341 reference gust schedule, which is not "
            "yet implemented.)"),
            PAGE_STRUCTURAL_SPEEDS))
    return out


def safety_factor_valid(value) -> bool:
    """True when ``value`` is a usable safety factor: numeric, finite and
    positive (design note 90 Q3, owner ruling 2026-12-30: any positive value).

    A limit load takes 1.5 (14 CFR 23.303), a load prescribed as ultimate 1.0,
    a 25.302 failure case a value between, and a customer may ask for more.
    A value below 1.0 is legal here and warned about where it is stated.

    Public (M4-14): shared by ``io`` (the read-time checks), the checks below,
    and the Project JSON Editor's Apply handler (``app/`` must not import
    underscore names, M4-12)."""
    return (not isinstance(value, bool) and isinstance(value, (int, float))
            and math.isfinite(value) and value > 0.0)


def _check_safety_factors(project: Project) -> List[ConsistencyWarning]:
    """Warn on a per-case ``safety_factor`` that is not a positive number.

    The factor is the load type's (``sloads.load_types``). ``io._safety_factor``
    already coerces a corrupt *persisted* value to ``ULTIMATE_FACTOR`` on load,
    so this check mainly catches a value mutated in-session (or set
    programmatically) before it reaches a deliverable.
    """
    cases = []
    if project.envelope is not None and project.envelope.critical is not None:
        cases += [(c.label or c.component, c.safety_factor)
                  for c in project.envelope.critical.conditions]
    loads = project.loads
    if loads is not None:
        for family in (loads.wing_air, loads.wing_inertia, loads.wing_net,
                       loads.body_net, loads.tail_chordwise, loads.control_surface):
            cases += [(r.case, r.safety_factor) for r in family]
    out: List[ConsistencyWarning] = []
    for name, sf in cases:
        if not safety_factor_valid(sf):
            out.append(ConsistencyWarning(
                "safety_factor_out_of_range",
                unit_text(f"Load case '{name}' has safety_factor = {sf!r}, which is not a "
                "positive number. A corrupt value in a saved project.json is reset "
                f"to {format_value(ULTIMATE_FACTOR)} on load; re-run the producing module to "
                "restore the load type's own factor."),
                PAGE_REPORT))
    return out


def _check_safety_factor_overrides(project: Project) -> List[ConsistencyWarning]:
    """Guard the load type table's override layer (design note 90 D-90.4).

    Every row of that table is user-editable. That reach is safe for the loads
    (the factor is stated and applied nowhere) but not for the deliverable,
    which can then state a non-regulatory factor to the sizing analysis. A
    project *file* with a malformed override is refused on load
    (``io.safety_factors_from_dict``); this is the companion for a project
    built or edited in the session:

    * an unknown load type is an error, not a silently ignored row;
    * an override without a ``basis`` is rejected, the price of editability;
    * a factor that is not a positive number is an error;
    * an override **below** the regulation's value raises an explicit
      certification-risk warning, and one below 1.0 a second.
    """
    from . import load_types
    from .safety_factors import GoverningTable

    policy = project.safety_factors
    if policy is None or not policy.overrides:
        return []
    out: List[ConsistencyWarning] = []
    keys = {t.key for t in load_types.LOAD_TYPES}
    for ov in policy.overrides:
        if ov.load_type not in keys:
            out.append(ConsistencyWarning(
                "safety_factor_override_unknown_load_type",
                unit_text(f"Safety-factor override names load type {ov.load_type!r}, which "
                "is not a row of the load type table (sloads/load_types.py). The "
                "override is ignored, so the deliverable is NOT carrying the factor "
                "you intended."), PAGE_REPORT))
            continue
        if not str(ov.basis).strip():
            out.append(ConsistencyWarning(
                "safety_factor_override_without_basis",
                unit_text(f"Safety-factor override on '{ov.load_type}' has no basis. Every row of "
                "the load type table is editable, and the condition of that is that "
                "an override states why it exists — an undeclared deviation is "
                "invisible to the analyst reading the deliverable."), PAGE_REPORT))
        if not safety_factor_valid(ov.factor):
            out.append(ConsistencyWarning(
                "safety_factor_override_out_of_range",
                unit_text(f"Safety-factor override on '{ov.load_type}' is {ov.factor!r}, which "
                "is not a positive number."), PAGE_REPORT))
        elif ov.factor < 1.0:
            out.append(ConsistencyWarning(
                "safety_factor_below_limit",
                unit_text(f"Safety-factor override on '{ov.load_type}' is {format_value(ov.factor)}, "
                "below 1.0: the ultimate load a sizing analysis derives from it is "
                "under the LIMIT load delivered."), PAGE_REPORT))
    # The table refuses a factor that is not positive, or a load type edited
    # twice; those are reported above (or here), never raised out of a check.
    try:
        edited = GoverningTable.for_project(project).overrides
    except ValueError as exc:
        if not any(w.code == "safety_factor_override_out_of_range" for w in out):
            out.append(ConsistencyWarning("safety_factor_override_out_of_range",
                                          unit_text(str(exc)), PAGE_REPORT))
        return out
    for row in edited:
        if row.below_regulation:
            out.append(ConsistencyWarning(
                "safety_factor_below_regulation",
                unit_text(f"CERTIFICATION RISK: '{row.label}' ({row.far_reference}) is "
                f"overridden to SF = {format_value(row.factor)}, below the {format_value(row.derived_factor)} "
                "the regulation derives for it. A sizing analysis applying the "
                "stated factor to loads exported under this row will not reach "
                "ultimate by 14 CFR 23.303/25.303. "
                f"Declared basis: {row.basis or '(none)'}."), PAGE_REPORT))
    return out


def _check_landing_hierarchy(project: Project) -> List[ConsistencyWarning]:
    """The LANDLOAD weight/CG hierarchy (M4-17d). Warn-only -- no math changes.

    LANDLOAD consumes its three loadings **positionally** (aft max landing, fwd max
    landing, fwd light; UG fig 18.2) and derives ``WR = MTOW/MLW``, so an
    inconsistent set computes silently and plausibly. The checks:

    * ``landing_light_le_max`` -- the fwd-light loading must not exceed the max
      landing weight; it is the light corner of the envelope.
    * ``landing_cg_ordering`` -- the aft loading's station must be aft of both
      forward loadings'. AP/BP/CP are formed about ``xcg``, so a swap silently
      mis-assigns the nose-gear and braked-roll lever arms.
    * ``landing_cg_below_axle`` -- every ``zcg`` must be above the static main-axle
      waterline. A CG at or below the axle is geometrically impossible for a
      tricycle airplane, and is the signature of the zero-waterline seed (M4-17c).
    * ``landing_case_weight_is_mlw`` -- decision G-4 made MLW the single owner of
      the landing weight, so a roled max-landing case that disagrees with it is an
      **error**, not a preference: it is one number, and a certified airplane-level
      limit rather than a property of a loading.

    ``gross_ge_max_landing`` and ``landing_cg_names`` are gone with the fields they
    policed. ``GW`` is no longer an overridable copy on the landing slice but the
    MTOW SSOT, and the ordering chain below checks ``MLW <= MTOW`` for every
    project rather than only for one with three landing cases; the canonical-name
    check was the workaround for the positional contract that ``CgCase.role``
    replaced (G-3a).

    Silent on the Appendix-A GA fixture (2803 <= 3230; 85.1 aft of 76.12/72.64;
    zcg 92-93 in above the 59.6 in static axle; both max-landing cases at 3230).
    """
    try:
        cgs = cg_cases.landing_role_cases(project)
    # refusal: no landing role set; LANDLOAD's own run names why
    except (MissingInputError, ValueError):
        return []
    out: List[ConsistencyWarning] = []
    aft, fwd_max, fwd_light = cgs
    w_land = cg_cases.max_landing_weight(project, required=False)

    if w_land > 0 and fwd_light.weight_lb > w_land + 1e-6:
        out.append(ConsistencyWarning(
            "landing_light_le_max",
            unit_text(f"The '{fwd_light.name}' loading weighs ", _lb(fwd_light.weight_lb, "w"),
                      ", more than the max landing weight ", _lb(w_land, "w"),
                      ". It is the *light* corner of the landing envelope (UG fig 18.2)."),
            PAGE_LANDING))
    elif w_land > 0 and abs(fwd_light.weight_lb - w_land) <= 1e-6:
        # The role encodes a claim the numbers must honour (C210-14): a case
        # tagged fwd_light at exactly the max landing weight is consumed in the
        # light-forward slot while answering the heavy question -- the reaction
        # table's labels then say something its numbers do not.
        out.append(ConsistencyWarning(
            "landing_light_not_lighter",
            unit_text(f"The '{fwd_light.name}' loading is tagged `fwd_light` but weighs the max "
                      "landing weight ", _lb(w_land), " exactly. The role claims the light corner "
                      "of the landing envelope (UG fig 18.2) -- LANDLOAD will consume it in the "
                      "light-forward slot while its numbers answer the heavy case."),
            PAGE_LANDING))
    if w_land > 0:
        off = [c for c in (aft, fwd_max) if abs(c.weight_lb - w_land) > 1e-6]
        if off:
            # Exact by contract: any difference is the defect, so the numbers
            # print apart however small it is (#243), in the page's units (#339).
            out.append(ConsistencyWarning(
                "landing_case_weight_is_mlw",
                unit_text("The max-landing loadings must weigh exactly the max landing weight ",
                          _lb(w_land, apart="mlw"), " (weight.max_landing_weight_lb, the single owner "
                          "since decision G-4 -- only their CG station is entered): ")
                + UnitText.join(", ", [unit_text(f"'{c.name}' ", _lb(c.weight_lb, apart="mlw"))
                                       for c in off]) + ".",
                PAGE_LANDING))
    if aft.xcg <= max(fwd_max.xcg, fwd_light.xcg):
        out.append(ConsistencyWarning(
            "landing_cg_ordering",
            unit_text(f"The aft loading '{aft.name}' is at station ", _in(aft.xcg), ", not aft of "
                      "the forward loadings (", _in(fwd_max.xcg), " / ", _in(fwd_light.xcg), "). The "
                      "AP/BP/CP lever arms are formed about xcg, so a fwd/aft swap mis-assigns "
                      "the nose-gear and braked-roll reactions."),
            PAGE_LANDING))
    lg = project.geometry.landing_gear if project.geometry is not None else None
    if lg is not None:
        axle_wl = lg.main_gear.axle_static[1]
        if axle_wl > 0:
            low = [c for c in cgs if c.zcg <= axle_wl]
            if low:
                out.append(ConsistencyWarning(
                    "landing_cg_below_axle",
                    unit_text("Landing CG waterline at or below the static main-axle waterline (",
                              _in(axle_wl), ") for: ")
                    + UnitText.join(", ", [unit_text(f"'{c.name}' zcg=", _in(c.zcg)) for c in low])
                    + ". A CG at or below the axle is geometrically impossible for a "
                    "tricycle airplane; a zero waterline puts the CG on the ground "
                    "line and inverts the nose-gear reaction (M4-17c).",
                    PAGE_LANDING))
    return out


def landing_reaction_warnings(cases: "List[GearReactionCase]") -> List[ConsistencyWarning]:
    """Post-compute sanity checks on a solved LANDLOAD reaction table (M4-17d).

    Pure, and deliberately *outside* :func:`consistency_warnings`: these need the
    solved reactions, and that aggregate must stay an input-only predicate that no
    definition page pays a gear solve for. The Landing Loads view calls this after
    ``modules.landing.build_landing``.

    * ``landing_negative_vertical`` -- any VMP or VNP below zero. A wheel cannot pull
      the airplane down; a negative vertical reaction means the CG/lever arms are
      wrong. With a zero waterline the GA-6 nose reactions run -233..-2887 lb.
    * ``landing_zero_nose`` -- VNP is zero on a 3-wheel level case (1-3) or a
      braked-roll nose-down case (13-15), where the nose wheel is loaded by
      construction.
    """
    out: List[ConsistencyWarning] = []
    negative = [c for c in cases if c.vmp < -1e-6 or c.vnp < -1e-6]
    if negative:
        worst = extreme(negative, lambda c: min(c.vmp, c.vnp), largest=False)
        out.append(ConsistencyWarning(
            "landing_negative_vertical",
            unit_text(f"{len(negative)} ground case(s) have a **negative vertical reaction** "
                      f"(worst: case {worst.case}, {worst.description}, VMP ", _lbf(worst.vmp),
                      " / VNP ", _lbf(worst.vnp), "). A wheel cannot pull the airplane down -- check "
            "the CG waterlines and stations against the axle geometry (a zero "
            "waterline is the usual cause). Cases: "
            + ", ".join(str(c.case) for c in negative) + "."),
            PAGE_LANDING))
    nose_loaded = [c for c in cases if c.case in tuple(range(1, 4)) + tuple(range(13, 16))]
    zero_nose = [c for c in nose_loaded if abs(c.vnp) <= 1e-9]
    if zero_nose:
        out.append(ConsistencyWarning(
            "landing_zero_nose",
            unit_text("The nose wheel carries no load in case(s) "
            + ", ".join(str(c.case) for c in zero_nose)
            + " (3-wheel level / braked roll nose down), where it is loaded by "
              "construction. Check the nose-gear axle geometry and the CG stations."),
            PAGE_LANDING))
    return out


def _check_aero_coefficients(project: Project) -> List[ConsistencyWarning]:
    """Coefficient-entry checks on the airplane-less-tail polynomials (M4-5).

    The input-side companion to the ``aero_curves`` closure metric: these catch
    the hand-built-polynomial mistakes a concept airplane is exposed to (the
    FAR23 examples enter wind-tunnel/DATCOM sets), before the FLTLOADS balance
    turns them into loads. Advisory only -- nothing here blocks an Apply or
    changes a number, per this module's conservative charter.

    Reachability is tested against the configuration's own ``stall_cl`` (the
    value ``_balance`` clamps to, and the one the q-iteration must be able to
    attain) rather than the parent ``clmax_*`` scalars, which legitimately
    differ from it (see ``AeroCoefficientsInput.__post_init__``).
    """
    aero = project.aero_coeffs
    if aero is None:
        return []
    from .aero_curves import ALPHA_HI_DEG, ALPHA_LO_DEG, ALPHA_SAMPLES, drag_cd, lift_cl

    # No moment-slope check: a positive M1 (nose-up with alpha) is the *normal*
    # airplane-less-tail state -- the tail is what makes the airplane stable --
    # and every shipped fixture including the Appendix A GA example carries one
    # (ga6 M1 = +0.004128). A sign check here would fire on the oracle.
    out: List[ConsistencyWarning] = []

    if aero.clmax_clean_neg > 0.0:
        out.append(ConsistencyWarning(
            "aero_clmax_neg_sign",
            unit_text(f"Clean negative CLmax = {format_value(aero.clmax_clean_neg, signed=True)} is positive; the "
            "negative maximum lift coefficient caps the *negative* balancing "
            "solution and is normally negative (e.g. −0.59 on the Appendix A GA "
            "example). Check the sign."),
            PAGE_AERO_COEFFS))

    for label, cfg in (("Cruise", aero.cruise), ("Flaps down", aero.flaps_down)):
        if cfg is None:
            continue
        name = f"{label} ({cfg.name})"
        if cfg.lift[1] <= 0.0:
            out.append(ConsistencyWarning(
                "aero_lift_slope_sign",
                unit_text(f"{name}: the lift-curve slope C1 = "
                f"{format_value(cfg.lift[1], signed=True)} is not positive. "
                "CL = C0 + C1·α + … expects α in **degrees** (a per-radian slope "
                "entered here would be ~57× too large; a transposed row can flip the "
                "sign). The balance will not converge sensibly."),
                PAGE_AERO_COEFFS))

        # Can the entered polynomial actually reach the stall CL the balance
        # clamps to? If not, every stall-limited corner is balanced past the range
        # it was drawn over, or does not converge onto the stall line at all.
        if cfg.stall_cl > 0.0 and cfg.lift[1] > 0.0:
            n = max(2, ALPHA_SAMPLES)
            band = [ALPHA_LO_DEG + (ALPHA_HI_DEG - ALPHA_LO_DEG) * i / (n - 1)
                    for i in range(n)]
            cl_max_on_curve = max(lift_cl(cfg, a) for a in band)
            if cl_max_on_curve < cfg.stall_cl:
                out.append(ConsistencyWarning(
                    "aero_clmax_unreachable",
                    unit_text(f"{name}: the lift polynomial peaks at CL = {format_value(cl_max_on_curve)} "
                    f"between α = {format_value(ALPHA_LO_DEG, 'deg')}° and "
                    f"{format_value(ALPHA_HI_DEG, 'deg')}°, below the "
                    f"stall CL = {format_value(cfg.stall_cl)} the balance clamps to. The "
                    "stall-limited corners are balanced past that range, on the curve "
                    "extended, and do not converge where the curve turns over. Check the "
                    "lift coefficients against the CLmax entered above."),
                    PAGE_AERO_COEFFS))

        # The negative half of the clamp band has to exist for the flaps-down
        # set too (#81). ``AeroCoefficientsInput.normalize`` fills the positive
        # stall CL from ``clmax_flap``, but the negative one has no source in the
        # schema -- there is no ``clmax_flap_neg``, and the clean value is not it
        # (Appendix A's landing set prints -0.41 against a clean -0.59). Left at
        # 0 it does not crash: ``_balanced_point`` simply clamps the band to
        # [0, +CLmax], so the 0-g point and the negative gust at VF come back
        # quietly small. Warned rather than guessed at.
        if cfg.flaps_down and cfg.stall_cl > 0.0 and not cfg.neg_stall_cl:
            out.append(ConsistencyWarning(
                "aero_flap_neg_stall_unset",
                unit_text(f"{name}: no negative stall CL. The balance clamps CL to "
                f"[{format_value(cfg.neg_stall_cl, signed=True)}, {format_value(cfg.stall_cl)}], so the negative "
                "side of the flaps-extended envelope — the 0-g point and the "
                "down gust at VF — is limited at CL = 0 and reports less load "
                "than the airplane sees. Enter this set's negative stall CL; it "
                "is not filled from the clean value, which is a different number."),
                PAGE_AERO_COEFFS))

        # Drag over the operating CL band the balance can visit.
        lo_cl = min(cfg.neg_stall_cl, 0.0)
        hi_cl = max(cfg.stall_cl, 0.0)
        if hi_cl > lo_cl:
            n = 41
            band_cl = [lo_cl + (hi_cl - lo_cl) * i / (n - 1) for i in range(n)]
            worst = min((drag_cd(cfg, c), c) for c in band_cl)
            if worst[0] <= 0.0:
                out.append(ConsistencyWarning(
                    "aero_drag_negative",
                    unit_text(f"{name}: the drag polar gives CD = {format_value(worst[0], signed=True)} at "
                    f"CL = {format_value(worst[1], signed=True)}, inside the operating band "
                    f"({format_value(lo_cl, signed=True)} … {format_value(hi_cl, signed=True)}). "
                    "Drag cannot be zero or negative; "
                    "the balance rotates it into the airplane axes (DX), so a negative "
                    "CD corrupts the balancing tail load. Check D0…D4 "
                    "(CD = D0 + D1·CL + D2·CL² + …)."),
                    PAGE_AERO_COEFFS))

        # A plain quadratic polar with a non-positive CL^2 term is inverted or
        # missing its induced-drag term. Only checked for the plain form -- a
        # general higher-order polar is left alone.
        if cfg.drag[2] <= 0.0 and not any(cfg.drag[3:]) and any(cfg.drag):
            out.append(ConsistencyWarning(
                "aero_drag_polar_shape",
                unit_text(f"{name}: the drag polar's CL² term D2 = {format_value(cfg.drag[2], signed=True)} is not "
                "positive with no higher-order terms entered, so drag does not grow "
                "with lift — the induced-drag term is missing or inverted "
                "(CD = D0 + D1·CL + D2·CL²; the Appendix A GA example uses "
                "D2 = 0.0536)."),
                PAGE_AERO_COEFFS))

    return out


def _check_weight_case_model(project: Project) -> List[ConsistencyWarning]:
    """The tagged case list and the design-weight ordering chain (G-3, G-4, G-14).

    Required practice 3: the case model is a cross-cutting convention, so it gets a
    code owner (:mod:`sloads.cg_cases`) **and** these guards, not a prose rule.

    * ``cg_case_no_analysis`` -- an empty ``analyses`` set. A case that is run for
      nothing is an entry error, not a state (G-3c): it silently disappears from
      every analysis while still occupying a row on the page.
    * ``cg_case_role_without_ground`` -- a ``role`` on a case not tagged ``GROUND``.
      The role is LANDLOAD's ordering contract; carried by a flight-only case it
      says the user meant one thing and the calc will do another.
    * ``ground_role_incomplete`` -- the ``GROUND`` cases do not carry exactly one of
      each role, so the landing module cannot run. Stated here as a page finding
      rather than only as the exception ``landing_role_cases`` raises.
    * ``weight_order_chain`` -- ``empty weight <= MLW <= MTOW <= sum(items)``, the one place
      four scattered checks became. The floor half is G-4's ("you must be able to
      land at zero fuel") and the ceiling half G-14's ("you cannot weigh more than
      everything you have"); violations are the fixture-data class this project
      keeps finding by accident.
    * ``mlw_below_landing_estimate`` -- MLW below ``OEW + max payload`` at zero
      usable fuel, meaning the airplane cannot land at MLW with full payload
      even with empty tanks. It fires on ``baron_58`` (#309) and on no other
      shipped fixture, which is why the estimate is a floor and not a prediction.
    * ``mtow_representation_drift`` -- a stored ``speeds.weight_lb`` or
      ``weight.envelope.gross_weight`` that disagrees with the MTOW SSOT. G-14 made
      those derived reads; this is what keeps the compatibility fallback in
      :func:`sloads.cg_cases.max_takeoff_weight` from quietly becoming a second
      authority.
    """
    out: List[ConsistencyWarning] = []
    weight = project.weight
    cases = list(weight.cg_cases) if weight is not None else []

    blank = [c.name for c in cases if not c.analyses]
    if blank:
        out.append(ConsistencyWarning(
            "cg_case_no_analysis",
            unit_text("These weight/CG cases are run for no analysis, so they are silently "
            "absent from every result: " + ", ".join(f"'{n}'" for n in blank)
            + ". Tag each with FLIGHT and/or GROUND."),
            PAGE_WEIGHT_CG))
    stray = [c.name for c in cases
             if c.role is not None and AnalysisKind.GROUND not in c.analyses]
    if stray:
        out.append(ConsistencyWarning(
            "cg_case_role_without_ground",
            unit_text("These cases carry a landing role but are not tagged GROUND, so "
            "LANDLOAD will never see them: " + ", ".join(f"'{n}'" for n in stray)
            + "."), PAGE_WEIGHT_CG))

    ground = [c for c in cases if AnalysisKind.GROUND in c.analyses]
    if ground:
        counts = {role: sum(1 for c in ground if c.role == role)
                  for role in GROUND_CASE_ROLE_ORDER}
        wrong = {r.value: n for r, n in counts.items() if n != 1}
        if wrong:
            out.append(ConsistencyWarning(
                "ground_role_incomplete",
                unit_text("LANDLOAD needs exactly one GROUND case per role (aft max landing, "
                "fwd max landing, fwd light; UG fig 18.2). Found: "
                + ", ".join(f"{role} x{n}" for role, n in sorted(wrong.items()))
                + ". The landing conditions cannot run until this is one of each."),
                PAGE_WEIGHT_CG))

    if weight is None:
        return out

    # D-25: an entered loading is authoritative, so the case's weight/CG are an
    # echo of it. Both failures below are page findings *as well as* loud at calc
    # time (``entered_loading`` raises; ``case_loading_checks`` fails), because a
    # user editing a loading on the Weight & CG page needs to see it there.
    if any(c.loading is not None for c in cases):
        try:
            loadings = {ld.name: ld for ld
                        in mass_distribution.derive_case_loadings(project, cases)}
        except ValueError as exc:
            out.append(ConsistencyWarning(
                "cg_case_loading_invalid", unit_text(str(exc)), PAGE_WEIGHT_CG))
            loadings = {}
        for ld in [ld for ld in loadings.values() if ld.entered]:
            case = next(c for c in cases if c.name == ld.name)
            gaps: List[UnitText] = []
            w_tol = mass_distribution.echo_weight_tolerance(case.weight_lb)
            if abs(ld.weight_lb - case.weight_lb) > w_tol:
                gaps.append(unit_text("weight ", _lb(ld.weight_lb, "w"), " against ",
                                      _lb(case.weight_lb, "w")))
            for got, want, label in ((ld.cg_x, case.xcg, "xcg"),
                                     (ld.cg_z, case.zcg, "zcg")):
                if abs(got - want) > mass_distribution.cg_match_tolerance():
                    gaps.append(unit_text(f"{label} ", _in(got), " against ", _in(want)))
            if gaps:
                out.append(ConsistencyWarning(
                    "cg_case_loading_echo",
                    f"Case '{ld.name}' states a loading that does not produce the "
                    "weight/CG entered beside it: " + UnitText.join("; ", gaps)
                    + ". The loading is authoritative (D-25), so what is exported is "
                    "the loading's own properties -- correct one or the other.",
                    PAGE_WEIGHT_CG))

    mlw = cg_cases.max_landing_weight(project, required=False)
    mtow = cg_cases.max_takeoff_weight(project, required=False)
    # ``database_totals``' second element sums the EMPTY rows only -- the
    # manufacturer's *empty weight*, not OEW, which adds the MINIMUM crew
    # (#94, C210-12): the chain says what the figure is.
    total, empty, _ = weight.database_totals()
    mzfw = cg_cases.max_zero_fuel_weight(project, required=False)
    chain = [("empty weight", empty), ("max zero-fuel weight", mzfw),
             ("max landing weight", mlw),
             ("max take-off weight", mtow), ("the item database total", total)]
    stated = [(label, value) for label, value in chain if value > 0]
    breaks = [(stated[i], stated[i + 1]) for i in range(len(stated) - 1)
              if stated[i][1] > stated[i + 1][1] + 1e-6]
    for (lo_label, lo), (hi_label, hi) in breaks:
        out.append(ConsistencyWarning(
            "weight_order_chain",
            unit_text(f"{lo_label} ", _lb(lo, "w"), f" exceeds {hi_label} ", _lb(hi, "w"), ". The design "
                      "weights must satisfy empty weight <= MZFW <= MLW <= MTOW <= the item total -- "
                      "you must be able to land at zero fuel, and you cannot weigh more than "
                      "everything you have (decisions G-4 / G-14; MZFW note 63 D-63.5)."),
            PAGE_WEIGHT_CG))

    floor = cg_cases.max_landing_weight_estimate(project)
    if mlw > 0 and floor is not None and mlw < floor - 1e-6:
        out.append(ConsistencyWarning(
            "mlw_below_landing_estimate",
            unit_text("Max landing weight ", _lb(mlw, "w"), " is below OEW + max payload (",
                      _lb(floor, "w"), ", zero usable fuel), so this airplane cannot land at "
                      "MLW with full payload even with empty tanks -- some payload has to be left behind on every "
                      "flight that lands heavy. Confirm the MLW, the payload rows, or which "
                      "fuel rows are consumable mission fuel (14 CFR 23.473(b)/(c))."),
            PAGE_WEIGHT_CG))

    if mtow > 0:
        others = []
        if project.speeds is not None and project.speeds.weight_lb > 0:
            others.append(("speeds.weight_lb (STRSPEED design weight)",
                           project.speeds.weight_lb))
        if weight.envelope is not None and weight.envelope.gross_weight > 0:
            others.append(("weight.envelope.gross_weight (WTENV)",
                           weight.envelope.gross_weight))
        drift = [(label, v) for label, v in others if abs(v - mtow) > 1e-6]
        if drift:
            # Exact by contract (G-14): the numbers print apart (#243), in the
            # page's units (#339).
            out.append(ConsistencyWarning(
                "mtow_representation_drift",
                unit_text("Max take-off weight is ", _lb(mtow, apart="mtow"), ", but ")
                + UnitText.join("; ", [unit_text(f"{label} says ", _lb(v, apart="mtow"))
                                       for label, v in drift])
                + ". Decision G-14 made weight.max_takeoff_weight_lb the single "
                "owner and the others derived reads of it.",
                PAGE_WEIGHT_CG))
    return out


def _check_wing_fraction(project: Project) -> List[ConsistencyWarning]:
    """``MassItem.wing_fraction`` entry rules (design note 29, WF-2).

    * ``wing_fraction_out_of_range`` -- outside ``[0, 1]``: a fraction of a row.
    * ``wing_fraction_on_wing_row`` -- non-zero on a row already tagged ``WING``:
      a wing row is wholly wing by definition; the field says how much of a row
      carried *elsewhere* the wing also reacts. :func:`reacted_parts` treats it
      as the whole row on the wing, which is what the tag already said, so the
      warning is about a contradictory entry rather than a lost pound.
    """
    items = project.weight.items if project.weight is not None else []
    out: List[ConsistencyWarning] = []
    for it in items:
        if not (0.0 <= it.wing_fraction <= 1.0):
            out.append(ConsistencyWarning(
                "wing_fraction_out_of_range",
                unit_text(f"Item '{it.name}': wing_fraction {format_value(it.wing_fraction)} is outside "
                "[0, 1]. It is the fraction of the row's weight reacted by the wing "
                "(both sides together); the remainder is reacted by the row's "
                "component (design note 29)."),
                PAGE_WEIGHT_CG))
        elif it.wing_fraction > 0.0 and it.component == MassComponent.WING:
            out.append(ConsistencyWarning(
                "wing_fraction_on_wing_row",
                unit_text(f"Item '{it.name}' is tagged wing and also carries wing_fraction "
                f"{format_value(it.wing_fraction)}. A wing row is wholly wing-carried already; "
                "set the fraction on the fuselage (or other) row that the wing "
                "carries part of, or clear it here (design note 29)."),
                PAGE_WEIGHT_CG))
    return out


def _check_wing_mass_tie(project: Project) -> List[ConsistencyWarning]:
    """What is left of the wing tie once the wing has one mass model (note 63).

    Design note 29's WF-4 tie compared two entries of the wing's mass; since
    D-63.2 there is one, the item database, and the only second opinion a
    project can hold is ``wing_mass.panel_weight_override_lb``.
    ``wing_panel_override_open`` states the gap the way the fuselage's entered
    station table is reported: the override is what WINGINER integrates, the
    derived value is what the items say, and which is wrong is the user's call.
    """
    check = mass_distribution.wing_mass_tie(project)
    if check is None or check.ok:
        return []
    return [ConsistencyWarning(
        "wing_panel_override_open",
        unit_text(f"Wing panel override differs from the item database: {check.detail}. "
        "Clear the override to run on the WING-tagged PANEL items, or correct "
        "the items (design note 63 D-63.2)."),
        PAGE_WEIGHT_CG)]


def _check_wing_mass_states(project: Project) -> List[ConsistencyWarning]:
    """The per-case mass state every inertia load reads (design note 63, D-63.1).

    * ``wing_mass_asymmetric`` -- the item database has a WING part, PANEL or
      POINT, with no mirror image. WINGINER and the balanced deck are
      half-span models of a symmetric wing (WINGINER.BAS hangs every
      concentrated weight at a positive butt line and the deck mirrors the
      starboard set), so :func:`~sloads.mass_distribution.half_span` refuses
      the state rather than deliver its starboard half doubled (#301). An
      entered loading that is asymmetric is not derivable, and is named by the
      next finding with the parts in its reason.
    * ``fuselage_row_not_spreadable`` -- a fuselage row tagged PANEL has no body
      outline to be spread along, or a CG off it (design note 86 D-86.7).
    * ``fuselage_spread_not_structure`` -- a row tagged PANEL that is crew, payload,
      fuel, ballast or gear, which the tag would spread along the whole body.
    * ``wing_case_loading_not_derivable`` -- a FLIGHT case a wing or fuselage
      condition runs at has no entered loading and the search cannot produce
      one, so WINGINER and the body beam fell back to the item database with
      every row aboard, stated in the result's ``mass_state``. Enter the
      loading (#290's editor; the JSON until then) or correct the case.

    Only ``wing_case_loading_not_derivable`` fires on a shipped fixture:
    ``baron_58``'s ``fwd regardless``, which no loading of the airplane reaches (#309) and whose
    fuselage conditions it names.
    """
    out: List[ConsistencyWarning] = []
    weight = project.weight
    if weight is None or not weight.items:
        return out

    wm = project.wing_mass
    if wm is not None and mass_distribution.panel_weight(project) <= 0.0:
        out.append(ConsistencyWarning(
            "wing_panel_empty",
            unit_text("No weight item is tagged `wing` with carriage PANEL, and no panel "
            "override is entered, so WINGINER integrates no panel mass: every "
            "wing inertia load is the POINT rows alone, or nothing. Tag the "
            "outboard structure `wing` (design note 63 D-63.2)."),
            PAGE_WEIGHT_CG))
    ballast = [c.loading.ballast for c in weight.cg_cases
               if c.loading is not None and c.loading.ballast is not None]
    for it in mass_distribution.reacted_parts([*weight.items, *ballast], project):
        if mass_distribution.is_spread_on_body(it, project):
            if (it.kind is not MassItemKind.EMPTY or it.gear is not None or it.consumable
                    or it.usable_fuel or it.required_crew):
                out.append(ConsistencyWarning(
                    "fuselage_spread_not_structure",
                    unit_text(f"'{it.name}' has carriage PANEL, so it is spread along the whole "
                              "body like the shell, but it is crew, payload, fuel, ballast or "
                              "landing gear. Clear its carriage to carry it at its own station "
                              "(design note 86 D-86.6)."), PAGE_WEIGHT_CG))
            try:
                fuselage_strips(it, project)
            except REFUSALS:   # refusal: said here, with what it stops
                out.append(ConsistencyWarning(
                    "fuselage_row_not_spreadable",
                    unit_text(f"'{it.name}' is a fuselage row with carriage PANEL, but the body "
                              "outline (Geometry, fuselage sections) is missing or the "
                              "row's CG is off it or at its very end, so it cannot be spread along the body. No "
                              "fuselage load, balanced case or distributed mass deck can be "
                              "built until the outline or the station is corrected, or the "
                              "carriage cleared to carry the row as a point."), PAGE_WEIGHT_CG))
    # The database itself (#301): every case no loading reaches falls back to
    # it, so a one-sided wing row there refuses every such case at once.
    try:
        mass_distribution.half_span(weight_rows(project), project)
    except mass_distribution.WingAsymmetric as exc:
        out.append(ConsistencyWarning(
            "wing_mass_asymmetric",
            unit_text(f"The weight item data base has {exc}. No wing inertia load or "
            "balanced case can be built from it, and a loading built on it is "
            "not a candidate: enter the missing image, or move the part to the "
            "centreline."), PAGE_WEIGHT_CG))
    for case in cg_cases.flight_cases(project):
        try:
            state = mass_distribution.wing_mass_state(project, case.name)
        # refusal: a malformed loading; cg_case_loading_invalid names it
        except ValueError:
            continue                  # a malformed entered loading: named above
        if state.source == "database":
            out.append(ConsistencyWarning(
                "wing_case_loading_not_derivable",
                unit_text(f"Weight/CG case '{case.name}' has no derivable loading "
                f"({state.label}{': ' + state.reason if state.reason else ''}), "
                "so every inertia load run at it -- the wing "
                "distributions, the fuselage beam -- integrates the whole item "
                "database instead of the case's own mass. Enter the case's "
                "loading, or correct its weight and CG (design note 63 D-63.1)."),
                PAGE_WEIGHT_CG))
            continue
    return out


def _check_case_loading_missing(project: Project) -> List[ConsistencyWarning]:
    """A concept-mode FLIGHT case that states no loading (design note 63 D-63.1).

    The search is a fallback, never the state of record: an inertia load run
    at a case with no entered loading runs on whatever subset the search
    found, and a file that does not say what was aboard cannot be read back.
    Concept mode only -- the FAR23 core's four Appendix A cases are derived by
    construction and the oracle lock keeps ``ga6_normal``'s bytes still -- and
    shipped with the editor that clears it (D-63.9, #290), not with the
    physics, so no GUI user sees a warning the GUI cannot act on: the case's
    *Add loading* gesture enters the searched loading as found
    (``mass_distribution.loading_definition_of``).

    ``wing_case_loading_not_derivable`` is the other half and stays distinct:
    that one fires when the search *fails*, in either mode; this one fires
    when the search *succeeded* and nobody wrote it down.
    """
    out: List[ConsistencyWarning] = []
    weight = project.weight
    if not project.is_concept or weight is None or not weight.items:
        return out
    for case in cg_cases.flight_cases(project):
        if case.loading is not None:
            continue
        found = mass_distribution.derive_case_loadings(project, [case])
        if not found or not found[0].derivable:
            continue                  # named by wing_case_loading_not_derivable
        ld = found[0]
        aboard = [it.name for it in ld.items
                  if it.kind == MassItemKind.DISCRETIONARY and it is not ld.ballast]
        what = (f"the search derives one -- {len(aboard)} discretionary row(s) "
                f"aboard" + (unit_text(", solved ballast ", _lb(ld.ballast.weight_lb))
                             if ld.ballast is not None else unit_text())
                + " -- and nothing on the case says so")
        out.append(ConsistencyWarning(
            "case_loading_missing",
            f"Weight/CG case '{case.name}' states no loading: " + what
            + (". Every "
               "inertia load run at it uses the search's subset, which is a "
               "fallback and not the state of record (design note 63 D-63.1). "
               "Add the loading on the case to enter it as found, then adjust "
               "it."),
            PAGE_WEIGHT_CG))
    return out


def _check_minimum_crew(project: Project) -> List[ConsistencyWarning]:
    """The required crew is in the minimum flight weight (design note 75, #337).

    23.25(b)(2) puts "the weight of the required minimum crew (assuming a
    weight of 170 pounds for each crewmember)" in the minimum weight (UG
    §4.3.1.2 p4-3), so every zero-fuel weight carries it. Read from the typed
    ``MassItem.required_crew`` tag, never from a row's name (note 63 OV-1).

    * ``crew_not_minimum`` -- a crew row whose kind is not ``MINIMUM``: as
      payload it can be left off a loading, and as ``EMPTY`` it moves the
      23.29 empty weight.
    * ``minimum_crew_missing`` -- a weight database with no row that is both
      crew and ``MINIMUM``: its minimum flight weight, and every loading built
      on it, flies with nobody at the controls.
    """
    items = project.weight.items if project.weight is not None else []
    if not items:
        return []
    out: List[ConsistencyWarning] = []
    for it in items:
        if it.required_crew and it.kind != MassItemKind.MINIMUM:
            out.append(ConsistencyWarning(
                "crew_not_minimum",
                unit_text(f"Item '{it.name}' is tagged crew but its kind is {it.kind.value}. "
                "The required crew is part of the minimum flight weight "
                "(23.25(b)(2)), so it is aboard every loading: set the row's kind "
                "to minimum, and carry any passenger in the same seat on a "
                "discretionary row of its own (design note 75)."),
                PAGE_WEIGHT_CG))
    if not any(it.required_crew and it.kind == MassItemKind.MINIMUM for it in items):
        out.append(ConsistencyWarning(
            "minimum_crew_missing",
            unit_text("No row of the weight database is required crew of kind minimum, so "
            "the minimum flight weight and every zero-fuel loading carry nobody "
            "at the controls. 23.25(b)(2) puts the required minimum crew in the "
            "minimum weight at 170 lb each: tag the pilot's row as crew and set "
            "its kind to minimum (design note 75)."),
            PAGE_WEIGHT_CG))
    return out


def _check_minimum_fuel_in_zero_fuel_weight(project: Project) -> List[ConsistencyWarning]:
    """No usable fuel rides inside a zero-fuel weight (design note 75 D-75.9).

    * ``minimum_fuel_in_zero_fuel_weight`` -- a ``MINIMUM`` row tagged
      ``usable_fuel`` on a project that states an MZFW. A ``MINIMUM`` row is
      aboard every loading, so the fuel would sit inside every zero-fuel case:
      the structural-reserve credit of 23.343(c) / 25.343(a), which sloads does
      not take (it would owe the reduced-factor zero-wing-fuel case of
      23.343(c)(1) / 25.343(b)(1)). Typed tags only, never a name. The Appendix
      A airplane keeps its half-hour fuel row and states no MZFW, so it is quiet.
    """
    weight = project.weight
    if weight is None or not weight.items or weight.max_zero_fuel_weight_lb <= 0.0:
        return []
    names = [it.name for it in mass_distribution.oew_items(project).fuel
             if it.kind == MassItemKind.MINIMUM]
    if not names:
        return []
    return [ConsistencyWarning(
        "minimum_fuel_in_zero_fuel_weight",
        unit_text(f"{', '.join(repr(n) for n in names)} {'is' if len(names) == 1 else 'are'} "
        "usable fuel of kind minimum, so it rides inside every zero-fuel loading "
        "-- a structural-reserve credit (23.343(c), 25.343(a)) that would also "
        "owe a reduced-factor zero-wing-fuel case. Fold it into a discretionary "
        "tank row, and the zero-fuel cases fly with no usable fuel (design note 75)."),
        PAGE_WEIGHT_CG)]


def _check_power_cases(project: Project) -> List[ConsistencyWarning]:
    """A power-on case set the project cannot rate (design note 21 P-19, #226).

    * ``power_cases_unrated`` -- ``power_cases = "off_and_on"`` on a project
      with no engines, or an engine with no ``max_cont_hp`` (a jet) or no
      propeller diameter: there is no P-14 rated thrust to balance with, and
      FLTLOADS refuses the run by the same owner's sentence
      (:func:`sloads.power.power_rating_refusal`).
    """
    from .power import POWER_OFF_AND_ON, power_cases, power_rating_refusal

    if power_cases(project) != POWER_OFF_AND_ON:
        return []
    reason = power_rating_refusal(project)
    if reason is None:
        return []
    return [ConsistencyWarning(
        "power_cases_unrated",
        unit_text(f"power_cases is 'off_and_on', but {reason} (design note 21 P-19)."),
        PAGE_AERO_COEFFS)]


def _check_envelope_reach(project: Project) -> List[ConsistencyWarning]:
    """An envelope point no loading can produce (#309, owner ruling 2026-09-27).

    * ``envelope_point_unreachable`` -- an entered structural limit or a
      weight/CG case that no loading of the weight database reaches within
      every row's limits, with ballast only inside the fuselage and under the
      10 % credibility gate. The rule: such a point makes the envelope not
      valid, so it is flagged, never silently dropped or ballasted over.
      FLTLOADS still balances the case's entered weight and CG; no assembled
      case carries it. ``baron_58``'s ``fwd regardless`` is the one on a
      shipped fixture.
    * ``case_loading_search_missed`` -- a case with no entered loading that
      the whole-row search cannot produce although a loading with part-filled
      rows does. The case is left out of the deck for the search's reason,
      not the airplane's, so the warning prints a loading that reaches it to
      enter on the case.

    Both read ``mass_distribution.envelope_point_reach``, as the 2.2 case
    table does, so the warning and the document cannot disagree.
    """
    weight = project.weight
    if weight is None or not weight.items:
        return []
    from .mass_distribution import BALLAST_CREDIBLE_FRACTION
    try:
        reach = mass_distribution.envelope_point_reach(project)
    # refusal: no reach to test; WTENV / the loading owner names why
    except (MissingInputError, ValueError):
        return []
    base = [it for it in weight.items if it.kind != MassItemKind.DISCRETIONARY]
    w_base = math.fsum(it.weight_lb for it in base)
    out: List[ConsistencyWarning] = []
    for r in reach:
        what = ("structural limit" if r.kind == "limit" else "weight/CG case")
        head = unit_text(f"The {what} '{r.name}' (", _lb(r.weight_lb, "w"), " at station ",
                         _in(r.xcg), ")")
        if not r.reachable:
            if r.weight_lb < w_base:
                why = unit_text("weighs less than the minimum flight weight (",
                                _lb(w_base, "w"), ")")
            elif r.ballast_lb is None:
                why = unit_text("is reached by no loading within every row's limits, and "
                                "no ballast inside the fuselage closes it")
            else:
                why = unit_text(
                    "needs ", _lb(r.ballast_lb), " of ballast "
                    f"({format_value(100 * (r.ballast_fraction or 0.0), '%')} % of its weight), "
                    f"past the {format_value(100 * BALLAST_CREDIBLE_FRACTION, '%')} % credibility gate")
            span = (unit_text("; at that weight the loadings span stations ",
                              _in(r.fwd_x), " to ", _in(r.aft_x))
                    if r.fwd_x is not None and r.aft_x is not None else unit_text())
            out.append(ConsistencyWarning(
                "envelope_point_unreachable",
                head + " " + why + span + ". An envelope point no loading can produce "
                "makes the envelope not valid: no loads are assessed on a loading "
                "at it, and no assembled case carries it"
                + (" (FLTLOADS balances the entered weight and CG only)"
                   if r.kind == "case" else "")
                + ". Correct the limit or the weight data base (#309).",
                PAGE_WEIGHT_CG))
            continue
        if r.kind != "case" or r.entered:
            continue
        case = next((c for c in weight.cg_cases if c.name == r.name), None)
        if case is None:
            continue
        found = mass_distribution.derive_case_loadings(project, [case])
        if not found or found[0].derivable:
            continue
        if r.fractions is not None:
            rows = ", ".join(f"'{n}' {format_value(f)}" for n, f in r.fractions.items())
            how = unit_text(f"with no ballast; one such loading is {rows} "
                            "(fractions of each row, 1 = whole)")
        else:
            how = unit_text("with ", _lb(r.ballast_lb or 0.0), " of ballast inside the fuselage")
        out.append(ConsistencyWarning(
            "case_loading_search_missed",
            head + " is a loading of the weight data base with part-filled rows, "
            + how + ", but the whole-row search cannot produce it "
            f"({found[0].note}), so no assembled case carries it. Enter the "
            "case's loading (#309).",
            PAGE_WEIGHT_CG))
    return out


def _check_fuselage_override_per_case(project: Project) -> List[ConsistencyWarning]:
    """An entered station table is one table for every mass state (D-63.8).

    ``fuselage_override_varies_by_case``: the project overrides the derived
    fuselage stations, and its FLIGHT loadings differ in body mass by more than
    the reconciliation gate -- so the one entered table is integrated at every
    condition while the loadings say the body carries different pounds. The
    derived table follows the case; an override cannot.
    """
    fm = project.fuselage_mass
    if fm is None or not fm.stations_are_override or project.weight is None:
        return []
    totals = []
    try:
        loadings = mass_distribution.derive_case_loadings(project)
    # refusal: a malformed loading; cg_case_loading_invalid names it
    except ValueError:
        return []                     # a malformed entered loading: named elsewhere
    for ld in loadings:
        if not ld.derivable:
            continue
        totals.append((ld.name, math.fsum(
            it.weight_lb for it in mass_distribution.beam_rows(project, ld.items))))
    if len(totals) < 2:
        return []
    lo = extreme(totals, key=lambda t: t[1], largest=False)
    hi = extreme(totals, key=lambda t: t[1])
    if hi[1] - lo[1] <= mass_distribution.FUSELAGE_GAP_WARN_FRACTION * max(hi[1], 1.0):
        return []
    return [ConsistencyWarning(
        "fuselage_override_varies_by_case",
        "The fuselage stations are an entered override, one table for every "
        + unit_text("condition, but the FLIGHT loadings' body mass runs from ", _lb(lo[1], "w"),
                    f" ('{lo[0]}') to ", _lb(hi[1], "w"), f" ('{hi[0]}'). The derived table follows "
                    "each case's loading; the override cannot. Clear "
                    "`stations_are_override` to integrate each condition at its own mass "
                    "(design note 63 D-63.8)."),
        PAGE_WEIGHT_CG)]


def _check_migration_notes(project: Project) -> List[ConsistencyWarning]:
    """What the schema hop chain had to say about this file, stated once.

    One warning per note on ``Project.migration_notes`` (never persisted): a
    hop that changed an entered value says so -- the v67 hop, deleted at #310,
    named the wing masses it dropped or converted. Saving writes the file at the
    current version and the note is gone, which is what "named once" means.
    """
    return [ConsistencyWarning("migration_note", unit_text(note), PAGE_WEIGHT_CG)
            for note in project.migration_notes]


def _check_gear_carrier(project: Project) -> List[ConsistencyWarning]:
    """The gear's carrier and attachment node (decision G-2).

    * ``gear_carrier_unset`` -- no ``carrier`` on a leg. Ground cases cannot be
      exported without it (the export raises); body-carried and wing-carried gear
      are different load paths, not different labels.
    * ``gear_carrier_mass_disagrees`` -- a leg carried by the ``WING`` whose gear
      mass items are tagged ``fuselage`` (or vice versa): the same structure
      carrying the load but not the weight. It was written for ``dhc8_dash8``,
      whose main gear sits in wing-mounted nacelles with its mass tagged
      ``fuselage``; that fixture was corrected on 2026-08-15 (item re-tagged
      ``wing``, per side at carriage POINT since note 63), so no shipped
      fixture fires it now and the guard holds the line.
    * ``gear_attach_missing`` -- ``carrier`` stated but ``attach`` left at the
      origin. ``(0, 0, 0)`` is not a trunnion; it is the default nobody replaced.
    * ``gear_attach_off_the_wing`` -- a ``WING``-carried leg whose ``attach`` is
      outside the planform: at or inboard of the centreline, outboard of the tip,
      or forward/aft of the chord at its butt line. Loud, in the style of the T1
      planform validator, because the export transfers the contact-patch reaction
      to this point and a point off the surface is a lever arm into thin air.

    The third guard G-2 owes -- **the transfer preserves resultants about the CG**,
    gated exactly at ``rel_tol 1e-12`` -- belongs with the transfer itself and
    lands with the ground export, not with these input checks.
    """
    geom = project.geometry
    lg = geom.landing_gear if geom is not None else None
    if lg is None:
        return []
    out: List[ConsistencyWarning] = []
    legs = (("main", lg.main_gear), ("nose", lg.nose_gear))
    unset = [name for name, g in legs if g.carrier is None]
    if unset:
        out.append(ConsistencyWarning(
            "gear_carrier_unset",
            unit_text("No carrier stated for the " + " and ".join(unset) + " gear. Ground "
            "cases cannot be exported without it: a wing-carried reaction relieves "
            "or reverses inboard wing bending and reaches the fuselage only through "
            "the carry-through, so applying it to the body beam over-loads the "
            "fuselage and hides a real wing sizing case (decision G-2)."),
            PAGE_CONFIGURATION))
    items = project.weight.items if project.weight is not None else []
    gear_items = [it for it in items if "gear" in it.name.strip().lower()]
    if gear_items:
        tagged_wing = any(it.component == MassComponent.WING for it in gear_items)
        tagged_body = any(it.component == MassComponent.FUSELAGE for it in gear_items)
        for name, g in legs:
            if g.carrier == GearCarrier.WING and tagged_body and not tagged_wing:
                out.append(ConsistencyWarning(
                    "gear_carrier_mass_disagrees",
                    unit_text(f"The {name} gear is carried by the WING, but its mass rows are "
                    "tagged as fuselage mass: the same structure carries the load "
                    "but not the weight. Re-tag the gear items "
                    "MassComponent.WING, or correct the carrier (decision G-2)."),
                    PAGE_WEIGHT_CG))
    from .derived_geometry import require_integrable_planform
    wing = project.geometry.by_name("wing") if project.geometry is not None else None
    if wing is not None:
        # The chord test below interpolates both edges, which divides by the
        # butt-line difference of the segment it lands on. A warnings producer
        # renders on every page and must never be the thing that takes one down,
        # so a planform still being typed simply has no gear placement to check
        # yet (#71) -- the same posture `_wing_geometry_area_sqft` takes.
        try:
            require_integrable_planform(wing)
        # refusal: a half-entered wing has no gear placement to check yet
        except ValueError:
            wing = None
    for name, g in legs:
        if g.carrier != GearCarrier.WING or wing is None or not wing.leading_edge:
            continue
        x, y, _ = g.attach
        if (x, y) == (0.0, 0.0):
            continue                      # the unset-attach case, reported below
        tip_y = max(p[1] for p in wing.leading_edge)
        why = unit_text()
        if abs(y) < 1e-9:
            why = unit_text("on the centreline, where there is no wing structure to carry it")
        elif abs(y) > tip_y + 1e-9:
            why = unit_text("outboard of the tip (butt line ", _in(tip_y), ")")
        else:
            le = interp_x(wing.leading_edge, abs(y))
            te = interp_x(wing.trailing_edge, abs(y))
            if not (min(le, te) - 1e-9 <= x <= max(le, te) + 1e-9):
                why = unit_text("outside the chord at butt line ", _in(abs(y)), " (",
                                _in(min(le, te)), " to ", _in(max(le, te)), ")")
        if why:
            out.append(ConsistencyWarning(
                "gear_attach_off_the_wing",
                unit_text(f"The {name} gear is carried by the WING but its attachment node (",
                          _in(x), ", ", _in(y), ") is ") + why
                + (". The export transfers the "
                   "contact-patch reaction to this point and resolves it onto the "
                   "wing loads reference axis (G-2/G-12)."),
                PAGE_CONFIGURATION))
    for name, g in legs:
        if g.carrier is not None and tuple(g.attach) == (0.0, 0.0, 0.0):
            out.append(ConsistencyWarning(
                "gear_attach_missing",
                unit_text(f"The {name} gear states a carrier but no attachment node -- "
                "attach is still (0, 0, 0), which is the airplane's origin, not a "
                "trunnion. The export transfers the contact-patch reaction to this "
                "point, so the lever arm would be the whole fuselage (G-2/G-12)."),
                PAGE_CONFIGURATION))
    return out


def _check_flap_slipstream(project: Project) -> List[ConsistencyWarning]:
    """The 23.457(b) slipstream geometry entered with nothing to drive it (#83).

    ``flap_slipstream_skipped`` -- the Flap Loads page collects the slipstream
    band's geometry (AF, the nacelle/fuselage frontal area; BLPROP, the engine
    butt line) but the slipstream term itself needs the engine record's takeoff
    power and propeller diameter. With no such record the term is skipped: since
    #85 that is not merely a factor left unprinted but a **delivered case that
    does not exist**, so the flap and its attachments are sized on the
    gust-combined load alone. The manual's own example prints x1.407 (Ref 1
    Appendix A p201), so the omission is first-order.

    The predicate fires only when the geometry *was* entered, which is the
    evidence that a slipstream was intended. That is deliberate, and it is what
    keeps the check silent on airplanes with no propeller: ``EngineType`` has no
    jet member today, so ``concept_regional_jet``'s turbofans are recorded as
    TURBOPROP with a zero propeller diameter and are indistinguishable from an
    unentered piston record by engine type alone. A turbofan airplane leaves AF
    and BLPROP at zero and stays silent here; the schema gap is filed
    separately. The cost of that choice is stated plainly: an airplane that
    enters neither AF nor BLPROP and has no engine record still gets the
    understated load without a warning.

    The condition is read from :func:`sloads.modules.flap.slipstream_is_available`
    -- the module's own skip condition -- so this check cannot drift away from
    the behaviour it describes.
    """
    inp = project.flap_loads
    if inp is None:
        return []
    if inp.nacelle_frontal_area_sqft <= 0 and inp.engine_butt_line_in == 0:
        return []
    from .modules.flap import slipstream_is_available
    if slipstream_is_available(project):
        return []
    eng = project.engine
    if eng is None:
        missing = "no engine has been entered at all"
    else:
        gaps = []
        if not (eng.takeoff_hp or eng.max_cont_hp):
            gaps.append("takeoff (or max-continuous) power")
        if not eng.prop_diameter_in:
            gaps.append("propeller diameter")
        missing = "the engine record states no " + " and no ".join(gaps)
    return [ConsistencyWarning(
        "flap_slipstream_skipped",
        unit_text("No slipstream effect included as engine location not set — see page "
        "Engine Mount Loads. The FAR 23.457(b) propeller-slipstream case is "
        f"skipped because {missing}, so the flap is sized on the gust-combined "
        "load alone. The slipstream band geometry entered here (AF, BLPROP) is "
        "read for nothing until then. On the manual's own example the slipstream "
        "raises the flap load by x1.407 (Ref 1 Appendix A p201), so this is a "
        "first-order omission, not a rounding one."),
        PAGE_FLAP)]


def _check_derive_overrides(project: Project) -> List[ConsistencyWarning]:
    """Typed-and-disagreeing collapsed-override pairs (note 36, gate G-OV-6).

    The OV-1 contract is blank-derives / typed-overrides, so a typed value that
    disagrees with its owner is *legal* -- these warn, they never correct:

    * ``aileron_deflection_mismatch`` -- ``select_input.full_down_aileron_deg``
      vs ``aileron_loads.down_deflection_deg`` (C210-38: the 23.349(b) torsion
      and the aileron loads each read their own copy).
    * ``engine_mass_row_mismatch`` -- a typed engine/prop weight or CG against
      the weight-database row its ``*_mass_item`` selector names (OV-7; a
      disagreement as ``cross_check.cross_check_disagrees`` judges it, #243). A selector naming **no** row is refused by
      name in the calc (``engine.selected_mass_row``), not warned here -- the
      C210-21 split between a wrong linkage and a disagreeing override.
    * ``engine_load_factor_mismatch`` -- a typed ``limit_load_factor`` (LIMNZ)
      against the airplane's 23.337 n1 it derives from when blank (#331).
    * ``engine_mass_row_unlinked`` -- an engine whose ``*_mass_item`` selector
      is blank while the weight data base holds a row that names an engine or
      a propeller (#384): the mount is then sized to a typed mass nothing
      reconciles, which is how ``concept_regional_jet`` sat 150 lb an engine
      apart for two releases. Advisory -- a name is a hint, never a link.
    * ``gear_mass_row_mismatch`` -- a typed leg weight against the half-pair
      (main) or total (nose) of the rows tagged ``gear`` for that leg
      (``gear_loads.derived_leg_weight``, #384; the ATR typed 525 beside a
      1,250 lb row, the Baron both legs as one).
    * ``gear_mass_row_unlinked`` -- a leg with no ``gear``-tagged row while a
      weight row names the gear (#384): the leg's free body closes on a typed
      number the data base cannot check, or stays open with the mass sitting in
      the data base untagged.

    * ``htail_station_mismatch`` / ``vtail_station_mismatch`` -- a typed 50 %
      MAC station (``xt50`` / ``xv50``) whose distance from the 25 % station is
      not a quarter of the drawn tail's mean chord (#493). A tail with no drawn
      outline has nothing to compare.

    ``gross_weight`` vs MTOW keeps its existing ``mtow_representation_drift``
    warning (:func:`_check_weight_case_model`).
    """

    out: List[ConsistencyWarning] = []
    si, ail = project.select_input, project.aileron_loads
    if (si is not None and ail is not None and si.full_down_aileron_deg
            and ail.down_deflection_deg
            and cross_check_disagrees(si.full_down_aileron_deg, ail.down_deflection_deg,
                                      lambda v: format_value(v, 'deg'))):
        out.append(ConsistencyWarning(
            "aileron_deflection_mismatch",
            unit_text(f"SELECT's full-down aileron is {format_value(si.full_down_aileron_deg, 'deg')} deg but the "
            f"aileron's own down-deflection limit is {format_value(ail.down_deflection_deg, 'deg')} deg. "
            "Both reach the calc -- the 23.349(b) steady-roll torsion scores the "
            "first, the aileron loads the second. Blank the SELECT field to derive "
            "it from the aileron (note 36), or confirm the difference is intended."),
            PAGE_FLIGHT))

    # A typed elevator/rudder area that disagrees with its own hinge halves
    # (#95, C210-5): SELECT reads SE/ST and (SEFWDHL + 0.5*SEAFTHL)/(ST -
    # SEAFTHL) independently, so an SE != fwd + aft entry hands each formula
    # its own view of one surface. Blank SE/SR derives as the sum
    # (select.derived_elevator_area / derived_rudder_area); a typed
    # disagreement is legal and warned here, never corrected.
    ti, vt = project.tail_loads, project.vtail_loads
    for code, what, total, fwd, aft in (
        ("elevator_area_mismatch", "elevator area SE",
         ti.elevator_area_sqft if ti else 0.0,
         ti.elevator_fwd_hinge_sqft if ti else 0.0,
         ti.elevator_aft_hinge_sqft if ti else 0.0),
        ("rudder_area_mismatch", "rudder area SR",
         vt.rudder_area_sqft if vt else 0.0,
         vt.rudder_fwd_hinge_sqft if vt else 0.0,
         vt.rudder_aft_hinge_sqft if vt else 0.0),
    ):
        halves = fwd + aft
        # Tolerance 1 % relative: the Appendix A ga6 inputs themselves carry
        # manual rounding (SE 16.403 vs 16.431, SR 5.236 vs 5.200 -- 0.2 %/
        # 0.7 %), and a warning that fires on the oracle's own printed data
        # calls the manual wrong. Past 1 % the entry is a data error, not
        # rounding.
        if total and halves and abs(total - halves) > 0.01 * max(abs(total), abs(halves)):
            out.append(ConsistencyWarning(
                code,
                unit_text(f"The typed {what} is ", _sqft(total), " but its hinge halves sum "
                          "to ", _sqft(fwd), " + ", _sqft(aft), " = ", _sqft(halves), ". Both reach SELECT "
                          "as views of one surface. Blank the total to derive it from "
                          "the halves (#95), or fix whichever is wrong."),
                PAGE_CONFIGURATION))

    # A typed wing-control area against the drawn control (design note 69
    # D-69.7/D-69.8): AILERON's SAFWD + SAAFT is one aileron and FLAPLOAD's SF
    # one flap, each a collapsed override of the ``aileron`` / ``flap``
    # surface's one-side area (tail_geometry.control_surface_areas, the one
    # integrator). The band is the field's own (D-69.10, read from the
    # registry), the hinge-halves 1 % above: the Appendix A airplane's printed
    # inputs sit 0.2 % off its drawn planform.
    from . import field_registry as fr
    from .tail_geometry import control_surface_areas
    ail, fl = project.aileron_loads, project.flap_loads
    for code, what, path, typed_sqft, control, program in (
        ("aileron_area_mismatch", "aileron area SAFWD + SAAFT",
         "aileron_loads.area_fwd_hinge_sqft",
         (ail.area_fwd_hinge_sqft + ail.area_aft_hinge_sqft) if ail else 0.0,
         "aileron", "AILERON"),
        ("flap_area_mismatch", "flap area SF", "flap_loads.flap_area_one_side_sqft",
         fl.flap_area_one_side_sqft if fl else 0.0, "flap", "FLAPLOAD"),
    ):
        if not typed_sqft:
            continue
        try:
            areas = control_surface_areas(project, control)
        # refusal: a control that does not integrate is refused by name elsewhere
        except ValueError:
            continue
        if areas is None or not areas.one_side_sqft:
            continue
        drawn_sqft = areas.one_side_sqft
        entry = fr.entry(path)
        band = entry.band if entry is not None and entry.band else CROSS_CHECK_REL
        if cross_check_disagrees(typed_sqft, drawn_sqft,
                                 lambda v: format_value(v, 'ft^2'), rel=band):
            out.append(ConsistencyWarning(
                code,
                unit_text(f"The typed {what} is ", _sqft(typed_sqft), " but the drawn "
                          f"{control} surface integrates to ", _sqft(drawn_sqft),
                          f" one side ({format_value(abs(typed_sqft - drawn_sqft) / drawn_sqft * 100, '%')} % "
                          f"apart, band {format_value(band * 100, '%')} %). {program} reads the typed value. "
                          "Blank it to derive from the drawn surface (design note 69), or fix "
                          "whichever is wrong."),
                PAGE_CONFIGURATION))

    # A typed 50 % MAC station against the drawn tail (#493). The 25 % station
    # is already held to the outline (tail_geometry.validate_tail_planform);
    # nothing held the 50 % one, so a tail load could be sized on one arm and
    # applied on another. Same band: PLANFORM_TOLERANCE of the mean chord.
    from .tail_geometry import HTAIL, PLANFORM_TOLERANCE, VTAIL, boundary_derived_scalars
    for code, component, what, x25_name, x50_name, x25, x50 in (
        ("htail_station_mismatch", HTAIL, "horizontal tail", "xt25", "xt50",
         ti.xt25 if ti else 0.0, ti.xt50 if ti else 0.0),
        ("vtail_station_mismatch", VTAIL, "vertical tail", "xv25", "xv50",
         vt.xv25 if vt else 0.0, vt.xv50 if vt else 0.0),
    ):
        if not x50:
            continue
        try:
            drawn = boundary_derived_scalars(project, component)
        # refusal: an outline that does not integrate is refused by name elsewhere
        except ValueError:
            continue
        if x50_name not in drawn:
            continue
        quarter = drawn[x50_name] - drawn[x25_name]
        entered = x50 - (x25 or drawn[x25_name])
        if abs(entered - quarter) > PLANFORM_TOLERANCE * 4.0 * quarter:
            out.append(ConsistencyWarning(
                code,
                unit_text(f"The typed 50 % MAC station of the {what} ({x50_name}) is ",
                          _in(entered), " aft of its 25 % station, but a quarter of the drawn "
                          "tail's mean chord is ", _in(quarter), ". Tail loads are sized on the "
                          "typed station and applied on the drawn tail, so the two act on "
                          f"different arms. Blank {x50_name} to derive it (",
                          _in(drawn[x50_name]), "), or fix whichever is wrong (#493)."),
                PAGE_CONFIGURATION))

    from .modules.engine import engine_name
    for i, eng in enumerate(project.engines):
        label = engine_name(i, eng)
        for which, selector, weight_lb, cg in (
            ("engine", eng.engine_mass_item, eng.engine_weight_lb, eng.engine_cg),
            ("prop", eng.prop_mass_item, eng.prop_weight_lb, eng.prop_cg),
        ):
            if not selector or project.weight is None:
                continue
            row = next((r for r in project.weight.items
                        if same_name(r.name, selector)), None)
            if row is None:
                continue  # the calc refuses this by name; nothing to compare
            drift: List[UnitText] = []
            if weight_lb and cross_check_disagrees(weight_lb, row.weight_lb,
                                                   lambda v: format_value(v, 'lb')):
                drift.append(unit_text("weight ", _lb(weight_lb, "w"), " vs the row's ",
                                       _lb(row.weight_lb, "w")))
            if any(cg) and any(cross_check_disagrees(a, b, lambda v: format_value(v, 'in'))
                               for a, b in zip(cg, (row.x, row.y, row.z))):
                drift.append(unit_text("CG (", _in(cg[0]), ", ", _in(cg[1]), ", ", _in(cg[2]),
                                       ") vs the row's (", _in(row.x), ", ", _in(row.y), ", ",
                                       _in(row.z), ")"))
            if drift:
                out.append(ConsistencyWarning(
                    "engine_mass_row_mismatch",
                    f"{label}: the typed {which} " + UnitText.join(" and ", drift)
                    + f" disagree with weight-database row '{row.name}' named by "
                    f"{which}_mass_item. The typed value governs -- blank it to "
                    "derive from the row (note 36 OV-7), or fix the row.",
                    PAGE_ENGINE))

    # #384: a blank selector beside a row that, by its name, is the engine or
    # the propeller. Advisory: the name is the hint, the selector is the link.
    if project.weight is not None and project.weight.items:
        names = [r.name.casefold() for r in project.weight.items]
        for i, eng in enumerate(project.engines):
            label = engine_name(i, eng)
            for which, selector, hint in (("engine", eng.engine_mass_item, "engine"),
                                          ("prop", eng.prop_mass_item, "prop")):
                if selector:
                    continue
                hinted = [r.name for r, n in zip(project.weight.items, names) if hint in n]
                if hinted:
                    out.append(ConsistencyWarning(
                        "engine_mass_row_unlinked",
                        unit_text(f"{label}: {which}_mass_item is blank, but the weight data base "
                        f"has {len(hinted)} row(s) that name a{'n' if hint == 'engine' else ''} "
                        f"{hint} ({', '.join(repr(n) for n in hinted[:3])}"
                        f"{', ...' if len(hinted) > 3 else ''}). The mount is sized to the "
                        f"typed {which} mass, which nothing reconciles against the data base; "
                        "select the row so the two are one number (note 36 OV-7)."),
                        PAGE_ENGINE))

    # #384: the leg weight the gear free body closes on (G-12a) against the
    # rows tagged for that leg -- the typed value governs, blank derives.
    lg = project.geometry.landing_gear if project.geometry is not None else None
    if lg is not None and project.weight is not None and project.weight.items:
        from .gear_loads import derived_leg_weight
        gear_named = [r.name for r in project.weight.items if "gear" in r.name.casefold()]
        for leg_name, leg in (("main", lg.main_gear), ("nose", lg.nose_gear)):
            derived = derived_leg_weight(project, leg_name)
            typed_lb = leg.weight_lb
            if derived is not None and typed_lb and cross_check_disagrees(
                    typed_lb, derived, lambda v: format_value(v, 'lb')):
                what = ("half the MAIN-tagged rows' total" if leg_name == "main"
                        else "the NOSE-tagged rows' total")
                out.append(ConsistencyWarning(
                    "gear_mass_row_mismatch",
                    unit_text(f"The typed {leg_name} leg weight is ", _lb(typed_lb, "w"), " but "
                              f"{what} in the weight data base is ", _lb(derived, "w"), ". The "
                              "gear report's free body closes on the typed value; blank it to derive "
                              "from the rows (#384), or fix the rows."),
                    PAGE_CONFIGURATION))
            elif derived is None and gear_named:
                out.append(ConsistencyWarning(
                    "gear_mass_row_unlinked",
                    unit_text(f"No weight row is tagged gear = {leg_name}, but the data base names the "
                    f"gear ({', '.join(repr(n) for n in gear_named[:3])}). Tag the row(s) so "
                    f"the {leg_name} leg's free body mass derives from the data base (#384)"
                    + (" rather than from the typed value nothing checks."
                       if typed_lb else "; until then that free body stays open (G-12a).")),
                    PAGE_WEIGHT_CG))

    # A typed LIMNZ that disagrees with the airplane's own n1 (#331): the
    # engine-mount cases scale condition A to LIMNZ (note 66 D-66.4), so a
    # disagreement loads the whole airplane at a factor its V-n does not fly.
    # Blank LIMNZ derives from this same n (C210-41).
    from .modules.engine import engine_name
    typed = [(engine_name(i, eng), eng.limit_load_factor)
             for i, eng in enumerate(project.engines)
             if eng.limit_load_factor]
    if typed and project.speeds is not None:
        from .modules.structural_speeds import design_speed_values
        try:
            n1 = design_speed_values(project, project.speeds).n
        # refusal: STRSPEED refuses; there is no n1 to compare LIMNZ against
        except (ValueError, KeyError):
            n1 = None
        for label, limnz in typed:
            if n1 is not None and cross_check_disagrees(
                    limnz, n1, format_value):
                out.append(ConsistencyWarning(
                    "engine_load_factor_mismatch",
                    unit_text(f"{label}: the typed limit load factor (LIMNZ) is "
                    f"{format_value(limnz)} g but the airplane's 23.337 limit "
                    f"maneuver load factor n1 is {format_value(n1)} g. The "
                    "engine-mount cases scale condition A to LIMNZ, so they "
                    "load the whole airplane at a factor its V-n does not "
                    "fly. Blank LIMNZ to derive it from n1, or enter the "
                    "airplane's declared limit as the speeds' chosen n (#331)."),
                    PAGE_ENGINE))
    return out


def _check_ttail_induced_roll(project: Project) -> List[ConsistencyWarning]:
    """The T-tail induced rolling moment's two stated limits (note 51 §9).

    D-51.7's horizontal-tail check retired at D-51.7a (#334): the horizontal
    tail now carries the moment (D-51.12), so there is no assumption left to
    check.

    * ``ttail_induced_roll_mach`` -- D-51.8: AC 23-9's method "does not include
      the effects of compressibility" (¶5a p4); above
      :data:`~sloads.constants.AC23_9_MACH_WARN` the subcase is warned.
    * ``ttail_htail_dihedral`` -- D-51.8: nor dihedral, which at 6 deg "can
      increase the stabilizer rolling moment by 50 %". Any entered dihedral on
      a T-tail is warned; the moment is not scaled, since the AC gives no method.

    * ``ttail_induced_roll_unchecked`` -- #344: the spanwise build refused its
      input, so the per-case Mach check above could not run. Stated with the
      refusal rather than going silent -- the check that exists to flag must
      not switch itself off. A ``MissingInputError`` (no chain yet) is silent.

    Read from ``tail_span``'s own records, so the warning and the result that
    states the same number cannot disagree. The dihedral warning reads the
    entered field (``tail_geometry.htail_dihedral_deg``), so it does not wait
    on a resolved fin condition. Silent off a T-tail. The build costs 0.15 s on
    the ATR (2026-10-04) -- the whole of ``consistency_warnings`` -- so it is
    not memoised.
    """
    from .constants import AC23_9_MACH_WARN
    from .tail_geometry import htail_dihedral_deg, is_t_tail

    if not is_t_tail(project):
        return []
    from .modules.tail_span import build_tail_span
    out: List[ConsistencyWarning] = []
    try:
        vtails = build_tail_span(project)["vtail"]
    except MissingInputError:   # refusal: no spanwise chain yet -- nothing to check per case
        vtails = []
    except ValueError as exc:   # refusal: stated, not swallowed (#344)
        vtails = []
        out.append(ConsistencyWarning(
            "ttail_induced_roll_unchecked",
            unit_text(f"The T-tail induced rolling moment checks could not run: the spanwise "
            f"tail build refused its input ({exc}). Whether the moment's Mach is "
            "inside AC 23-9's method is unknown until that input is corrected "
            "(design note 51 §9)."),
            PAGE_TAIL))
    for r in vtails:
        t = r.tip_transfer
        if t is None or t.induced is None:
            continue
        i = t.induced
        if i.mach > AC23_9_MACH_WARN:
            out.append(ConsistencyWarning(
                "ttail_induced_roll_mach",
                unit_text(f"{r.case}: the AC 23-9 induced rolling moment is formed at Mach "
                f"{format_value(i.mach)}, above {format_value(AC23_9_MACH_WARN)}. The method has no "
                "compressibility effect (AC 23-9 ¶5a p4); a rational analysis is "
                "the upgrade (design note 51 D-51.8)."),
                PAGE_TAIL))
    dihedral = htail_dihedral_deg(project)
    if dihedral > 0.0:
        out.append(ConsistencyWarning(
            "ttail_htail_dihedral",
            unit_text(f"The T-tail's horizontal stabilizer has {format_value(dihedral, 'deg')} deg of dihedral "
            "entered. AC 23-9's induced rolling moment has no dihedral effect, and "
            "6 deg can raise it by 50 % (¶5a p4); the delivered moment is not "
            "scaled for it (design note 51 D-51.8)."),
            PAGE_TAIL))
    return out


def _check_flap_ng_fallback(project: Project) -> List[ConsistencyWarning]:
    """``flap_ng_fallback`` -- FLAPLOAD's gust factor NG fell back to 0 (#361).

    ``flap.resolved_ng`` promised this check for as long as the fallback has
    existed, and none was written, so a project with a blank NG and no
    flaps-down coefficient set (the ATR fixture) delivered the gust at VF
    condition at NG = 0 in silence. On that airplane the 2g condition at VF
    governs either way; on another it need not.
    """
    from .modules.flap import ng_fallback_reason

    reason = ng_fallback_reason(project)
    if reason is None:
        return []
    return [ConsistencyWarning("flap_ng_fallback", unit_text(f"Flap loads: {reason}."), PAGE_FLAP)]


def _check_input_not_entered(project: Project) -> List[ConsistencyWarning]:
    """``input_not_entered`` -- #538: an empty wing table or an optional section
    the project lacks, stated on the page that enters it. The sentences are
    :func:`sloads.input_statements.input_statements`'; the deck header and the
    case index print the same ones."""
    from .input_statements import CODE, input_statements

    return [ConsistencyWarning(CODE, unit_text(statement.sentence), statement.page)
            for statement in input_statements(project)]


def _check_zero_never_a_value(project: Project) -> List[ConsistencyWarning]:
    """``zero_never_a_value`` -- design note 93 D-93.4. A project with such a
    zero still opens and each page still runs; the page says what to fix, and
    the package, the deck and the printed report refuse until it is."""
    from .field_registry import zero_refusals

    return [ConsistencyWarning("zero_never_a_value", unit_text(f"{sentence}."), row.page)
            for row, sentence in zero_refusals(project)]


def _check_chosen_values_replaced(project: Project) -> List[ConsistencyWarning]:
    """``chosen_value_replaced`` -- an entered design value the minimums replaced
    (#477). The delivery is at the design value; the entry is what the user
    believes it is at."""
    speeds = project.speeds
    if speeds is None:
        return []
    from .modules.structural_speeds import design_speed_values, replaced_entries

    try:
        ds = design_speed_values(project, speeds)
    # refusal: STRSPEED refuses; the Design Speeds page names why
    except (ValueError, KeyError):
        return []
    return [ConsistencyWarning("chosen_value_replaced", unit_text(f"Design speeds: {sentence}."),
                               PAGE_STRUCTURAL_SPEEDS)
            for sentence in replaced_entries(speeds, ds)]


def _check_windmill_drag_cd(project: Project) -> List[ConsistencyWarning]:
    """``windmill_drag_cd_range`` -- an entered windmilling disc drag
    coefficient out of its range (#343).

    Not positive: the balanced one-engine-out cases refuse it by name
    (``one_engine_out.entered_windmill_cd``); warned here too so the engine page
    says so before a deck is asked for -- the ``tail_cp_station_unset`` shape.
    Above the Glauert bound: legal, since it only adds drag at the failed hub,
    but the manual (Ch 11 p88) says the drag "can not be more than" the bound,
    so a larger entry is most likely a slip; delivered as entered, warned with
    both numbers.
    """
    from .modules.engine import engine_name
    from .modules.one_engine_out import GLAUERT_DISC_CD_BOUND

    out: List[ConsistencyWarning] = []
    for i, eng in enumerate(project.engines):
        cd = eng.windmill_drag_cd
        if cd is None:
            continue
        label = engine_name(i, eng)
        if cd <= 0.0:
            out.append(ConsistencyWarning(
                "windmill_drag_cd_range",
                unit_text(f"{label}: the windmilling disc drag coefficient is {format_value(cd)}. "
                "A windmilling propeller drags, so it must be positive -- a negative "
                "one is a forward thrust at the failed hub, zero is no drag. The "
                "one-engine-out cases refuse it. Enter the propeller's own value, or "
                f"blank it to deliver the Glauert bound {format_value(GLAUERT_DISC_CD_BOUND)}."),
                PAGE_ENGINE))
        elif cd > GLAUERT_DISC_CD_BOUND:
            out.append(ConsistencyWarning(
                "windmill_drag_cd_range",
                unit_text(f"{label}: the windmilling disc drag coefficient {format_value(cd)} is above "
                f"the Glauert bound {format_value(GLAUERT_DISC_CD_BOUND)}, which the manual "
                "(Ch 11 p88) says the drag can not be more than. It is delivered as "
                "entered, a larger drag at the failed hub than the method allows -- "
                "check the entry against the propeller maker's data."),
                PAGE_ENGINE))
    return out


def _check_windmill_drag_bound(project: Project) -> List[ConsistencyWarning]:
    """``windmill_drag_bound`` -- a turboprop's failed propeller drags at the
    Glauert bound because no ``windmill_drag_cd`` is entered (design note 74
    Q1 (a), review A-3).

    The bound is ONENGOUT's fixed-pitch disc (C_D,disc 0.50, Ch 11 p88). A
    turboprop's pitch control holds the windmilling drag far below it, so the
    warning states the bound's drag against the live engine's thrust and its
    drag power against the engine's rating, at the 23.367(a)(1) case, and names
    the input that replaces it. Silent where ONENGOUT does not run.
    """
    from .modules.one_engine_out import drag_power_ratio, engine_thrust_and_drag, vtail_cases

    if project.one_engine_out is None:
        return []
    try:
        cases = vtail_cases(project)
    # refusal: ONENGOUT refuses; its own page names why
    except (MissingInputError, ValueError):
        return []
    out: List[ConsistencyWarning] = []
    for fc in cases:
        eng = project.engines[fc.engine_index]
        if (fc.load_case.far_reference != "23.367(a)(1)" or not eng.is_turboprop
                or fc.stands_in_for is not None
                or fc.inputs.windmill_cd is not None):
            continue
        thrust = engine_thrust_and_drag(fc.inputs)[0]
        out.append(ConsistencyWarning(
            "windmill_drag_bound",
            unit_text(f"{fc.title}: the failed propeller drags ",
                      _lbf(fc.summary.windmill_drag_lb), " at the windmill peak, the "
                      f"Glauert bound (no windmill_drag_cd entered) -- "
            f"{format_value(fc.summary.windmill_drag_lb / thrust)} times the live engine's "
            f"thrust, and a drag power {format_value(drag_power_ratio(fc.inputs))} times the "
            "engine's rated shaft power. The bound is a fixed-pitch disc; a turboprop's "
            "pitch control holds its windmilling drag well below it. The loads are "
            "conservative; enter the propeller maker's windmilling disc drag "
                      "coefficient to replace the bound."),
            PAGE_ENGINE))
    return out


def _check_inertia_basis(project: Project) -> List[ConsistencyWarning]:
    """Whose inertia the tail loads use (design note 86 D-86.9, #487).

    * ``entered_inertia_ignored`` -- a yaw inertia is entered and the basis is
      ``distributed``, which always calculates it (owner's ruling 2026-12-27);
    * ``inertia_rod_fallback`` -- a FLIGHT case whose loading cannot be derived takes
      the rod estimate on the distributed basis (Q4).
    """
    from .airplane_inertia import ignored_entries, rod_fallbacks

    try:
        entered = ignored_entries(project)
        rods = rod_fallbacks(project)
    # refusal: no weight items, or a loading refused; the analyses name it
    except (MissingInputError, ValueError):
        return []
    out = [ConsistencyWarning(
        "entered_inertia_ignored",
        unit_text(f"{path} is entered ({format_value(value, 'slug-ft^2')} slug-ft^2) and is not "
                  "used: weight.inertia_basis is distributed, so the yaw inertia is calculated "
                  "for each payload case. Clear it, or set the basis to rod_estimate."),
        PAGE_WEIGHT_CG if path.startswith("geometry") else PAGE_ONE_ENGINE_OUT)
        for path, value in entered]
    if rods:
        names = ", ".join(f"'{r.case}'" for r in rods)
        out.append(ConsistencyWarning(
            "inertia_rod_fallback",
            unit_text(f"The loading of FLIGHT case {names} cannot be derived from the weight items, "
                      "so its tail loads use the original program's rod estimate of the "
                      "airplane's inertia, not the distributed mass model's. Enter the "
                      "case's loading to replace it."),
            PAGE_WEIGHT_CG))
    return out


def _check_oei_not_recovered(project: Project) -> List[ConsistencyWarning]:
    """``oei_case_not_recovered`` -- a 23.367 speed the regulation requires that
    did not recover within the simulated time (#333 ruling 2).

    Such a case reaches no envelope, distribution or deck (OR-174): its load
    is where the integration stopped, not a design load. Without this warning
    the only trace was a line in the one-engine-out section, and a required
    speed was absent with nothing said. Named with the same numbers the deck's
    record carries (``engine_out_cases.unrecovered_detail``) and the fix.
    Silent where ONENGOUT does not run. The marches are
    ONENGOUT's own, held once per resolution scope (``_vtail_cases``).
    """
    from .modules.balance.engine_out_cases import ENGINE_OUT_PREFIX, unrecovered_detail
    from .modules.one_engine_out import vtail_cases

    if project.one_engine_out is None:
        return []
    try:
        cases = vtail_cases(project)
    # refusal: ONENGOUT refuses; its own page names why
    except (MissingInputError, ValueError):
        return []
    out = [ConsistencyWarning(
        "oei_case_not_recovered",
        f"{ENGINE_OUT_PREFIX} — {fc.load_case.label}{fc.engine_label}: "
        + unit_text(fc.loading_note + " Check the rudder power at that loading."),
        PAGE_ONE_ENGINE_OUT) for fc in cases
        if fc.recovered and fc.not_recovered_at and fc.stands_in_for is None]
    return out + [ConsistencyWarning(
        "oei_case_not_recovered",
        f"{ENGINE_OUT_PREFIX} — {fc.load_case.label}{fc.engine_label}"
        f"{unrecovered_detail(fc)}, with "
        + unit_text(_lbf(fc.summary.max_tail_load_lb)) + " on the fin: the yaw "
        "transient did not recover within the "
        "simulated time, so this 23.367 case delivers no load -- it is stated in "
        "the one-engine-out section and the deck's record of conditions not "
        "assembled. "
        + ("The speed is VS standing in for the minimum control speed; enter the "
           "cited VMC, which is the speed the regulation names. "
           if fc.load_case.label == "VS" else "")
        + "If the speed is right, check the rudder power.",
        PAGE_ONE_ENGINE_OUT) for fc in cases if not fc.recovered]


def _check_balance_feasibility(project: Project) -> List[ConsistencyWarning]:
    """``balance_infeasible`` -- a delivered condition whose balanced tail state
    is past the elevator stop, the stabiliser travel, the tail stall or an
    entered fin stall (design note 73 D-73.9, review A-2). A flag on a state the
    regulation prescribes (``feasibility.is_prescribed``) is stated in the report
    and the deck and raises no warning here: it is not an input to correct.

    The case is still delivered and still governs where it does (Q6): the flag
    says the state is one the airplane cannot reach, so the load is the
    method's, not a flyable condition's. One warning per condition, carrying
    SELECT's own flag text (``select.stamp_feasibility``, the one owner).
    Silent where SELECT cannot run; its own page names why.
    """
    from .feasibility import FLAG_PREFIX, is_prescribed
    from .modules.select import default_critical

    try:
        critical = default_critical(project)
    # refusal: SELECT refuses; its own page names why
    except (MissingInputError, ValueError):
        return []
    out = []
    for c in critical.conditions:
        flags = [f for f in c.feasibility if not is_prescribed(f)]
        if flags:
            out.append(ConsistencyWarning(
                "balance_infeasible",
                unit_text(f"{c.component} {c.label} (V-n case {c.case}): " + "; ".join(
                    f.removeprefix(FLAG_PREFIX).strip() for f in flags)
                + ". The case is delivered as computed and flagged in the report and the deck."),
                PAGE_TAIL))
    return out


def consistency_warnings(project: Project) -> List[ConsistencyWarning]:
    """All input-consistency warnings for ``project`` (each tagged with its page).

    Pages do **not** filter this themselves: ``app_shell.components.page_header``
    is the only consumer and renders the subset tagged for the step key it
    already holds (#82). The ``page`` tag is a ``sloads.workflow.STEPS``
    key -- ``weight_mass``, ``flap_loads`` -- guarded by
    ``tests/test_validation.py::test_every_warning_targets_a_real_page``.
    """
    from .resolution import resolution_scope

    # The checks that run an analysis share one resolution of its inputs (#452).
    # A tank that cannot be used is named, and the rest is checked without it: the
    # pages a tank is corrected on must open while it is wrong (#111).
    checked = usable(project)
    with resolution_scope(checked):
        return _check_fuel_tanks(project) + _consistency_warnings(checked)


def _check_fuel_tanks(project: Project) -> List[ConsistencyWarning]:
    """The fuel tanks and the rows that name them (design note 86 D-86.14 to D-86.17).

    * ``fuel_tank_invalid`` -- a tank or a row that names one is refused: ends off the
      wing or body or out of order, no such tank, a tank on another member than the
      row's, or more fuel than its capacity. No load is built until it is corrected.
    * ``fuel_tank_assumed`` -- a tank's extents are marked assumed.
    * ``fuel_tank_no_capacity`` -- a tank in use states no capacity, so the fuel in it
      is not checked.
    * ``fuel_tank_moves_row`` -- a row's entered station or butt line is not its tank's,
      which is what is used.
    * ``fuel_without_tank`` -- usable fuel that names no tank is carried as a point.
    * ``fuel_tanks_overlap`` -- two wing tanks in use share span and chord, so the same
      space holds fuel twice. Body tanks may lie one above the other, and a body tank
      has no height to tell, so they are not checked.
    """
    rows = list(project.weight.items) if project.weight is not None else []
    out = [ConsistencyWarning("fuel_tank_invalid", unit_text(
        fault + ". No weight, CG or load is built on it until it is corrected."), PAGE_WEIGHT_CG)
        for fault in tank_faults(project)]
    tanks = project.geometry.tanks if project.geometry is not None else []
    for tank in tanks:
        if not rows_in(tank, rows):
            continue
        if tank.extents_assumed:
            out.append(ConsistencyWarning("fuel_tank_assumed", unit_text(
                f"The extents of fuel tank '{tank.name}' are marked ASSUMED, so the wing or body "
                "loads its fuel relieves rest on an estimate. Enter the airplane's own tank ends "
                "and clear the mark."), PAGE_WEIGHT_CG))
        if not tank.capacity_lb:
            out.append(ConsistencyWarning("fuel_tank_no_capacity", unit_text(
                f"Fuel tank '{tank.name}' states no capacity, so the fuel entered in it is not "
                "checked against what it holds."), PAGE_WEIGHT_CG))
    if any(w.code == "fuel_tank_invalid" for w in out):
        return out
    wing = [t for t in tanks if t.carrier is MassComponent.WING and rows_in(t, rows)]
    for i, a in enumerate(wing):
        for b in wing[i + 1:]:
            if (max(a.inboard_y_in, b.inboard_y_in) < min(a.outboard_y_in, b.outboard_y_in)
                    and max(a.front_chord_frac, b.front_chord_frac)
                    < min(a.rear_chord_frac, b.rear_chord_frac)):
                out.append(ConsistencyWarning("fuel_tanks_overlap", unit_text(
                    f"Fuel tanks '{a.name}' and '{b.name}' overlap in span and in chord, so the "
                    "same space holds fuel twice. Correct their ends."), PAGE_WEIGHT_CG))
    for it, placed in zip(rows, placed_rows(rows, project)):
        if max(abs(it.x - placed.x), abs(it.y - placed.y)) > mass_distribution.MIRROR_POSITION_TOL:
            out.append(ConsistencyWarning("fuel_tank_moves_row", unit_text(
                f"Weight item '{it.name}' is entered at station ", _in(it.x), ", butt line ",
                _in(it.y), f", and its tank '{it.tank}' puts the fuel at station ", _in(placed.x),
                ", butt line ", _in(placed.y), ". The tank's position is used for the weight, the "
                "CG and the loads (design note 86 Q9)."), PAGE_WEIGHT_CG))
    points = untanked_fuel(rows)
    if points:
        out.append(ConsistencyWarning("fuel_without_tank", unit_text(
            f"{', '.join(it.name for it in points)}: usable fuel that names no tank, so it is "
            "carried as a point at its entered position. Enter the tank on the Geometry page and "
            "name it on the row to spread the fuel along it."), PAGE_WEIGHT_CG))
    return out


def _consistency_warnings(project: Project) -> List[ConsistencyWarning]:
    out: List[ConsistencyWarning] = []
    out += _check_taper(project)
    out += _check_area(project)
    out += _check_le_te_ordering(project)
    out += _check_cg_envelope(project)
    out += _check_cg_cases_have_weight(project)
    out += _check_tail_cp_stations(project)
    out += _check_mass_items_in_body(project)
    out += _check_operational_targets(project)
    out += _check_dive_speed_basis(project)
    out += _check_safety_factors(project)
    out += _check_safety_factor_overrides(project)
    out += _check_landing_hierarchy(project)
    out += _check_weight_case_model(project)
    out += _check_gear_carrier(project)
    out += _check_wing_fraction(project)
    out += _check_minimum_crew(project)
    out += _check_minimum_fuel_in_zero_fuel_weight(project)
    out += _check_power_cases(project)
    out += _check_inertia_basis(project)
    out += _check_wing_mass_tie(project)
    out += _check_wing_mass_states(project)
    out += _check_case_loading_missing(project)
    out += _check_envelope_reach(project)
    out += _check_fuselage_override_per_case(project)
    out += _check_migration_notes(project)
    out += _check_aero_coefficients(project)
    out += _check_landing_section_moment(project)
    out += _check_landing_section_drag(project)
    out += _check_flap_slipstream(project)
    out += _check_derive_overrides(project)
    out += _check_ttail_induced_roll(project)
    out += _check_oei_not_recovered(project)
    out += _check_balance_feasibility(project)
    out += _check_windmill_drag_cd(project)
    out += _check_windmill_drag_bound(project)
    out += _check_flap_ng_fallback(project)
    out += _check_chosen_values_replaced(project)
    out += _check_zero_never_a_value(project)
    out += _check_input_not_entered(project)
    return out

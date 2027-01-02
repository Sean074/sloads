"""Critical-load selection (SELECT.BAS, Reference 1 Ch 9).

SELECT reads the balanced V-n matrix produced by FLTLOADS and searches it for the
governing (critical) load on each major component (wing, horizontal tail, vertical
tail, fuselage). This module implements the **wing** critical-load search
(SELECT.BAS subroutine 3000, lines 2990-3540), which feeds the AIRLOADS<->SELECT
iteration and WINGINER/NETLOADS:

  PHAA  largest resultant wing load sqrt(LZW^2 + DX^2) among STALL +N / MAN A
        (positive high angle of attack; FAR 23.333(b))
  PLAA  largest resultant among MAN D / GUST D
        (positive low angle of attack; FAR 23.333(b))
  PMAA  largest LZW among MAN C / GUST +C
        (positive medium angle of attack; FAR 23.333(c) or (b))
  NMAA  largest resultant among the negative VC points MAN -C / GUST -C
        (negative medium angle of attack; FAR 23.333(c) or (b)) -- narrowed
        from the .BAS's five negative labels by design note 62 D-62.1
  ACRL  largest LZW among the accelerated-roll points (FAR 23.349(a)); points
        within ``LZW_TIE_REL`` of it tie, and the largest net root Mxx takes
        the slot (#320)
  TORS  steady-roll condition with the most negative aileron-induced torsion proxy
        (CM - 0.01*aileron_deg)*G*V^2 among ST ROL A/C/D, with the aileron
        deflection per CAM 3.222 (DA at VA, DC = (VA/VC)*DA at VC,
        DD = 0.5*(VA/VD)*DA at VD; FAR 23.349(b))

and four slots **above** SELECT.BAS (design note 62, #288 -- the concept-mode
superset; the six picks above reproduce unchanged on GA inputs):

  NHAA  largest resultant among STALL -N / STALL -1G
        (negative high angle of attack; FAR 23.333(b)/(c), 23.337(b))
  NLAA  largest resultant among MAN -D / GUST -D
        (negative low angle of attack; FAR 23.333(b)/(c))
  PNZ   the largest load factor over every positive-family label, tie-break
        largest resultant (FAR 23.337(a), 23.341)
  NNZ   the most negative load factor over every negative-family label,
        tie-break largest resultant (FAR 23.337(b), 23.341)

A **negative** slot (NHAA, NMAA, NLAA, NNZ) admits a candidate only when the
wing's lift is negative (``LZW < 0``), and PNZ only when it is positive: the
slot is a wing selector, and the sign tested is the wing's, not the airplane's
load factor (D-62.2 -- a point with nz < 0 and LZW > 0 loads the wing upward).
A slot with no eligible candidate is **empty**, a gap in the W- band. A PNZ/NNZ
point that is already another slot's pick is not delivered twice -- the slot is
empty (D-62.8's coincidence rule; ``case_ids`` M4-2 decision 1).

The selected conditions become ``Project.envelope.critical`` -- the set AIRLOADS
re-evaluates for distributed airloads and WINGINER/NETLOADS combine with inertia.
``LZW`` is the wing lift normal to the airplane reference (less tail) and ``DX``
the airplane drag, both read from each :class:`VnPoint`.

It also computes the **rational horizontal-tail balancing loads** (Ch 9 "Balancing
Tail Loads" / BALLOADS method) when ``Project.tail_loads`` is present: for every
balanced V-n point it resolves the total balanced tail load into the angle-of-
attack load at 25% tail MAC and the camber (elevator) load at 50%, then selects the
largest up and largest down balancing load with flaps retracted (FAR 23.421). This
refines FLTLOADS' approximate tail CP rationally.

When ``Project.vtail_loads`` is present it also computes the four critical
**vertical-tail** loads (Ch 9 / SELECT.BAS subroutine 8300), searched over the V-n
``BAL A`` (VA) and ``BAL C`` (VC) points: sudden full rudder deflection
(FAR 23.441(a)(1)), yaw to a 19.5 deg sideslip with the rudder held
(FAR 23.441(a)(2)), a 15 deg yaw with the rudder neutral (FAR 23.441(a)(3)) and the
lateral gust at VC (FAR 23.443(c)).

The other horizontal-tail conditions are searched here too: the unchecked and
checked maneuvers (:func:`select_htail_maneuver`), the gust
(:func:`select_htail_gust`), the unsymmetrical split
(:func:`select_htail_unsymmetrical`) and, when the flapped V-n envelope is
present, the flaps-extended balancing. :func:`select_fuselage` picks the critical
fuselage conditions.

Validation: Appendix A "Critical Wing Loads" (loads report) -- PHAA case 22
STALL +N (CL +1.519, V 117.40, CG2, 0 ft), PLAA MAN D (+0.472, 212.40, CG2,
12000 ft), PMAA GUST +C (+0.810, 170, CG2, 12000 ft), NMAA GUST -C (-0.433, 170,
CG3, 12000 ft), ACRL AC ROLL (+1.328, 116, CG2, 12000 ft), TORS ST ROL C
(+0.470, 170, CG1, 12000 ft).
"""

from __future__ import annotations

import copy
import math
from dataclasses import replace
from typing import (
    TYPE_CHECKING,
    Any,
    Callable,
    Dict,
    Iterable,
    List,
    NamedTuple,
    Optional,
    Set,
    Tuple,
    Union,
    cast,
)

from .. import load_types
from ..aero_curves import inertia_drag_factor
from ..airplane_inertia import ROD_STATEMENT, LoadingInertia, flight_inertias
from ..case_ids import (
    EXTENDED_HTAIL_CONDITIONS,
    FUSELAGE_BAND_POWER,
    HTAIL_BAND_POWER,
    SUBSTITUTE_BANDS,
    WING_BAND_EXTRA,
    CaseIdAllocator,
    band_case_id,
    band_last,
    is_wing_slot,
    substitute_band,
    wing_case_id,
)
from ..cg_cases import flight_cases, max_takeoff_weight
from ..constants import (
    AILERON_DCM_PER_DEG,
    DEG_PER_RAD,
    GUST_LOAD_FACTOR_DIVISOR,
    IN_PER_FT,
    KT_TO_FPS,
    NZ_BALANCE_TOL,
    RHO_SL,
    WING_WEIGHT_STAND_IN_FRACTION,
    G,
    dynamic_pressure_psf,
    gust_alleviation_factor,
    gust_ude_fps,
)
from ..derived_geometry import (
    airplane_length_in,
    wing_aspect_ratio,
    wing_reference,
    wing_span_in,
)
from ..models import (
    CaseRef,
    CgCase,
    ConditionResult,
    CriticalCondition,
    CriticalLoadSet,
    EnvelopeResult,
    LoadValue,
    MissingInputError,
    ModuleResult,
    Project,
    TailLoadsInput,
    VnPoint,
    VTailLoadsInput,
)
from ..picks import extreme
from ..power import (
    STATE_ON,
    base_label,
    family_label,
    is_power_on,
    is_substitute,
    power_label,
    substitute_label,
    substituted_label,
)
from ..registry import register
from ..resolution import held, in_scope, resolved
from ..safety_factors import stamps_factors
from ..selectors import keyed
from ..units import Quantity, UnitSystem, UnitText, format_value, unit_text
from ._vtail import large_deflection_factor, lift_curve_slope, rudder_effectiveness
from .flight_envelope import build_envelope, density_ratio, design_inputs
from .rolling import ACCEL_ROLL_SLOTS, STEADY_ROLL_SLOTS, steady_roll_deflection, steady_roll_schedule

if TYPE_CHECKING:
    from .wing_variants import Assessor

MODULE_NAME = "select"

# V-n condition labels grouped by the wing search they belong to (SELECT.BAS
# 2990-3340). "GUST D" covers the program's positive-D gust label.
_PHAA = ("STALL +N", "MAN A")
_PLAA = ("MAN D", "GUST D", "GUST +D")
_PMAA = ("MAN C", "GUST +C")
# The negative triad (design note 62 D-62.1). NMAA is narrowed to the VC pair;
# STALL -N and the VD pair have slots of their own. STALL -1G is in NHAA so the
# slot is well-defined on a category whose n_neg is -1.0 (the two labels then
# coincide) and on one whose negative envelope is a -1 g floor.
_NHAA = ("STALL -N", "STALL -1G")
_NMAA = ("MAN -C", "GUST -C")
_NLAA = ("MAN -D", "GUST -D")
_ACRL = ("AC ROLL", "ACC ROLL")
_STROLL = ("ST ROL A", "ST ROL C", "ST ROL D")
# The load-factor-extreme pair's candidate pools (D-62.8): every positive- /
# negative-family label. The roll families are excluded -- their load factor
# is two-thirds of the manoeuvre value by construction (23.349) and they have
# slots of their own.
_POSITIVE_FAMILIES = _PHAA + _PLAA + _PMAA
_NEGATIVE_FAMILIES = _NHAA + _NMAA + _NLAA
#: The two slots D-62.8's coincidence rule applies to.
_NZ_SLOTS = ("PNZ", "NNZ")
#: Two V-n points whose ``nz`` differ by no more than this carry the **same
#: load factor** (D-62.8's tie, #294): the balance converges each to within
#: ``NZ_BALANCE_TOL`` of its target, so two points converged to one target
#: differ by up to twice it. ``picks.TIE_REL`` (1e-9, relative) is the
#: platform-stability tie and never matches two balanced points.
NZ_TIE_BAND = 2.0 * NZ_BALANCE_TOL
#: Two accelerated-roll points whose wing lift ``LZW`` differs by no more than
#: this fraction of the larger carry the **same lift** (#320): each balances
#: ``nz`` to ``NZ_BALANCE_TOL``, so two points at one target differ by up to
#: ``NZ_TIE_BAND`` -- 0.46 % of the lift at the ATR's 2.19 g, the smallest
#: roll load factor of the fixtures. The ACRL tie is then broken on the net
#: root ``Mxx`` the slot delivers (D-62.8's pattern, the wing's own criterion).
LZW_TIE_REL = NZ_BALANCE_TOL


def _check_envelope_cg_cases(project: Project, env: EnvelopeResult) -> None:
    """Refuse a persisted V-n matrix that names a CG case the project has lost.

    The rule is one-way on purpose: an *extra* flight case the envelope does not
    mention is an ordinary edit (the case is simply not in the matrix yet), while
    a **missing** one means the matrix was balanced against data that is gone.
    """
    known = {c.name for c in flight_cases(project)}
    if not known:
        return          # no weight slice to check against; the reads refuse on their own
    missing = sorted({p.cg for p in env.vn if p.cg not in known})
    if missing:
        raise ValueError(
            "the persisted V-n matrix was balanced at CG case(s) this project no "
            f"longer carries: {', '.join(missing)}. Its loads belong to weights "
            f"and CGs that are gone (the project now has: {', '.join(sorted(known))}). "
            "Re-run the flight envelope (FLTLOADS) to rebuild it."
        )


def default_envelope(project: Project) -> EnvelopeResult:
    """The V-n matrix to search: the persisted ``Project.envelope`` if present, else
    freshly built from the flight-loads inputs (FLTLOADS).

    M2R-8: the **single** fallback site. ``build_critical`` computes this once and
    threads it into every ``select_*`` helper (via their ``envelope=`` parameter)
    instead of each rebuilding the whole envelope (up to 7x when nothing is
    persisted). Raises :class:`MissingInputError` when no V-n matrix can be
    obtained -- ``build_envelope`` itself raises it when the flight-loads inputs are
    absent, and an empty result is caught here.

    A persisted envelope is also **checked against the CG cases it names**
    (review CR-B-4): every row of a V-n matrix was balanced at one weight and CG,
    so a row naming a case the project no longer carries is a stale-persistence
    defect, not a case with no weight. It used to be read as the latter -- the
    inertia-drag factor went to ``nx = 0.0`` and into WINGINER, and the 23.421
    h-tail search dropped the candidate with a ``continue`` -- so a renamed CG
    case quietly changed the loads. Refused here rather than at each read, because
    the mismatch invalidates every number the envelope carries, not the two that
    happened to look for a weight."""
    stored = project.envelope
    if stored is not None and stored.vn:
        _check_envelope_cg_cases(project, stored)
        if in_scope(project):
            # The selection stamps its case ids onto the matrix it is handed. A
            # scope's project may not change, so the build stamps one copy: a
            # file saved with an unstamped envelope used to stop the deck here,
            # and the report from #482 on (``ProjectChangedInScope``).
            return resolved(project, "envelope", lambda: copy.deepcopy(stored))
        return stored
    return resolved(project, "envelope", lambda: _built_envelope(project))


def _built_envelope(project: Project) -> EnvelopeResult:
    env = build_envelope(project)
    if not env.vn:
        raise MissingInputError("select needs a V-n matrix (Project.envelope or flight_loads)")
    return env


def _resolve_envelope(project: Project, envelope: Optional[EnvelopeResult]) -> EnvelopeResult:
    """The threaded envelope when ``build_critical`` supplies one, else built once
    -- as the **power-off view** (:func:`power_off_view`), so a search handed the
    whole matrix never picks a power-on twin as a power-off condition. The
    power-on pass hands its own view in (:func:`split_power_states`)."""
    return power_off_view(envelope if envelope is not None else default_envelope(project))


def power_off_view(env: EnvelopeResult) -> EnvelopeResult:
    """``env`` without its power-on twins -- the twins as FLTLOADS writes them,
    labelled ``"... -P"`` (design note 21 §10). A matrix with none is returned
    as it is; the power-on pass's own view (base labels) has none to drop."""
    if not any(is_power_on(p.condition) for p in env.vn):
        return env
    return split_power_states(env)[0]


@stamps_factors
def default_critical(project: Project,
                     envelope: Optional[EnvelopeResult] = None) -> CriticalLoadSet:
    """The critical-load set to work from -- the **single owner** of the
    "persisted, else computed" choice for ``Project.envelope.critical``, one level
    below :func:`default_envelope`.

    The persisted set when the project carries one (its ``CaseRef``s already
    stamped), else SELECT's own search, run fresh. Every consumer must come through
    here: ``registry.run_all_modules`` -- the path the Export page and the CLI take
    -- never assigns ``Project.envelope``, so a module that reads
    ``project.envelope.critical`` directly and falls back to *nothing* silently
    loses every case exactly where it matters most (review F-C6; the ``tail_span``
    ``n = 1.0`` defect was the same class one level up).

    ``envelope`` is threaded to :func:`build_critical` the same way, so a caller
    that already resolved the matrix does not pay for it twice.

    Raises :class:`MissingInputError` when no V-n matrix can be obtained at all.
    """
    if envelope is None or envelope is held(project, "envelope"):
        # The common call, and the one a build repeats: one answer per
        # resolution scope (#452) -- the scope's own matrix handed back
        # (``wing_inertia.wing_case_sources`` threads it) is the same question.
        # A caller that hands in any other matrix is answered fresh.
        return resolved(project, "critical", lambda: _resolved_critical(project, None))
    return _resolved_critical(project, envelope)


def _resolved_critical(project: Project,
                       envelope: Optional[EnvelopeResult]) -> CriticalLoadSet:
    if project.envelope is not None and project.envelope.critical is not None:
        stored = project.envelope.critical
        # A copy inside a scope, as for the matrix: the flags below are written
        # onto the conditions and the loader drops the saved ones, so stamping
        # the stored set changed the project inside the build
        # (``ProjectChangedInScope``, #482).
        critical = _with_engine_failure(
            project, copy.deepcopy(stored) if in_scope(project) else stored)
    else:
        critical = _with_engine_failure(project, build_critical(project, envelope))
    # Re-stamped on every route (note 73): a persisted set may predate the flags,
    # and the engine-failure conditions join only here.
    stamp_feasibility(project, critical, envelope)
    return critical


#: Label prefix every 23.367 fin condition carries, and the identity this module
#: de-duplicates on. A literal shared with nothing: the conditions are minted by
#: ``one_engine_out.vtail_conditions`` and only recognised here.
_ENGINE_FAILURE_PREFIX = "ONE ENGINE OUT"


def _with_engine_failure(project: Project, critical: CriticalLoadSet) -> CriticalLoadSet:
    """``critical`` plus the 23.367 fin conditions (note 44 OR-172).

    **Why this is here.** The one-engine-out case is the *governing* fin load on
    every twin in the fixture set -- measured 2026-09-07, LIMIT against LIMIT:
    1.6x ``baron_58``'s largest SELECT case, 2.6x the ATR's, 3.3x
    ``dhc8_dash8``'s -- and it reached no envelope, no distribution, no appendix
    and no deck. Every consumer of the critical set already comes through this
    function (M2R-8, review F-C6), so admitting the conditions here is what lets
    Section 6, the chordwise and spanwise distributions, Appendix E and the
    exported v-tail deck pick them up with no change to any of them.

    **Idempotent**, because ``default_critical`` serves a persisted set as
    readily as a computed one and a project saved after a run carries these rows
    already. Adding them twice would double the fin's cases and leave the second
    copy's IDs colliding with the first's.

    **Silent on refusal, by design.** An airplane with one engine, a centreline
    engine, a turbofan installation or no ``one_engine_out`` slice has no 23.367
    condition to add, and the *statement* of that belongs to
    ``applicability.engine_failure_not_applicable`` -- which the report reads
    directly (OR-178) and the module raises on. A selection helper that crashed
    the whole fin set over an absent optional condition would take Section 6 down
    with it.
    """
    from .one_engine_out import vtail_conditions

    if any(c.label.startswith(_ENGINE_FAILURE_PREFIX)
           for c in critical.conditions):
        return critical
    try:
        extra = vtail_conditions(project)
    # refusal: stated by applicability and by the deck's family-refused record (#344)
    except (MissingInputError, ValueError, ZeroDivisionError):
        return critical
    if not extra:
        return critical
    return replace(critical, conditions=list(critical.conditions) + list(extra))


def vn_points(project: Project) -> List[VnPoint]:
    """The V-n matrix as a list, through :func:`default_envelope` -- ``[]`` when no
    matrix can be built at all.

    The **tolerant** read, for consumers whose fallback for a case with no V-n point
    is documented and stated in-band (``tail_span``'s ``n = 1.0``,
    ``wing_inertia``'s explicit-``nz``/``nx`` cases): the mere absence of
    flight-loads inputs must not become a hard input error for them, and they must
    not read ``project.envelope`` directly to get that tolerance.
    """
    try:
        return list(default_envelope(project).vn)
    except MissingInputError:
        return []


def vn_by_case(project: Project) -> Dict[int, VnPoint]:
    """:func:`vn_points` keyed by V-n case number -- the shape every consumer that
    resolves a ``CriticalCondition.case`` / ``WingLoadCase.case`` reference wants."""
    return {p.case: p for p in vn_points(project)}


def _cg_weights(project: Project) -> Dict[str, float]:
    """Map CG-case name -> design weight (for the Nx = -DX/W inertia factor)."""
    return {name: c.weight_lb for name, c in _cg_map(project).items()}


def _resultant(p: VnPoint) -> float:
    """Resultant wing load sqrt(LZW^2 + DX^2) (SELECT.BAS R1PHAA/R2PLAA/R4NAA)."""
    return math.hypot(p.lzw, p.dx)


def _wing_lift_positive(p: VnPoint) -> bool:
    return p.lzw > 0.0


def _wing_lift_negative(p: VnPoint) -> bool:
    return p.lzw < 0.0


def _pick(vn: List[VnPoint], labels, key,
          eligible: Optional[Callable[[VnPoint], bool]] = None) -> Optional[VnPoint]:
    """The point with the largest ``key`` among ``labels`` (SELECT.BAS's search).

    ``eligible`` narrows the candidates further -- the wing-lift sign a negative
    slot demands (D-62.2). No candidate at all is ``None``: an **empty** slot.
    """
    cands = [p for p in vn if p.condition in labels
             and (eligible is None or eligible(p))]
    return extreme(cands, key) if cands else None


def _pick_load_factor(vn: List[VnPoint], labels, eligible: Callable[[VnPoint], bool],
                      largest: bool) -> Optional[VnPoint]:
    """The eligible point with the extreme ``nz`` among ``labels`` (D-62.8).

    Largest ``nz`` for PNZ, most negative for NNZ; among points whose ``nz``
    ties (to :data:`NZ_TIE_BAND`), the largest resultant -- the D-62.1
    criterion -- so the point delivered is the one that also loads the wing
    hardest.
    """
    cands = [p for p in vn if p.condition in labels and eligible(p)]
    if not cands:
        return None
    best = extreme(cands, lambda p: p.nz, largest=largest)
    tied = [p for p in cands if abs(p.nz - best.nz) <= NZ_TIE_BAND]
    return extreme(tied, _resultant)


def _accel_roll_band(vn: List[VnPoint]) -> List[VnPoint]:
    """The accelerated-roll points within :data:`LZW_TIE_REL` of the largest
    ``LZW``, largest first -- the ACRL tie (#320)."""
    cands = [p for p in vn if p.condition in _ACRL]
    if not cands:
        return []
    best = extreme(cands, lambda p: p.lzw)
    band = [p for p in cands if best.lzw - p.lzw <= LZW_TIE_REL * abs(best.lzw)]
    return [best] + [p for p in band if p is not best]


def _pick_accel_roll(project: Project, vn: List[VnPoint], far: str,
                     rank: Optional[Assessor] = None) -> Optional[VnPoint]:
    """ACRL: the largest ``LZW`` (SELECT.BAS), a tie broken on the net root
    ``Mxx`` the slot would deliver at each tied point (#320) -- the variant
    table's own row, run by ``rank`` (``wing_variants.Assessor``; built here
    when the caller has none). A project the wing analysis cannot run on keeps
    SELECT.BAS's largest ``LZW``, and :func:`select_wing` says so."""
    band = _accel_roll_band(vn)
    if len(band) < 2:
        return band[0] if band else None
    if rank is None:
        from .wing_variants import assessor  # lazy: wing_variants imports this module

        built = assessor(project)
        if isinstance(built, str):
            return band[0]
        rank = built
    runs = [(p, rank("ACRL", far, p, vn).root_mxx) for p in band]
    return extreme(runs, lambda t: t[1])[0]


def _steady_roll_torsion(vn: List[VnPoint], aileron_deg: float, cm: float) -> Optional[VnPoint]:
    """The steady-roll point with the most negative aileron-induced wing torsion
    (SELECT.BAS 3372-3465). Aileron deflection per CAM 3.222 scales with the
    altitude's ST ROL A/C/D speeds; the torsion proxy is (CM-0.01*defl)*G*V^2.

    The deflection is :func:`sloads.modules.rolling.steady_roll_deflection` --
    the schedule the applied TORS ``Δcm`` increment reads too (design note 52,
    D-52.5), faithful to the BASIC's last-wins per-altitude reference speeds.
    """
    schedule = steady_roll_schedule(vn, aileron_deg)
    best: Optional[VnPoint] = None
    best_ta = 0.0  # SELECT.BAS TMIN starts at 0; only negative torsion is selected.
    for p in vn:
        if p.condition not in _STROLL:
            continue
        defl = steady_roll_deflection(schedule, p)
        ta = (cm + AILERON_DCM_PER_DEG * defl) * p.g_corr * p.v_eas_kt ** 2
        if ta < best_ta:
            best_ta, best = ta, p
    return best


def _cg_weight(weights: Dict[str, float], p: VnPoint) -> float:
    """The weight a V-n row was balanced at, or a refusal (review CR-B-4).

    Every row of the matrix names the CG case it was balanced at, so a name with
    no case behind it -- or a case at zero weight -- is a defect in what was
    persisted, never a load factor of zero. The reads used to spell it
    ``weights.get(p.cg, 0.0)``, which turned it into ``nx = 0.0`` in a WINGINER
    load case. :func:`default_envelope` refuses such a matrix up front; this is
    the same refusal for a caller that threads an ``envelope=`` of its own.
    """
    w = weights.get(p.cg)
    if not w:
        raise ValueError(
            f"V-n case {p.case} ({p.condition}) was balanced at CG case "
            f"{p.cg!r}, which this project "
            + ("carries at zero weight" if p.cg in weights else "does not carry")
            + ". Re-run the flight envelope (FLTLOADS) to rebuild the matrix.")
    return w


def _cg_case(cg_map: Dict[str, CgCase], p: VnPoint) -> CgCase:
    """The weight/CG case a V-n row was balanced at, or a refusal (CR-B-4).

    The h-tail searches used to ``continue`` past an unmatched name, dropping the
    candidate from the 23.421 balancing set with nothing said -- a quieter form of
    the same defect, since a missing candidate cannot be seen in the result.
    """
    cg = cg_map.get(p.cg)
    if cg is None:
        raise ValueError(
            f"V-n case {p.case} ({p.condition}) was balanced at CG case "
            f"{p.cg!r}, which this project does not carry. Re-run the flight "
            "envelope (FLTLOADS) to rebuild the matrix.")
    return cg


def _condition(component: str, label: str, far: str, p: VnPoint, weights: Dict[str, float]) -> CriticalCondition:
    """Wrap a selected :class:`VnPoint` as a :class:`CriticalCondition`."""
    nx = inertia_drag_factor(p.dx, _cg_weight(weights, p), p.thrust_fx)
    return CriticalCondition(
        component=component, label=label, far_reference=far, case=p.case,
        loads=[
            LoadValue("CL", p.cl, key="cl"),
            LoadValue("V (EAS)", p.v_eas_kt, "kt(EAS)", key="v_eas"),
            LoadValue("Load factor NZ", p.nz, key="load_factor_nz"),
            LoadValue("Inertia drag factor NX", nx, key="inertia_drag_factor_nx"),
            LoadValue("Altitude", p.altitude_ft, "ft", key="altitude"),
        ],
    )


#: The lift sign of each wing slot (design note 63, D-63.7): the governing
#: variant of a positive slot is the **largest** signed root ``Mxx``, of a
#: negative one the **most negative**. The roll slots load the wing upward
#: (their points are positive-lift manoeuvres), as do the load-factor
#: extremes of the positive families.
SLOT_LIFT_SIGN: Dict[str, float] = {
    "PHAA": +1.0, "PLAA": +1.0, "PMAA": +1.0, "ACRL": +1.0, "TORS": +1.0, "PNZ": +1.0,
    "NHAA": -1.0, "NMAA": -1.0, "NLAA": -1.0, "NNZ": -1.0,
}


#: The slots delivered at their **air pick** whatever the mass state (design
#: note 63 D-63.7, in-code amendment at #292): their criterion is not the
#: wing bending. TORS is the most negative aileron-induced torsion, PNZ/NNZ
#: the load-factor extremes (23.337/23.341) -- a slot re-pointed by root
#: ``Mxx`` would no longer be the condition its id names. Their variants are
#: still assessed and listed; the governing mark stays on the air pick.
AIR_PICK_SLOTS = ("TORS", "PNZ", "NNZ")


def wing_slot_picks(project: Project, vn: List[VnPoint], rank: Optional[Assessor] = None
                    ) -> List[Tuple[str, str, Optional[VnPoint]]]:
    """The ten wing slots' picks over ``vn`` -- SELECT.BAS 3000's search plus
    the note 62 slots, in ``WING_SLOTS`` order, each ``(label, 14 CFR, point)``.

    ``vn`` is whatever matrix the caller hands in: the whole envelope for the
    per-family **air pick** (:func:`air_picks`), or the points balanced at one
    CG case for that case's variant (``wing_variants``, D-63.7) -- the same
    criterion applied within the case. A slot with no eligible point is
    ``None``. This is the **search**: D-62.8's coincidence rule is not
    applied here but once, on the delivered set (:func:`select_wing`,
    #294) -- a slot's pick is a fact of the matrix whatever the other slots
    picked, so every slot is assessed at every case and the air-pick slots
    keep their air pick through the re-pointing. ``rank`` runs the ACRL
    tie's candidates (:func:`_pick_accel_roll`); the variant table passes its
    own so the wing model is built once.
    """
    si = project.select_input
    aileron_deg = resolved_full_down_aileron_deg(project)   # OV-2: blank derives
    # default: no SELECT input: no airfoil moment is entered
    cm = si.basic_airfoil_cm if si else 0.0

    picks: List[Tuple[str, str, Optional[VnPoint]]] = [
        ("PHAA", "23.333(b)", _pick(vn, _PHAA, _resultant)),
        ("PLAA", "23.333(b)", _pick(vn, _PLAA, _resultant)),
        ("PMAA", "23.333(c)or(b)", _pick(vn, _PMAA, lambda p: p.lzw)),
        ("NMAA", "23.333(c)or(b)", _pick(vn, _NMAA, _resultant, _wing_lift_negative)),
        ("ACRL", "23.349(a)(2)", _pick_accel_roll(project, vn, "23.349(a)(2)", rank)),
        ("TORS", "23.349(b)", _steady_roll_torsion(vn, aileron_deg, cm)),
        # Above the .BAS (note 62): the negative triad's other two members and
        # the load-factor-extreme pair, in WING_SLOTS order (D-62.3).
        ("NHAA", "23.333(b)/23.337(b)", _pick(vn, _NHAA, _resultant, _wing_lift_negative)),
        ("NLAA", "23.333(c)or(b)", _pick(vn, _NLAA, _resultant, _wing_lift_negative)),
        ("PNZ", "23.337(a)/23.341",
         _pick_load_factor(vn, _POSITIVE_FAMILIES, _wing_lift_positive, largest=True)),
        ("NNZ", "23.337(b)/23.341",
         _pick_load_factor(vn, _NEGATIVE_FAMILIES, _wing_lift_negative, largest=False)),
    ]
    return picks


def _coincidence_rule(picks: List[Tuple[str, str, Optional[VnPoint]]]
                      ) -> List[Tuple[str, str, Optional[VnPoint]]]:
    """D-62.8's coincidence rule: a load-factor-extreme point that is already
    another slot's pick is one physical condition, delivered under one id
    (case_ids M4-2 decision 1) -- the PNZ/NNZ slot is then empty.

    Applied **once, to the delivered set** (#294): before the D-63.7
    re-pointing it emptied NNZ against NMAA's *air* pick, and when NMAA then
    moved to another mass state the load-factor extreme was carried by
    nothing (``baron_58`` V-n case 153, ``concept_regional_jet`` 213).
    """
    taken = {p.case for label, _, p in picks if p is not None and label not in _NZ_SLOTS}
    return [(label, far, None if (label in _NZ_SLOTS and p is not None and p.case in taken) else p)
            for label, far, p in picks]


def air_picks(project: Project, envelope: Optional[EnvelopeResult] = None
              ) -> List[CriticalCondition]:
    """SELECT's per-family **air picks** over the whole V-n matrix -- the
    conditions SELECT.BAS 3000 delivered, kept as the queryable intermediate
    of design note 63 D-63.7 (what the Appendix A test asserts).

    The search result, one per slot the matrix can fill: D-62.8's coincidence
    rule is a *delivery* rule and is applied in :func:`select_wing` (#294),
    so a PNZ/NNZ air pick is listed here even where it is another slot's
    point. Not stamped with a :class:`CaseRef`: the slot id belongs to the
    delivered condition, which is the net-governing run and may be another
    point of the same family at another mass state.
    """
    vn = _resolve_envelope(project, envelope).vn
    weights = _cg_weights(project)
    return [_condition("wing", label, far, p, weights)
            for label, far, p in wing_slot_picks(project, vn) if p is not None]


def select_wing(project: Project, envelope: Optional[EnvelopeResult] = None) -> List[CriticalCondition]:
    """The delivered critical wing conditions: each slot's **net-governing
    run** (design note 63, D-63.7).

    SELECT.BAS 3000 picked each family's point on the air load alone; the
    slot is delivered at the variant -- the family's own pick within each
    FLIGHT case, run at that case's loading -- whose signed root ``Mxx`` is
    the extreme (``wing_variants``). On the Appendix A airplane every slot's
    governing run *is* its air pick (note 63 §8.2; gate G-63.3a); on a
    wing-fuel airplane a zero-fuel case can take an up-bending slot from the
    MTOW pick. A project the wing analysis cannot run on (no ``wing_mass``,
    geometry or aero) delivers the air picks unchanged. A re-pointed
    condition says so in its ``note``, naming both runs.

    D-62.8's coincidence rule is applied **once, after** the re-pointing, to
    the set actually delivered (#294): a PNZ/NNZ slot is empty only when the
    point it would deliver is carried by another delivered slot, so a
    load-factor extreme whose bending twin moved to another mass state is
    still delivered, under its own id.
    """
    env = _resolve_envelope(project, envelope)
    weights = _cg_weights(project)
    picks = wing_slot_picks(project, env.vn)
    air = [_condition("wing", label, far, p, weights) for label, far, p in picks if p is not None]
    from .wing_variants import wing_variant_table  # lazy: see that module

    table = wing_variant_table(project, env, air)
    if not table.variants:
        bare = []
        for label, far, p in _coincidence_rule(picks):
            if p is None:
                continue
            c = _condition("wing", label, far, p, weights)
            c.loads += _rolling_loads(project, table, label, p, env.vn)
            if label in ACCEL_ROLL_SLOTS:
                c.note = _accel_roll_tie_note(env.vn, p, table.reason)
            bare.append(c)
        return bare
    by_case = {p.case: p for p in env.vn}
    governing = table.governing()
    repointed: List[Tuple[str, str, Optional[VnPoint]]] = []
    for label, far, p in picks:
        g = governing.get(label)
        if p is None or g is None or g.case == p.case:
            repointed.append((label, far, p))
        else:
            repointed.append((label, far, by_case[g.case]))
    out: List[CriticalCondition] = []
    for (label, far, p), (_, _, a) in zip(_coincidence_rule(repointed), picks):
        if p is None:
            continue
        c = _condition("wing", label, far, p, weights)
        c.loads += _rolling_loads(project, table, label, p, env.vn)
        notes = []
        if label in ACCEL_ROLL_SLOTS and a is not None:
            notes.append(_accel_roll_tie_note(env.vn, a))
        if a is not None and a.case != p.case:
            notes.append(f"net-governing run (design note 63 D-63.7): root Mxx "
                         f"{format_value(governing[label].root_mxx, 'lb-in')} lb-in at '{p.cg}' against "
                         f"{format_value(_air_mxx(table, label, a.case), 'lb-in')} lb-in at SELECT's air "
                         f"pick, V-n case {a.case} ({a.condition}, {a.cg}, "
                         f"{format_value(a.altitude_ft, 'ft')} ft, {a.config})")
        c.note = "  ".join(n for n in notes if n)
        out.append(c)
    return out + _flaps_down_conditions(project, env, weights)


def _flaps_down_conditions(project: Project, env: EnvelopeResult,
                           weights: Dict[str, float]) -> List[CriticalCondition]:
    """The critical flaps-down wing conditions (design note 89 D-89.5, #491),
    above SELECT.BAS, which searches the wing flaps-up only. Each says in its
    note which root load it is the extreme of, and which later slots it stands
    for too (D-89.6)."""
    from .wing_variants import also_statement, flaps_down_picks  # lazy: see that module

    by_case = {p.case: p for p in env.vn}
    out: List[CriticalCondition] = []
    for pick in flaps_down_picks(project, env.vn):
        c = _condition("wing", pick.slot, pick.run.far_reference, by_case[pick.run.case], weights)
        c.note = (f"flaps down (design note 89 D-89.5): {pick.criterion}, "
                  f"{format_value(pick.value, 'lb-in', signed=True)} lb-in, over every flaps-down "
                  "point at every flight loading"
                  + also_statement(pick.also))
        out.append(c)
    return out


def _accel_roll_tie_note(vn: List[VnPoint], pick: VnPoint, refused: str = "") -> str:
    """What the ACRL tie (#320) decided, when it decided anything: ``""`` when
    the band holds one point or the tie-break kept the largest ``LZW``."""
    band = _accel_roll_band(vn)
    if len(band) < 2 or (pick is band[0] and not refused):
        return ""
    cases = ", ".join(str(p.case) for p in band)
    head = (f"accelerated-roll tie (#320): V-n cases {cases} lie within "
            f"{format_value(LZW_TIE_REL * 100, '%')}% of the largest wing lift (case {band[0].case})")
    if refused:
        return (f"{head}; the wing analysis cannot run ({refused}), so SELECT.BAS's "
                "largest wing lift takes the slot")
    return (f"{head}; case {pick.case} ({format_value(pick.altitude_ft, 'ft')} ft) delivers the "
            "largest net root Mxx and takes the slot")


def _rolling_loads(project: Project, table, label: str, p: VnPoint,
                   vn: List[VnPoint]) -> List[LoadValue]:
    """The rolling conditions' derivation, published on the delivered case
    (design note 52, D-52.4) -- what the report's rolling subsection and the
    GUI caption state, read from the owners that computed the loads.

    ``ACRL``: the other-side percentage, condition A's point and root air
    bending, the unbalanced rolling moment and WINGINER's roll acceleration,
    off the variant row the slot is delivered at. The moment is the one the
    wing chain and the balanced deck fly -- derived, or the project's entered
    value, which is then labelled so (#315) -- and an entered air point is
    published beside condition A's. ``TORS``: the
    CAM 3.222 down-aileron schedule at the case's altitude and the deflection
    its own speed takes (the δ of the selection proxy and of the applied
    ``Δcm``). Every other slot: nothing.
    """
    if label in ACCEL_ROLL_SLOTS:
        row = next((v for v in table.by_slot(label) if v.case == p.case), None)
        if row is None or row.other_side_percent is None:
            return []
        out = [
            LoadValue("Other-side percent", row.other_side_percent, "%", key="other_side_percent"),
            LoadValue("Condition A CL", row.cond_a_cl, key="condition_a_cl"),
            LoadValue("Condition A V (EAS)", row.cond_a_v_eas_kt, "kt(EAS)",
                      key="condition_a_v_eas"),
            LoadValue("Condition A root bending", row.cond_a_root_mxx, "lb-in",
                      key="condition_a_root_mxx"),
        ]
        entered_unb = "unbal_moment" in row.entered
        return out + [
            LoadValue("Unbalanced rolling moment" + (" (entered)" if entered_unb else ""),
                      row.unbal_moment, "lb-in", key="unbalanced_rolling_moment"),
            LoadValue("Roll acceleration", row.roll_accel, "rad/s^2", key="roll_acceleration"),
        ]
    if label in STEADY_ROLL_SLOTS:
        schedule = steady_roll_schedule(vn, resolved_full_down_aileron_deg(project))
        at_alt = schedule.get(p.altitude_ft, {})
        # default: a display row: a speed with no steady-roll point shows zero
        return [
            LoadValue("Aileron down deflection", steady_roll_deflection(schedule, p), "deg",
                      key="aileron_down_deflection"),
            LoadValue("Down deflection at VA", at_alt.get("A", 0.0), "deg", key="aileron_down_va"),
            LoadValue("Down deflection at VC", at_alt.get("C", 0.0), "deg", key="aileron_down_vc"),
            LoadValue("Down deflection at VD", at_alt.get("D", 0.0), "deg", key="aileron_down_vd"),
        ]
    return []


def _air_mxx(table, label: str, case: int) -> float:
    """Root Mxx of slot ``label`` at V-n case ``case`` in the variant table.

    SELECT's air pick is a flight case and the table assesses every flight
    case, so a miss is a defect: raised by name, where it used to return a NaN
    that printed ``nan lb-in`` into a delivered note (#303).
    """
    for v in table.by_slot(label):
        if v.case == case:
            return v.root_mxx
    raise LookupError(f"wing variant table has no '{label}' row at V-n case {case}, "
                      "SELECT's air pick")


# --------------------------------------------------------------------------- #
# Rational horizontal-tail balancing loads (Ch 9 / BALLOADS method)
# --------------------------------------------------------------------------- #
class HtailBalance(NamedTuple):
    """One V-n point's rational horizontal-tail balance (Ref 1 Ch 9).

    Attributes are lowercase Python names; the manual's symbols are the second
    column, and the equations that produce each are in :func:`htail_balance`.

    ==========  ========  =============================================
    attribute   Ch 9      quantity
    ==========  ========  =============================================
    ``lt25``    LT25      angle-of-attack load, acting at 25 % tail MAC (lb)
    ``lt50``    LT50      camber/elevator load, acting at 50 % tail MAC (lb)
    ``at``      AT        tail angle of attack, ``alpha_wl + IT - E`` (deg)
    ``delta``   DELTA     elevator deflection balancing the CG moment, TE-down + (deg)
    ``lt``      LT        total balancing load, ``LT25 + LT50`` (lb)
    ``cp``      CP        centre of pressure of the total load (% tail MAC)
    ==========  ========  =============================================

    All loads are **LIMIT** (every delivered load is; the safety factor is stated and
    applied nowhere -- CLAUDE.md SL-1).
    """
    lt25: float
    lt50: float
    at: float
    delta: float
    lt: float
    cp: float


def htail_balance(p: VnPoint, cg: CgCase, xw: float, zw: float,
                  ti: TailLoadsInput) -> HtailBalance:
    """Resolve the balanced tail load at one V-n point into the rational
    angle-of-attack (25% MAC) and camber/elevator (50% MAC) components (Ch 9).

    Tail angle of attack ``AT = alpha_wl + IT - E`` with downwash
    ``E = 114.6*CL/(pi*ARW)`` (the wing zero-lift incidence IW cancels out of AT for
    flaps-retracted). Tail lift slope ``AHT = 2*pi/(1 + 2/ARHT)``, ``LT25 = (AT*AHT/57.3)*Q*ST``
    with ``Q = V^2/295``; the elevator deflection balances the pitching moment about
    the CG and gives the camber load ``LT50``; ``LT = LT25 + LT50``. ``cp`` is the
    load centre of pressure in percent tail MAC.
    """
    # The balance divides by the tail lift slope's aspect ratio and by the
    # elevator's lift per degree (effectiveness x area). A zero there is an
    # h-tail record added and not yet filled, refused by name rather than as a
    # bare ZeroDivisionError (#330); ARW is refused upstream, in
    # ``effective_tail_inputs`` (C210-36).
    unset = [name for name in ("aspect_ratio_htail", "htail_area_sqft", "elevator_effectiveness")
             if not getattr(ti, name)]
    if unset:
        raise MissingInputError(
            "the rational h-tail balance needs "
            + ", ".join(f"geometry.empennage.htail.{n}" for n in unset)
            + ": 0/unset, and the elevator deflection that balances the CG "
            "moment divides by the tail's lift per degree of elevator. Enter "
            "them on the Geometry page (the planform fields derive from the "
            "h-tail's boundary lines when those are entered).")
    e_down = 2.0 * DEG_PER_RAD * p.cl / (math.pi * ti.aspect_ratio_wing)  # 114.6*CL/(pi*AR)
    at = p.alpha_deg + ti.tail_incidence_deg - e_down
    aht = lift_curve_slope(ti.aspect_ratio_htail)
    q = dynamic_pressure_psf(p.v_eas_kt)
    st = ti.htail_area_sqft
    lt25 = (at * aht / DEG_PER_RAD) * q * st
    lt50_per_delta = (ti.elevator_effectiveness * aht / DEG_PER_RAD) * q * st
    moment = p.m_wf - p.dx * (cg.zcg - zw) + p.lzw * (cg.xcg - xw) - lt25 * (ti.xt25 - cg.xcg)
    if p.thrust_m:  # a power-on point's thrust moment (design note 21 §10)
        moment += p.thrust_m
    delta = moment / (lt50_per_delta * (ti.xt50 - cg.xcg))
    lt50 = lt50_per_delta * delta
    lt = lt25 + lt50
    # default: a zero tail load has no centre of pressure
    cp = (25.0 * lt25 + 50.0 * lt50) / lt if lt else 0.0
    return HtailBalance(lt25=lt25, lt50=lt50, at=at, delta=delta, lt=lt, cp=cp)


def flaps_by_config_name(project: Project) -> Dict[str, bool]:
    """Map each ``Project.aero_coeffs`` configuration name to its flaps state
    (cruise = False, flaps_down = True), for pairing against V-n points'
    ``config`` field. Empty when the slice is absent."""
    aero = project.aero_coeffs
    if aero is None:
        return {}
    sets = [(cs, flapped) for cs, flapped in ((aero.cruise, False), (aero.flaps_down, True))
            if cs is not None]
    # Through ``keyed``: two sets with one name used to collapse to one entry
    # and drop 14 SELECT rows with nothing said (review 2026-08-22 PB-5).
    return {name: flapped for name, (_cs, flapped)
            in keyed(sets, lambda t: t[0].name, "Coefficient set").items()}


def wing_lift_slope_per_rad(project: Project) -> Optional[float]:
    """SELECT's AW derived from the cruise aero set (note 36, OV-2; C210-36).

    McMaster's AW is the uncorrected wing lift-curve slope per **radian**; the
    cruise polynomial's C1 is the same slope per degree (FLTLOADS), so the
    derivation is ``C1 * 57.3`` -- and :func:`select_htail_gust` divides it
    back by 57.3 at the point of use, exactly as it does the typed value.
    ``None`` when there is no cruise set or its C1 is 0.
    """
    aero = project.aero_coeffs
    cs = aero.cruise if aero is not None else None
    if cs is None or len(cs.lift) < 2 or not cs.lift[1]:
        return None
    return cs.lift[1] * DEG_PER_RAD


def derived_elevator_area(ti: TailLoadsInput) -> float:
    """SE: the typed value, else the sum of its own hinge halves (#95, C210-5).

    One owner for the elevator-area triple instead of three independently-typed
    views of one surface: a blank SE derives as SEFWDHL + SEAFTHL. A typed SE
    that disagrees with the halves is legal and warned, never corrected
    (``validation.elevator_area_mismatch``). Standalone -- not folded into
    :func:`effective_tail_inputs` alone -- because the discrete control-load
    split (``tail_span``) needs the derived SE without that function's ARW
    refusal, which its geometry-only read has no business tripping.
    """
    return ti.elevator_area_sqft or (
        ti.elevator_fwd_hinge_sqft + ti.elevator_aft_hinge_sqft)


def derived_rudder_area(vt: VTailLoadsInput) -> float:
    """SR: the typed value, else SRFWDHL + SRAFTHL (#95, C210-5); see
    :func:`derived_elevator_area`."""
    return vt.rudder_area_sqft or (
        vt.rudder_fwd_hinge_sqft + vt.rudder_aft_hinge_sqft)


def effective_tail_inputs(project: Project) -> Optional[TailLoadsInput]:
    """The h-tail inputs with the note 36 falsy-derives resolved (OV-1/OV-5).

    A blank ``aspect_ratio_wing`` derives from the consolidated planform AR
    (:func:`~sloads.derived_geometry.wing_aspect_ratio`); a blank
    ``wing_lift_slope_per_rad`` from :func:`wing_lift_slope_per_rad`; a blank
    ``elevator_area_sqft`` from its hinge halves (C210-5). Since #25 step 2
    (design note 54 D-54.1) **every blank field of the planform-geometry
    group** -- ``HTAIL_BOUNDARY_DERIVED``'s membership -- derives from the
    entered boundary lines through
    :func:`sloads.tail_geometry.boundary_derived_scalars`: the tail's own
    area/semispan/AR and 25/50 %-MAC stations from its polylines, the
    elevator's area from its resolved planform, the hinge halves from the
    entered ``hinge_line``. Typed values pass through untouched, and so does
    the stored slice -- the resolved values live on a local copy (the
    ``landing.build_landing`` effective-input pattern), never written back.
    An ARW that resolves to 0 -- blank and underivable -- is refused by name
    here rather than reaching the downwash term, which divides by it
    unguarded (C210-36; the pre-note failure was a bare ``ZeroDivisionError``).
    """
    from ..models.inputs import HTAIL_BOUNDARY_DERIVED
    from ..tail_geometry import HTAIL, boundary_derived_scalars

    ti = project.tail_loads
    if ti is None:
        return None
    boundary = boundary_derived_scalars(project, HTAIL)
    updates: Dict[str, float] = {
        name: boundary[name]
        for name, surface in HTAIL_BOUNDARY_DERIVED.items()
        if surface != "wing" and not getattr(ti, name) and boundary.get(name)
    }
    # default: blank derives from the wing; a wing that cannot answer is refused below
    arw = ti.aspect_ratio_wing or (wing_aspect_ratio(project) or 0.0)
    aw = ti.wing_lift_slope_per_rad or (wing_lift_slope_per_rad(project) or 0.0)
    boundary_se = updates.pop("elevator_area_sqft", 0.0)
    # default: blank derives from the planform or the hinge split; zero is then the entered area
    se = (derived_elevator_area(ti) or boundary_se
          or updates.get("elevator_fwd_hinge_sqft", 0.0)
          + updates.get("elevator_aft_hinge_sqft", 0.0))
    if arw <= 0.0:
        raise ValueError(
            "the rational h-tail loads need the wing aspect ratio (ARW): "
            "geometry.empennage.htail.aspect_ratio_wing is 0/unset and there is "
            "no integrable wing planform to derive it from -- the downwash "
            "E = 114.6*CL/(pi*ARW) divides by it. Enter it on the Geometry "
            "page, or add the wing planform.")
    if (not updates and arw == ti.aspect_ratio_wing
            and aw == ti.wing_lift_slope_per_rad
            and se == ti.elevator_area_sqft):
        return ti
    # Every key is a float planform field; the cast only tells mypy so, now that
    # TailLoadsInput also holds a str (``stabiliser``, design note 73).
    return replace(ti, aspect_ratio_wing=arw, wing_lift_slope_per_rad=aw,
                   elevator_area_sqft=se, **cast(Dict[str, Any], updates))


def effective_vtail_inputs(project: Project) -> Optional[VTailLoadsInput]:
    """The v-tail inputs with the note 36 falsy-derives resolved (#95, C210-3/5).

    :func:`effective_tail_inputs`' v-tail sibling, same contract: a blank
    rudder area SR derives as the sum of its hinge halves (SRFWDHL + SRAFTHL,
    C210-5) and a blank wing span B from the WINGGEOM ``wing`` planform's own
    span (:func:`~sloads.derived_geometry.wing_span_in`, C210-3 -- the typed
    copy disagreed with the integrator's 441 in on the C210 build). Since #25
    step 2 (D-54.1) every blank ``VTAIL_BOUNDARY_DERIVED`` field likewise
    derives from the entered boundary lines
    (:func:`sloads.tail_geometry.boundary_derived_scalars`): the fin's
    area/span/MAC/AR and MAC stations, the rudder's area, the hinge halves.
    Typed values pass through untouched, resolved values live on a local
    copy, and every SELECT/ONENGOUT consumer reads through here rather than
    the raw slice, so a derived SR reaches the 23.367 simulation too (rule 4).
    """
    from ..models.inputs import VTAIL_BOUNDARY_DERIVED
    from ..tail_geometry import VTAIL, boundary_derived_scalars

    vt = project.vtail_loads
    if vt is None:
        return None
    boundary = boundary_derived_scalars(project, VTAIL)
    updates: Dict[str, float] = {
        name: boundary[name]
        for name, surface in VTAIL_BOUNDARY_DERIVED.items()
        if surface != "wing" and not getattr(vt, name) and boundary.get(name)
    }
    boundary_sr = updates.pop("rudder_area_sqft", 0.0)
    # default: blank derives from the planform or the hinge split; zero is then the entered area
    sr = (derived_rudder_area(vt) or boundary_sr
          or updates.get("rudder_fwd_hinge_sqft", 0.0)
          + updates.get("rudder_aft_hinge_sqft", 0.0))
    span = vt.wing_span_in or (wing_span_in(project) or 0.0)
    if not updates and sr == vt.rudder_area_sqft and span == vt.wing_span_in:
        return vt
    return replace(vt, rudder_area_sqft=sr, wing_span_in=span, **updates)


def resolved_full_down_aileron_deg(project: Project) -> float:
    """SELECT's DN, falsy-deriving from the aileron's own deflection limit
    (note 36, OV-2; C210-38): the 23.349(b) steady-roll torsion and the aileron
    loads used to ask for the same full-down deflection on two pages with no
    cross-check. A typed ``select_input.full_down_aileron_deg`` overrides
    (``aileron_deflection_mismatch`` warns when the two disagree); blank reads
    ``aileron_loads.down_deflection_deg`` -- the owner, since AILERON is where
    the surface's travel is entered.
    """
    si = project.select_input
    # default: blank derives from the aileron page (note 36, OV-2)
    typed = si.full_down_aileron_deg if si is not None else 0.0
    if typed:
        return typed
    ail = project.aileron_loads
    # default: no aileron input either: no deflection, so no steady-roll increment
    return ail.down_deflection_deg if ail is not None else 0.0


def _cg_map(project: Project) -> Dict[str, CgCase]:
    """CG-case name -> case, for every lookup a V-n row makes; a duplicate name
    is refused here rather than collapsed (``sloads.selectors.keyed``)."""
    return keyed(flight_cases(project), lambda c: c.name, "CG case")


def select_htail_balancing(project: Project,
                           envelope: Optional[EnvelopeResult] = None) -> List[CriticalCondition]:
    """Select the largest up and down rational balancing tail loads (FAR 23.421),
    flaps retracted and -- when the flapped V-n envelope is present -- flaps
    extended (excluding the off-pipeline LEV LAND point)."""
    ti = project.tail_loads
    fl = project.flight_loads
    wr = wing_reference(project)
    if ti is None or fl is None or wr is None:
        return []
    ti = effective_tail_inputs(project)   # OV-1: blank ARW/AW derive
    assert ti is not None
    cg_map = _cg_map(project)
    flaps: Dict[str, bool] = flaps_by_config_name(project)

    retracted: List[Tuple[VnPoint, HtailBalance]] = []
    extended: List[Tuple[VnPoint, HtailBalance]] = []
    for p in _resolve_envelope(project, envelope).vn:
        cg = _cg_case(cg_map, p)
        bucket = extended if flaps.get(p.config, False) else retracted
        if bucket is extended and p.condition == "LEV LAND":
            continue
        bucket.append((p, htail_balance(p, cg, wr.xw, wr.zw, ti)))

    def emit(label: str, pick) -> CriticalCondition:
        p, b = pick
        return _htail_condition(label, "23.421", p, b.lt, [
            LoadValue("AoA load LT25 (cp 25%)", b.lt25, "lb", key="aoa_load_lt25_cp_25_pct"),
            LoadValue("Camber/elevator load LT50 (cp 50%)", b.lt50, "lb", key="camber_elevator_load_lt50_cp_50_pct"),
            LoadValue("Tail angle of attack AT", b.at, "deg", key="tail_angle_of_attack_at"),
            LoadValue("Elevator deflection (TE dn +)", b.delta, "deg", key="elevator_deflection_te_dn"),
            LoadValue("CP of total load", b.cp, "% tail MAC", key="cp_of_total_load"),
            LoadValue("V (EAS)", p.v_eas_kt, "kt(EAS)", key="v_eas"),
        ], lt25=b.lt25, lt50=b.lt50,
            # The same locals as the loose LoadValues above (AS-6): screen and
            # structure cannot disagree.
            alpha_tail_deg=b.at, delta_deg=b.delta, ti=ti)

    out: List[CriticalCondition] = []
    if retracted:
        out.append(emit("BAL UP RETRACTED", extreme(retracted, lambda pb: pb[1].lt)))
        out.append(emit("BAL DN RETRACTED", extreme(retracted, lambda pb: pb[1].lt, largest=False)))
    if extended:
        out.append(emit("BAL UP EXTENDED", extreme(extended, lambda pb: pb[1].lt)))
        out.append(emit("BAL DN EXTENDED", extreme(extended, lambda pb: pb[1].lt, largest=False)))
    return out


def _htail_condition(label: str, far: str, p: VnPoint, total_lt: float,
                     extra: List[LoadValue], lt25: Optional[float] = None,
                     lt50: Optional[float] = None,
                     alpha_tail_deg: Optional[float] = None,
                     delta_deg: Optional[float] = None,
                     ti: Optional[TailLoadsInput] = None,
                     note: str = "") -> CriticalCondition:
    """Build an htail :class:`CriticalCondition` whose first load is the total.

    ``lt25``/``lt50`` are the angle-of-attack (25% MAC) and camber (50% MAC) split
    TAILDIST distributes chordwise; ``lt25 + lt50 == total_lt``.

    ``alpha_tail_deg``/``delta_deg`` are the case's published aero state (note
    35, AS-2: the state the method actually used -- see
    :class:`CriticalCondition`); ``q_psf`` is stamped here from the governing
    point itself, so no emitter can publish a q that is not its own point's.

    **The elevator load is published here, once, for every condition** (note 44
    §17 OR-132, admitted under OR-15 on 2026-09-06). It is
    :func:`elevator_load` of the split this constructor already holds -- the
    camber share aft of the hinge plus the angle-of-attack share -- so every
    caller that states a split states the load its control surface carries, and
    none of them states it a second way. Before this it was emitted at two of
    nine call sites, so the report's critical-case table would have had a blank
    control-surface column on seven rows for no reason the analysis could give.
    Appended last rather than woven in, so the pre-existing loads keep their
    order and the two conditions that already carried one keep its position.
    """
    loads = [LoadValue("Total tail load", total_lt, "lb", key="total_tail_load"), *extra]
    if ti is not None and lt25 is not None and lt50 is not None \
            and not any(v.key == "elevator_load" for v in loads):
        loads.append(LoadValue("Elevator load", elevator_load(lt50, lt25, ti), "lb",
                               key="elevator_load"))
    return CriticalCondition(
        component="htail", label=label, far_reference=far, case=p.case,
        loads=loads,
        lt25=lt25, lt50=lt50, alpha_tail_deg=alpha_tail_deg, delta_deg=delta_deg,
        q_psf=dynamic_pressure_psf(p.v_eas_kt), note=note)


def _ef(defl: float, se2st: float) -> float:
    """The elevator's large-deflection effectiveness factor EF (SELECT.BAS
    subroutine 10000); see :func:`sloads.modules._vtail.large_deflection_factor`."""
    return large_deflection_factor(defl, se2st, surface="elevator")


def elevator_load_parts(lt50: float, lt25: float,
                        ti: TailLoadsInput) -> Tuple[float, float]:
    """``(camber share, angle-of-attack share)`` of the elevator load.

    The two terms of :func:`elevator_load`, returned separately because the
    discrete control-surface load path (plan 09 T6, decision T-12) has to take
    each one back out of the distribution at *its own* chord station -- the
    camber share off the 50 % line and the AoA share off the 25 %, which is where
    TAILDIST puts them. Their sum is the same expression, in the same order, so
    :func:`elevator_load` is unchanged to the bit.
    """
    se, st = ti.elevator_area_sqft, ti.htail_area_sqft
    cam = (ti.elevator_fwd_hinge_sqft + 0.5 * ti.elevator_aft_hinge_sqft) * lt50 / (st - ti.elevator_aft_hinge_sqft)
    att = 0.5 * (se / (0.75 * st)) * lt25 / st * se
    return cam, att


def elevator_load(lt50: float, lt25: float, ti: TailLoadsInput) -> float:
    """Load carried by the elevator: the camber-load share aft of the hinge plus the
    angle-of-attack-load share (SELECT.BAS 5216-5218)."""
    cam, att = elevator_load_parts(lt50, lt25, ti)
    return cam + att


def select_htail_maneuver(project: Project,
                          envelope: Optional[EnvelopeResult] = None) -> List[CriticalCondition]:
    """The unchecked (FAR 23.423(a)) and checked (23.423(b)) maneuver tail loads,
    flaps retracted: full elevator deflection at the 1g VA points (unchecked) and a
    pitch-acceleration increment at the VC/VD points (checked)."""
    ti, fl = project.tail_loads, project.flight_loads
    wr = wing_reference(project)
    if ti is None or fl is None or wr is None:
        return []
    ti = effective_tail_inputs(project)   # OV-1: blank ARW/AW derive
    assert ti is not None
    cg_map = _cg_map(project)
    np_ = design_inputs(project).n_pos
    lf_in = airplane_length_in(project)
    aht = lift_curve_slope(ti.aspect_ratio_htail)
    # default: guards the division: a tail with no area has no area ratio
    se2st = ti.elevator_area_sqft / ti.htail_area_sqft if ti.htail_area_sqft else 0.0
    vn = _resolve_envelope(project, envelope).vn

    def bal(p: VnPoint):
        return htail_balance(p, _cg_case(cg_map, p), wr.xw, wr.zw, ti)

    def pitch_moment(p: VnPoint, increment_lb: float) -> float:
        """The unbalanced pitching moment about the CG, **+My nose up**.

        The manual prints this in its own **CRITICAL FUSELAGE LOADS** summary
        (Ref 1 p198, blocks 4 and 5), which is why it is published here and not
        recomputed there: the fuselage page states the number the tail analysis
        made, so the two pages cannot drift (note 44 OR-109/OR-111).

        ``increment_lb`` is the tail force the balance leaves unbalanced, up
        positive, acting at the 50 % tail MAC; the arm runs aft from the CG to
        it. An up force aft of the CG pitches the nose down, so the moment is
        ``-increment * arm`` in the sstandards sense (CONVENTIONS: +My nose up).
        For the unchecked cases the increment is the elevator-deflection camber
        load differenced against the balanced ``LT50``; for the checked cases it
        is the pitch-acceleration force ``L5T``/``L6T``. SELECT.BAS::

            5210  PITCHMOMH5CASE = -(LT50UPTEUNCK - LT50) * (XT50 - XXCG(H5CASE))
            5262  PITCHMOMH6CASE = -(LT50DNTEUNCK - LT50) * (XT50 - XXCG(H6CASE))
            5410  PITCHMOMH7CASE = L5T * (XT50 - XXCG(I))
            5560  PITCHMOMH8CASE = L6T * (XT50 - XXCG(I))

        **Approved correction (#529 item 23, 2027-01-01):** lines 5410/5560 do
        not negate, so the original's checked moments carry the opposite sign
        to its unchecked ones for the same direction of load. sloads negates
        both; the checked pull-up of Appendix A p. 198 block 5, printed
        -43170.23, is delivered +43170.23
        (``docs/20_theory/02_approved_corrections.md`` §SELECT-pitch-sign).
        """
        return -increment_lb * (ti.xt50 - _cg_case(cg_map, p).xcg)

    def in_cg(p: VnPoint) -> bool:
        # Flaps-down rows are out of this search by condition; a row whose CG
        # case is missing is not filtered out here -- it refuses (CR-B-4).
        _cg_case(cg_map, p)
        return not p.config.upper().startswith("LAND")

    out: List[CriticalCondition] = []
    bal_a = [p for p in vn if p.condition == "BAL A" and in_cg(p)]
    if bal_a:
        # Unchecked: full TE-up (down load) / TE-down (up load) elevator at the 1g VA.
        for label, far, edefl, sign, want_min in (
            ("UNCHECKED MAN DN", "23.423(a)(1)", ti.elevator_te_up_deg, -1.0, True),
            ("UNCHECKED MAN UP", "23.423(a)(2)", ti.elevator_te_down_deg, +1.0, False),
        ):
            def total(p: VnPoint, edefl=edefl, sign=sign):
                b = bal(p)
                lt50 = sign * edefl * ti.elevator_effectiveness * _ef(edefl, se2st) * aht / DEG_PER_RAD \
                    * dynamic_pressure_psf(p.v_eas_kt) * ti.htail_area_sqft
                return b.lt25 + lt50, b, lt50
            p = extreme(bal_a, lambda p: total(p)[0], largest=not want_min)
            tot, b, lt50 = total(p)
            out.append(_htail_condition(label, far, p, tot, [
                LoadValue("Balanced tail load", b.lt, "lb", key="balanced_tail_load"),
                LoadValue("AoA load (cp 25%)", b.lt25, "lb", key="aoa_load_cp_25_pct"),
                LoadValue("Elevator-deflection increment (cp 50%)", lt50, "lb",
                    key="elevator_deflection_increment_cp_50_pct"),
                LoadValue("Elevator load", elevator_load(lt50, b.lt25, ti), "lb", key="elevator_load"),
                LoadValue("Elevator deflection", sign * edefl, "deg", key="elevator_deflection"),
                LoadValue("Unbalanced moment about CG", pitch_moment(p, lt50 - b.lt50),
                          "lb-in", key="unbalanced_moment_about_cg"),
            ], lt25=b.lt25, lt50=lt50,
                # Trim AT plus the signed full throw (AS-2): the state the
                # 23.423(a) method actually used.
                alpha_tail_deg=b.at, delta_deg=sign * edefl, ti=ti))

    # Checked: pitch-acceleration increment T = Iyy*theta_ddot/(arm) at VC/VD.
    inertias = flight_inertias(project)

    def iyy(p: VnPoint) -> float:
        own = inertias[p.cg].iyy if inertias is not None else None
        if own is not None:
            return own               # the point's own loading (design note 86, #487)
        # Slender rod I = m*L^2/12 (the 12 is geometric, not in/ft), x0.44.
        # Oracle-locked: the manual's own estimate, "Iyy=.44*W*L^2/32/12 rather
        # than the precise Iyy calculated by the program WTONECG.BAS", which it
        # calls slightly conservative (Ref 1 p75).
        return cg_map[p.cg].weight_lb * (lf_in / IN_PER_FT) ** 2 / G / 12.0 * 0.44

    def theta_ddot(p: VnPoint) -> float:
        # 23.423(b) is symmetric: +/-39/V*n(n-1.5) nose-up and nose-down (Ref 1
        # p73; CAM 3.216(c) +/-45/V, V in mph). The -26 nose-down is 25.331(c)(2)
        # only (Lomax eq 2.38 p24), kept-conservative here (#407).
        return 39.0 * np_ * (np_ - 1.5) / p.v_eas_kt

    def increment(p: VnPoint) -> float:
        return iyy(p) * theta_ddot(p) / ((ti.xt50 - cg_map[p.cg].xcg) / IN_PER_FT)

    bal_cd = [p for p in vn if p.condition in ("BAL C", "BAL D") and in_cg(p)]
    man_cd = [p for p in vn if p.condition in ("MAN C", "MAN D") and in_cg(p)]
    if bal_cd:
        p = extreme(bal_cd, lambda p: bal(p).lt - increment(p), largest=False)   # largest down
        b = bal(p)
        out.append(_htail_condition("CHECKED MAN DN", "23.423(b)", p, b.lt - increment(p), [
            LoadValue("Balanced tail load", b.lt, "lb", key="balanced_tail_load"),
            LoadValue("Maneuver load increment", -increment(p), "lb", key="maneuver_load_increment"),
            LoadValue("Pitch inertia Iyy", iyy(p), "slug-ft^2", key="pitch_inertia_iyy"),
            LoadValue("Unbalanced moment about CG", pitch_moment(p, -increment(p)),
                      "lb-in", key="unbalanced_moment_about_cg")],
            # The increment acts at the tail's 50 % chord: "T = the unbalanced
            # load increment times the distance of the cg to .5 mac of the
            # tail" (Reference 1 Ch 9 p. 74; SELECT.BAS LT50UNBALH7CASE,
            # Appendix C p. 436). The balanced LT50 stays with it in both
            # conditions (#506): Appendix A p. 237 prints condition 8 so and
            # condition 7 without it, 5.34 lb apart.
            lt25=b.lt25, lt50=b.lt50 - increment(p), ti=ti,
            # Trim AT only; delta_deg stays None -- the 23.423(b) increment is
            # the pitching-acceleration inertia term, no delta in the method
            # (AS-2/AS-4; the display states the reason).
            alpha_tail_deg=b.at, note=_inertia_note("Pitch", inertias, p)))
    if man_cd:
        p = extreme(man_cd, lambda p: bal(p).lt + increment(p))   # largest up
        b = bal(p)
        out.append(_htail_condition("CHECKED MAN UP", "23.423(b)", p, b.lt + increment(p), [
            LoadValue("Balanced tail load", b.lt, "lb", key="balanced_tail_load"),
            LoadValue("Maneuver load increment", increment(p), "lb", key="maneuver_load_increment"),
            LoadValue("Pitch inertia Iyy", iyy(p), "slug-ft^2", key="pitch_inertia_iyy"),
            LoadValue("Unbalanced moment about CG", pitch_moment(p, increment(p)),
                      "lb-in", key="unbalanced_moment_about_cg")],
            # at the 50 % chord, as the pull-up above (LT50UNBALH8CASE)
            lt25=b.lt25, lt50=b.lt50 + increment(p), alpha_tail_deg=b.at, ti=ti,
            note=_inertia_note("Pitch", inertias, p)))
    return out


def select_htail_gust(project: Project,
                      envelope: Optional[EnvelopeResult] = None) -> List[CriticalCondition]:
    """Up and down gust tail loads, flaps retracted (FAR 23.425(a)(1)): the initial
    balancing load plus the rational gust increment at the BAL C / BAL D points."""
    ti, fl = project.tail_loads, project.flight_loads
    wr = wing_reference(project)
    if ti is None or fl is None or wr is None:
        return []
    ti = effective_tail_inputs(project)   # OV-1: blank ARW/AW derive
    assert ti is not None
    cg_map = _cg_map(project)
    aht = lift_curve_slope(ti.aspect_ratio_htail)
    aw, arw = ti.wing_lift_slope_per_rad, ti.aspect_ratio_wing
    mac_ft = wr.mac / IN_PER_FT
    vn = _resolve_envelope(project, envelope).vn

    def gust_increment(p: VnPoint) -> float:
        w = cg_map[p.cg].weight_lb
        ude = gust_ude_fps("C" if p.condition == "BAL C" else "D", p.altitude_ft)
        rho = density_ratio(p.altitude_ft) * RHO_SL
        ug = 2.0 * (w / wr.s_sqft) / (rho * mac_ft * aw * G)
        kg = gust_alleviation_factor(ug)
        return (kg * ude * p.v_eas_kt * ti.htail_area_sqft * aht
                * (1.0 - 36.0 * (aw / DEG_PER_RAD) / arw) / GUST_LOAD_FACTOR_DIVISOR)

    bal_cd = [p for p in vn if p.condition in ("BAL C", "BAL D")
              and p.cg in cg_map and not p.config.upper().startswith("LAND")]
    if not bal_cd:
        return []

    def bal_full(p: VnPoint) -> HtailBalance:
        return htail_balance(p, cg_map[p.cg], wr.xw, wr.zw, ti)

    def bal_lt(p: VnPoint) -> float:
        return bal_full(p).lt

    out: List[CriticalCondition] = []
    up = extreme(bal_cd, lambda p: bal_lt(p) + gust_increment(p))
    b = bal_full(up)
    out.append(_htail_condition("GUST UP RETRACTED", "23.425(a)(1)", up,
                                b.lt + gust_increment(up), [
        LoadValue("Balanced tail load", b.lt, "lb", key="balanced_tail_load"),
        LoadValue("Gust increment (cp 25%)", gust_increment(up), "lb", key="gust_increment_cp_25_pct")],
        lt25=b.lt25 + gust_increment(up), lt50=b.lt50,
        alpha_tail_deg=b.at, delta_deg=b.delta, ti=ti))
    dn = extreme(bal_cd, lambda p: bal_lt(p) - gust_increment(p), largest=False)
    b = bal_full(dn)
    out.append(_htail_condition("GUST DN RETRACTED", "23.425(a)(1)", dn,
                                b.lt - gust_increment(dn), [
        LoadValue("Balanced tail load", b.lt, "lb", key="balanced_tail_load"),
        LoadValue("Gust increment (cp 25%)", -gust_increment(dn), "lb", key="gust_increment_cp_25_pct")],
        lt25=b.lt25 - gust_increment(dn), lt50=b.lt50,
        alpha_tail_deg=b.at, delta_deg=b.delta, ti=ti))

    # Flaps extended (FAR 23.425(a)(2)): the BAL VF points with a 25 fps gust at
    # sea-level density (FLTLOADS.BAS 5700-5910).
    def flap_gust_increment(p: VnPoint) -> float:
        w = cg_map[p.cg].weight_lb
        ug = 2.0 * (w / wr.s_sqft) / (RHO_SL * mac_ft * aw * G)
        kg = gust_alleviation_factor(ug)
        return (kg * 25.0 * p.v_eas_kt * ti.htail_area_sqft * aht
                * (1.0 - 36.0 * (aw / DEG_PER_RAD) / arw) / GUST_LOAD_FACTOR_DIVISOR)

    bal_vf = [p for p in vn if p.condition == "BAL VF" and p.cg in cg_map]
    if bal_vf:
        up = extreme(bal_vf, lambda p: bal_lt(p) + flap_gust_increment(p))
        b = bal_full(up)
        out.append(_htail_condition("GUST UP EXTENDED", "23.425(a)(2)", up,
                                    b.lt + flap_gust_increment(up), [
            LoadValue("Balanced tail load", b.lt, "lb", key="balanced_tail_load"),
            LoadValue("Gust increment (cp 25%)", flap_gust_increment(up), "lb", key="gust_increment_cp_25_pct")],
            lt25=b.lt25 + flap_gust_increment(up), lt50=b.lt50,
        alpha_tail_deg=b.at, delta_deg=b.delta, ti=ti))
        dn = extreme(bal_vf, lambda p: bal_lt(p) - flap_gust_increment(p), largest=False)
        b = bal_full(dn)
        out.append(_htail_condition("GUST DN EXTENDED", "23.425(a)(2)", dn,
                                    b.lt - flap_gust_increment(dn), [
            LoadValue("Balanced tail load", b.lt, "lb", key="balanced_tail_load"),
            LoadValue("Gust increment (cp 25%)", -flap_gust_increment(dn), "lb", key="gust_increment_cp_25_pct")],
            lt25=b.lt25 - flap_gust_increment(dn), lt50=b.lt50,
        alpha_tail_deg=b.at, delta_deg=b.delta, ti=ti))
    return out


# Approved oracle deviation (M1-4, approved 2026-07-20): restore the full SELECT.BAS
# 23.427 candidate set, i.e. include the unchecked maneuvers. See the module note
# below and docs/20_theory/00_theory_sources.md; registered in
# ``docs/20_theory/02_approved_corrections.md`` §23.427(a).
_UNSYMMETRICAL_DEVIATION_NOTE = (
    "Approved oracle deviation (M1-4): the 23.427(a) unsymmetrical search includes "
    "the unchecked-maneuver conditions, per SELECT.BAS lines 6070-6175 (Ref 1 "
    "Appendix C p440-441) and 23.427(a)'s scope ('the loads prescribed in 23.421 "
    "through 23.425'). The Appendix A sample output (total -1111.8, governed by "
    "GUST -C) is a stale printout from a superseded SELECT.BAS that excluded the "
    "unchecked cases; it disagrees with its own Appendix C listing, which loads "
    "U1CK/U2CK into the candidate array (L(5)/L(6)) and takes the max over all 12."
)


def select_htail_unsymmetrical(htail: List[CriticalCondition], np_: float,
                               ti: Optional[TailLoadsInput] = None,
                               ) -> List[CriticalCondition]:
    """The unsymmetrical horizontal-tail load (FAR 23.427(a)): the largest-magnitude
    symmetric tail load, 100% on one side and 100 - 10*(n-1) percent on the other.

    Approved oracle deviation (M1-4, approved 2026-07-20). SELECT.BAS builds a
    12-condition candidate array (lines 6030-6140) that **includes** the unchecked
    maneuvers (``L(5)=U1CK`` / ``L(6)=U2CK``) and searches all of them for the
    largest magnitude (``FOR I=1 TO 12`` at 6150-6175). 23.427(a) itself applies the
    unsymmetrical distribution to "the loads prescribed in 23.421 **through** 23.425"
    -- which spans 23.423, the unchecked maneuver. Earlier revisions of this module
    filtered the unchecked cases out (citing a CAM 3.216 rationale); that was an
    undocumented, non-conservative deviation from the BASIC and is removed here.

    The unchecked maneuver is frequently the largest H-tail load: on the Appendix A
    GA6 it governs (DN UNCHECKED, ~-1400 lb) over the down gust (-1292.8), so the
    unsymmetrical total moves from the Appendix A printout's -1111.8 to ~-1204.7.
    That printout is itself inconsistent with the Appendix C listing (it selected
    GUST -C, which the listing's full search would not) -- it was produced by a
    superseded SELECT.BAS that excluded the unchecked cases, i.e. the very behavior
    removed here. The listing + 23.427(a) are authoritative; the sample output is not.

    Sign: SELECT.BAS 6180 sets ``RHSIDE = .5*HTMAX*SGN(LT(HZCASE))`` -- half the
    governing magnitude, signed by the source case's balanced tail load. For the
    governing conditions that sign coincides with the condition's own total-load
    sign (verified against Appendix A), so ``rh = 0.5 * total`` reproduces it.
    """
    candidates = list(htail)
    if not candidates:
        return []
    pc = min(100.0 - 10.0 * (np_ - 1.0), 80.0)
    worst = extreme(candidates, lambda c: abs(c.loads[0].value))
    total = worst.loads[0].value
    rh = 0.5 * total
    lh = (pc / 100.0) * rh
    # The chordwise distribution (cond 13) uses the worst symmetric condition's
    # LT25/LT50 split (the unsymmetrical case is the same chordwise shape).
    # The elevator load, scaled the way the total is (note 44 §17 OR-132, owner
    # 2026-09-06). ``lt25``/``lt50`` here are the *governing* condition's, carried
    # unscaled because the chordwise shape is the same one; the case's own total
    # is ``0.5*(1 + pc/100)`` of the governing total, and the elevator's share of
    # a distribution scales with the distribution. Published **beside the RH/LH
    # split and never apart from it**: alone, an elevator load on an
    # unsymmetrical case reads as one surface's load, when the case's whole
    # content is that the two sides differ.
    loads = [LoadValue("Total tail load", rh + lh, "lb", key="total_tail_load"),
             LoadValue("RH side load", rh, "lb", key="rh_side_load"),
             LoadValue("LH side load", lh, "lb", key="lh_side_load"),
             LoadValue("Other-side percent", pc, "%", key="other_side_percent")]
    if ti is not None and worst.lt25 is not None and worst.lt50 is not None and total:
        loads.append(LoadValue(
            "Elevator load", elevator_load(worst.lt50, worst.lt25, ti) * (rh + lh) / total,
            "lb", key="elevator_load"))
    return [CriticalCondition(
        component="htail", label="UNSYMMETRICAL", far_reference="23.427(a)", case=worst.case,
        loads=loads,
        lt25=worst.lt25, lt50=worst.lt50, note=_UNSYMMETRICAL_DEVIATION_NOTE,
        # The aero state is the governing source condition's, copied -- the
        # unsymmetrical case is the same state distributed asymmetrically (AS-2).
        alpha_tail_deg=worst.alpha_tail_deg, delta_deg=worst.delta_deg,
        q_psf=worst.q_psf)]


def select_htail(project: Project, envelope: Optional[EnvelopeResult] = None) -> List[CriticalCondition]:
    """All horizontal-tail critical loads: balancing (23.421), unchecked/checked
    maneuver (23.423), gust (23.425(a)(1)) and the unsymmetrical load taken over
    all of them (23.427(a)); then, where the matrix has a flaps-down envelope, the
    flaps-extended balancing and gust (23.425(a)(2)) loads."""
    if project.tail_loads is None or project.flight_loads is None:
        return []
    out = select_htail_balancing(project, envelope)
    out.extend(select_htail_maneuver(project, envelope))
    out.extend(select_htail_gust(project, envelope))
    out.extend(select_htail_unsymmetrical(out, design_inputs(project).n_pos,
                                          effective_tail_inputs(project)))
    # The flaps-extended conditions follow the rest, so entering the landing
    # coefficient set moves no other condition's id (design note 89 D-89.8).
    return sorted(out, key=lambda c: c.label in EXTENDED_HTAIL_CONDITIONS)


# --------------------------------------------------------------------------- #
# Rational vertical-tail loads (Ch 9; SELECT.BAS subroutine 8300)
# --------------------------------------------------------------------------- #
def _effectv(vt: VTailLoadsInput) -> float:
    """Rudder effectiveness EFFECTV, a cubic in the rudder/tail area ratio SR/SV
    (SELECT.BAS) -- the same dalpha/ddelta chart fit the elevator uses."""
    return rudder_effectiveness(vt.rudder_area_sqft / vt.vtail_area_sqft)


def _avt(vt: VTailLoadsInput) -> float:
    """Vertical-tail lift-curve slope AVT = 2*pi/(1 + 2/ARVT)."""
    return lift_curve_slope(vt.aspect_ratio_vtail)


def _inertia_note(axis: str, inertias: Optional[Dict[str, LoadingInertia]], p: VnPoint,
                  entered: bool = False) -> str:
    """The statement a condition makes of the inertia it used (D-86.9)."""
    source = (inertias[p.cg].statement if inertias is not None
              else "the entered value" if entered else ROD_STATEMENT)
    return f"{axis} inertia: {source}."


def _default_izz(vt: VTailLoadsInput, gw: float, lf_in: float) -> float:
    """Default airplane yaw inertia IZZ (slug-ft^2): wing mass on the span and the
    rest of the empty weight on the airplane length ``lf_in`` (SELECT.BAS 8884;
    LF comes from :func:`derived_geometry.airplane_length_in`, #52)."""
    w_wing = WING_WEIGHT_STAND_IN_FRACTION * gw
    # Two slender rods, I = m*L^2/12 each (the 12 is geometric, not in/ft).
    # Oracle-locked: the listing's own default (SELECT.BAS 8884). An entered
    # ``izz_slugft2`` replaces it on the rod basis (#446, #487).
    return ((w_wing / G) * (vt.wing_span_in / IN_PER_FT) ** 2 / 12.0
            + ((0.62 * gw - w_wing) / G) * (lf_in / IN_PER_FT) ** 2 / 12.0)


def default_side_gust_izz(project: Project) -> Optional[float]:
    """SELECT.BAS's rod-estimate IZZ, or ``None``.

    On ``rod_estimate`` the number a blank ``vtail.izz_slugft2`` uses, and on
    ``distributed`` that of a case with no derivable loading (:func:`_default_izz` with
    the same effective inputs the search resolves), exposed so the registry
    resolver shows the value the calc computes with rather than a second
    spelling of it (#95, C210-25 -- the rod estimate measured +49 % over
    WTONECG's database IZZ on the C210 and nothing on the page said an
    estimate was in play). ``None`` when the inputs to estimate from are
    themselves absent.
    """
    vt = effective_vtail_inputs(project)
    if vt is None or vt.wing_span_in <= 0:
        return None
    gw = max_takeoff_weight(project, required=False)
    if not gw:
        return None
    try:
        return _default_izz(vt, gw, airplane_length_in(project))
    # refusal: no rod-estimate IZZ to show; the search raises the same refusal
    except (ValueError, ZeroDivisionError):
        return None


def _vt_rudder_load(p: VnPoint, vt: VTailLoadsInput) -> float:
    """Side load from full rudder deflection (camber, cp 50% chord)."""
    return (vt.rudder_deflection_deg * vt.rudder_large_deflection_factor * _effectv(vt)
            * _avt(vt) / DEG_PER_RAD * dynamic_pressure_psf(p.v_eas_kt) * vt.vtail_area_sqft)


def _vt_aoa_load(yaw_deg: float, p: VnPoint, vt: VTailLoadsInput) -> float:
    """Side load from a yaw (angle of attack, cp 25% chord)."""
    return yaw_deg * _avt(vt) / DEG_PER_RAD * dynamic_pressure_psf(p.v_eas_kt) * vt.vtail_area_sqft


def rudder_load_parts(lrud: float, lyaw: float,
                      vt: VTailLoadsInput) -> Tuple[float, float]:
    """``(camber share, angle-of-attack share)`` of the load carried by the rudder.

    The vertical tail's counterpart to :func:`elevator_load_parts`, and the same
    two terms ``select_vtail`` has computed inline since C6 -- lifted here, in the
    same order, so the conditions' ``load_on_rudder`` values are unchanged to the
    bit and the discrete control-load path (plan 09 T6, decision T-12) has one
    producer to read instead of a second copy of the arithmetic.

    Source: ``LONRUD2 = (SRFWDHL+.5*SRAFTHL)*LRD/(SV-SRAFTHL) +
    .5*(SR/(.75*SV))*L195/SV*SR``, SELECT.BAS lines 8520 and 8610 (Appendix C
    p. 446); Reference 1 Ch 9 p. 77.
    """
    srf, sra, sv = vt.rudder_fwd_hinge_sqft, vt.rudder_aft_hinge_sqft, vt.vtail_area_sqft
    cam = (srf + 0.5 * sra) * lrud / (sv - sra)
    att = 0.5 * (vt.rudder_area_sqft / (0.75 * sv)) * lyaw / sv * vt.rudder_area_sqft
    return cam, att


def lateral_mass_ratio(weight_lb: float, rho: float, chord_ft: float, slope: float,
                       area_sqft: float, k_over_l: float, *,
                       as_programmed: bool = False) -> float:
    """The lateral mass ratio of 14 CFR 23.443(c) (1-1-16 edition, Amdt 23-48, p. 228):
    ``mu_gt = [2W / (rho c_t g a_vt S_vt)] (K / l_vt)^2``, ``K`` the radius of gyration
    in yaw and ``l_vt`` the arm from the c.g. to the fin's lift centre. The airplane's
    effective mass at the fin is ``Izz / l^2 = m (K/l)^2``, which is what the ratio
    scales.

    ``as_programmed`` is SELECT.BAS's form (Reference 1 Appendix C p. 447, near line
    8910, remark "REGULATIONS INCORRECT SINCE 1978"), which **divides** by
    ``(K/l)^2`` and is what Appendix A p. 199 prints 604 lb with. It is kept to
    reproduce that figure and delivers nothing: the regulation's form is an approved
    correction (#510, ``docs/20_theory/02_approved_corrections.md`` §23.443(c)).
    """
    base = 2.0 * weight_lb / (rho * chord_ft * G * slope * area_sqft)
    return base / k_over_l ** 2 if as_programmed else base * k_over_l ** 2


def _vt_side_gust_terms(p: VnPoint, cg: CgCase, vt: VTailLoadsInput, izz: float, *,
                        as_programmed: bool = False) -> Tuple[float, float]:
    """``(side load, effective sideslip deg)`` of the lateral gust at VC
    (FAR 23.443(c), SELECT.BAS 8840-8930).

    The load is ``Kgt*Ude*V*AVT*SV/498`` with the regulation's mass ratio
    (:func:`lateral_mass_ratio`; ``as_programmed`` gives the .BAS's). The sideslip
    it corresponds to, ``beta = Kgt*Ude/V`` (radians, ``V`` in ft/s), is
    **published** with it (L-7, decision L-7.6) rather than re-derived downstream
    -- the same ``Kgt`` and ``Ude``, so it is the load's own angle and not a
    second opinion of it. Signed for the *computed* case: the returned load is
    ``+fy`` (starboard), which is the wind-from-port, ``-beta`` hand (SC-1).
    """
    av = _avt(vt)
    k = math.sqrt(izz / (cg.weight_lb / G))            # radius of gyration
    rho = density_ratio(p.altitude_ft) * RHO_SL
    lxvt = (vt.xv25 - cg.xcg) / IN_PER_FT                     # tail arm, ft
    ude = gust_ude_fps("C", p.altitude_ft)
    ugt = lateral_mass_ratio(cg.weight_lb, rho, vt.vtail_mac_in / IN_PER_FT, av,
                             vt.vtail_area_sqft, k / lxvt, as_programmed=as_programmed)
    kgt = gust_alleviation_factor(ugt)
    load = kgt * ude * p.v_eas_kt * av * vt.vtail_area_sqft / GUST_LOAD_FACTOR_DIVISOR
    beta_deg = -DEG_PER_RAD * kgt * ude / (p.v_eas_kt * KT_TO_FPS)
    return load, beta_deg


def _vt_side_gust(p: VnPoint, cg: CgCase, vt: VTailLoadsInput, izz: float, *,
                  as_programmed: bool = False) -> float:
    """Lateral gust side load at VC (FAR 23.443(c), SELECT.BAS 8840-8930)."""
    return _vt_side_gust_terms(p, cg, vt, izz, as_programmed=as_programmed)[0]


def vtail_sideslip_derivatives(project: Project, vt: VTailLoadsInput
                             ) -> Tuple[Optional[float], Optional[float]]:
    """The fin's ``(Cy_beta, Cn_beta)`` **per degree, suite sign, about ``xw``**
    (L-7, decision L-7.11) -- built from the very ``AVT``, ``S_v`` and arm that
    make SELECT's sideslip loads, so ``balance``'s static-stability gate (note
    19 G3) sums the fin's and the body's derivatives from their owners.

    ``Cy_beta,fin = -(AVT/57.3) S_v/S_w`` (the ``+beta`` load is ``-fy``, SC-1);
    ``Cn_beta,fin = Cy_beta,fin (x_v25 - x_w)/b`` (``mz = (x - x_ref) fy`` in
    the +aft/+starboard/+up frame -- negative, restoring, for an aft fin).
    ``(None, None)`` when the wing reference (``S``, ``b``, ``xw``) is missing.

    Source: the fin load per degree of sideslip, ``AVT/57.3*Q*SV`` of
    SELECT.BAS line 8690 (Appendix C p. 446), divided by ``q S_w``. The yawing
    moment about ``xw`` and its span normalisation are derived by hand
    (decision L-7.11).
    """
    wr = wing_reference(project)
    if wr is None or wr.s_sqft <= 0.0 or vt.wing_span_in <= 0.0:
        return None, None
    cy = -(_avt(vt) / DEG_PER_RAD) * vt.vtail_area_sqft / wr.s_sqft
    cn = cy * (vt.xv25 - wr.xw) / vt.wing_span_in
    return cy, cn


def select_vtail(project: Project, envelope: Optional[EnvelopeResult] = None) -> List[CriticalCondition]:
    """The four critical vertical-tail loads (FAR 23.441 maneuver / 23.443 gust),
    searched over the V-n ``BAL A`` (VA) and ``BAL C`` (VC) points."""
    vt = effective_vtail_inputs(project)   # #95: blank SR / wing span derive
    fl = project.flight_loads
    if vt is None or fl is None:
        return []
    cg_map = _cg_map(project)
    vn = _resolve_envelope(project, envelope).vn
    bal_a = [p for p in vn if p.condition == "BAL A" and p.cg in cg_map]
    bal_c = [p for p in vn if p.condition == "BAL C" and p.cg in cg_map]
    if not bal_a or not bal_c:
        return []

    # The fin's design weight is the airplane's MTOW, read from its single
    # owner (G-14); the typed override every fixture carried at exactly MTOW
    # was deleted at v80 (design note 71 D-71.4).
    gw = max_takeoff_weight(project, required=False)
    inertias = flight_inertias(project)
    entered = inertias is None and bool(vt.izz_slugft2)

    def izz(p: VnPoint) -> float:
        own = inertias[p.cg].izz if inertias is not None else None
        if own is not None:
            return own               # the point's own loading (design note 86 Q3, #487)
        return (vt.izz_slugft2 if entered else
                _default_izz(vt, gw, airplane_length_in(project)))
    cy_vtail, cn_vtail = vtail_sideslip_derivatives(project, vt)
    out: List[CriticalCondition] = []

    # 1. Sudden full rudder deflection (FAR 23.441(a)(1)) -- largest rudder load.
    p1 = extreme(bal_a, lambda p: _vt_rudder_load(p, vt))
    lv = _vt_rudder_load(p1, vt)
    on_rudder1 = math.fsum(rudder_load_parts(lv, 0.0, vt))
    out.append(CriticalCondition(
        component="vtail", label="SUDDEN RUDDER", far_reference="23.441(a)(1)", case=p1.case,
        loads=[LoadValue("Total tail load", lv, "lb", key="total_tail_load"),
               LoadValue("Load on rudder", on_rudder1, "lb", key="load_on_rudder"),
               LoadValue("V (EAS)", p1.v_eas_kt, "kt(EAS)", key="v_eas")],
        lt25=0.0, lt50=lv,
        beta_deg=0.0, cy_beta_fin=cy_vtail, cn_beta_fin=cn_vtail,
        # Fin AoA is 0 by the method (23.441(a)(1): deflection before yaw);
        # the state is the input full-rudder throw at the governing point.
        alpha_tail_deg=0.0, delta_deg=vt.rudder_deflection_deg,
        q_psf=dynamic_pressure_psf(p1.v_eas_kt)))

    # 2. Yaw to sideslip 19.5 deg, rudder held full (FAR 23.441(a)(2)) -- largest down.
    def total2(p: VnPoint) -> float:
        return _vt_rudder_load(p, vt) + _vt_aoa_load(-19.5, p, vt)
    p2 = extreme(bal_a, total2, largest=False)
    lrud, lyaw = _vt_rudder_load(p2, vt), _vt_aoa_load(-19.5, p2, vt)
    on_rudder2 = math.fsum(rudder_load_parts(lrud, lyaw, vt))
    out.append(CriticalCondition(
        component="vtail", label="YAW TO SIDESLIP", far_reference="23.441(a)(2)", case=p2.case,
        loads=[LoadValue("Total tail load", lrud + lyaw, "lb", key="total_tail_load"),
               LoadValue("Load due to yaw 19.5deg (cp 25%)", lyaw, "lb", key="load_due_to_yaw_19_5deg_cp_25_pct"),
               LoadValue("Load due to rudder (cp 50%)", lrud, "lb", key="load_due_to_rudder_cp_50_pct"),
               LoadValue("Load on rudder", on_rudder2, "lb", key="load_on_rudder")],
        lt25=lyaw, lt50=lrud,
        beta_deg=19.5, cy_beta_fin=cy_vtail, cn_beta_fin=cn_vtail,
        # The fin AoA the method feeds _vt_aoa_load: opposite sign to beta_deg,
        # which is the SC-1 restatement (AS-3).
        alpha_tail_deg=-19.5, delta_deg=vt.rudder_deflection_deg,
        q_psf=dynamic_pressure_psf(p2.v_eas_kt)))

    # 3. Yaw 15 deg, rudder neutral (FAR 23.441(a)(3)) -- largest down.
    p3 = extreme(bal_a, lambda p: _vt_aoa_load(-15.0, p, vt), largest=False)
    # The rudder is neutral here, so the load it carries is the aft-of-hinge
    # share of the fin's angle-of-attack load alone -- ``rudder_load_parts``'s
    # own second term, asked of the one owner rather than spelled again
    # (note 44 §17 OR-132). Published on every fin condition for the reason the
    # elevator load is published on every h-tail one: a critical-case table with
    # a blank control-surface column states nothing the analysis cannot supply.
    out.append(CriticalCondition(
        component="vtail", label="YAW 15 NEUTRAL", far_reference="23.441(a)(3)", case=p3.case,
        loads=[LoadValue("Total tail load (cp 25%)", _vt_aoa_load(-15.0, p3, vt), "lb",
            key="total_tail_load_cp_25_pct"),
               LoadValue("Load on rudder",
                         math.fsum(rudder_load_parts(0.0, _vt_aoa_load(-15.0, p3, vt), vt)),
                         "lb", key="load_on_rudder")],
        lt25=_vt_aoa_load(-15.0, p3, vt), lt50=0.0,
        beta_deg=15.0, cy_beta_fin=cy_vtail, cn_beta_fin=cn_vtail,
        alpha_tail_deg=-15.0, delta_deg=0.0,
        q_psf=dynamic_pressure_psf(p3.v_eas_kt)))

    # 4. Lateral gust at VC (FAR 23.443(c)) -- largest.
    p4 = extreme(bal_c, lambda p: _vt_side_gust(p, cg_map[p.cg], vt, izz(p)))
    gust_load, gust_beta = _vt_side_gust_terms(p4, cg_map[p4.cg], vt, izz(p4))
    out.append(CriticalCondition(
        component="vtail", label="SIDE GUST", far_reference="23.443(c)", case=p4.case,
        loads=[LoadValue("Total tail load (cp 25%)", gust_load, "lb",
            key="total_tail_load_cp_25_pct"),
               LoadValue("Yaw inertia IZZ", izz(p4), "slug-ft^2", key="yaw_inertia_izz"),
               # Rudder neutral in a gust, so the same angle-of-attack share the
               # yaw-15 case carries (OR-132). Appended after the pre-existing
               # values rather than beside the load it belongs with, so the
               # publication stays strictly additive and no shipped CSV column
               # changes position -- OR-13 admits additive, and a reorder is not.
               LoadValue("Load on rudder",
                         math.fsum(rudder_load_parts(0.0, gust_load, vt)),
                         "lb", key="load_on_rudder")],
        lt25=gust_load, lt50=0.0,
        beta_deg=gust_beta, cy_beta_fin=cy_vtail, cn_beta_fin=cn_vtail,
        # The effective gust AoA on the fin, -beta in the SC-1 hand -- the very
        # Kgt*Ude/V that made the load, so lt25 = alpha*AVT/57.3*q*SV holds
        # exactly. q_psf stays None: 23.443(c) is linear in V, no q term (AS-4).
        alpha_tail_deg=-gust_beta, delta_deg=0.0,
        note=_inertia_note("Yaw", inertias, p4, entered)))
    return out


# --------------------------------------------------------------------------- #
# Critical fuselage conditions (Ch 9; SELECT.BAS subroutine 4000)
# --------------------------------------------------------------------------- #


def derived_wing_weight(project: Project) -> Optional[float]:
    """The wing group's empty weight from the weight data base (lb, both
    sides), or ``None`` when no row is wing-carried (#385, review B9).

    The ``EMPTY``-kind parts the wing reacts (``mass_distribution.wing_parts``:
    structure, and whatever is hung on it -- engines, nacelles, a wing-mounted
    gear -- at each row's wing fraction), **not** the fuel and payload the wing
    may carry in a loading: Ch 9's ``WW`` is the wing's own weight, the term
    that relieves the fuselage reaction ``LZW - NZ*WW`` in every loading
    alike. On the ATR fixture this was 6,540 lb where the stand-in gave 3,314.
    """
    from ..mass_distribution import wing_parts
    from ..models import MassItemKind

    weight = project.weight
    if weight is None or not weight.items:
        return None
    rows = [it for it in wing_parts(weight.items, project) if it.kind == MassItemKind.EMPTY]
    if not rows:
        return None
    return math.fsum(it.weight_lb for it in rows)


def resolved_wing_weight(project: Project) -> float:
    """The ``WW`` the fuselage conditions react (note 36 OV-1, #385): the typed
    ``select_input.wing_weight_lb`` governs; blank derives
    :func:`derived_wing_weight`; with no wing-carried row the Ch 9 stand-in
    ``0.09 x MTOW`` stands, as it did for every value until #385. ``ga6_normal``
    types the stand-in (306 lb) because Appendix A's fuselage conditions are
    computed with it; its data base's wing group is 330 lb."""
    si = project.select_input
    if si is not None and si.wing_weight_lb:
        return si.wing_weight_lb
    derived = derived_wing_weight(project)
    if derived is not None:
        return derived
    return WING_WEIGHT_STAND_IN_FRACTION * max_takeoff_weight(project, required=False)


#: How :func:`wing_carried_weight` knows what the wing carries, as its second value.
CARRIED_BY_LOADING = "loading"          # the wing-reacted rows of the point's own loading
CARRIED_EMPTY_ONLY = "empty-only"       # loading not derivable: the wing's EMPTY rows
CARRIED_ENTERED = "entered"             # no item data base: the entered wing weight

#: Stated on a condition whose loading cannot be derived (#519).
CARRIED_EMPTY_ONLY_NOTE = (
    "The loading of this point is not derivable from the weight items, so only the "
    "wing's own empty weight is taken off: any fuel the wing carries is counted on "
    "the body, and the load on the wing is an upper bound.")


def wing_carried_weights(project: Project) -> Dict[str, Tuple[float, str]]:
    """``{CG case: (lb, basis)}``: everything the wing carries in each FLIGHT
    loading, both sides -- its structure, the fuel in it, and the engines and gear
    mounted on it (``mass_distribution.wing_parts`` of the loading's rows, #519).

    The body beam reacts the body's masses and nothing the wing carries, so this
    is the weight that comes off the wing lift to leave the body's load on the
    wing. The manual takes off the wing's own weight alone (Reference 1 Ch 9
    p. 198, ``LZW - NZ*WW``), which leaves the wing's fuel and engines on the
    body: an approved correction (``docs/20_theory/02_approved_corrections.md``
    §SELECT-body-on-wing).

    A loading the items cannot produce has no rows to ask: the wing's EMPTY rows
    are taken (:func:`derived_wing_weight`), basis :data:`CARRIED_EMPTY_ONLY`,
    and the condition says so. A project with no item data base has only the
    entered wing weight (:func:`resolved_wing_weight`).
    """
    from ..mass_distribution import derive_case_loadings, wing_parts

    weight = project.weight
    if weight is None or not weight.items:
        ww = resolved_wing_weight(project)
        return {k.name: (ww, CARRIED_ENTERED) for k in flight_cases(project)}
    out: Dict[str, Tuple[float, str]] = {}
    for loading in derive_case_loadings(project):
        if loading.derivable:
            out[loading.name] = (math.fsum(
                it.weight_lb for it in wing_parts(loading.items, project)), CARRIED_BY_LOADING)
        else:
            empty = derived_wing_weight(project)
            out[loading.name] = (empty if empty is not None else resolved_wing_weight(project),
                                 CARRIED_EMPTY_ONLY)
    return out


def select_fuselage(project: Project, envelope: Optional[EnvelopeResult] = None) -> List[CriticalCondition]:
    """The critical fuselage *conditions* (Ch 9): the fuselage load reacted at the
    wing, the aft-fuselage down/up bending (largest signed product of the manual's
    ``LZW - NZ*WW`` and the tail load), and the greatest vertical inertia factor
    for concentrated-weight installations.

    **The load on the wing is the body's (#519).** ``LZW - NZ*W_carried``, with
    everything the wing carries in the point's own loading taken off
    (:func:`wing_carried_weights`), so the published value is the reaction the
    body beam delivers, and MAX DOWN LOAD ON WING is the point where that is
    largest. The two bending searches keep the manual's proxy with its wing
    weight ``WW`` (:func:`resolved_wing_weight`); the value they publish is the
    body's all the same.

    **One quantity, one key (#222, 2026-09-20).** The wing reaction is
    ``fuselage_load_on_wing`` on every block that states it and the tail load is
    ``tail_load`` on every block, the sign carrying the sense. Until #222 the two
    down blocks keyed the reaction ``fuselage_down_load_on_wing`` and the
    GREATEST NZ block keyed the tail load ``balancing_tail_load``, so a consumer
    reading "the fuselage load on the wing for every fuselage block" needed two
    spellings of each -- the M4-9 key contract read the wrong way round (the
    report folded them, note 44 OR-14). Guard: ``tests/test_select.py``."""
    fl = project.flight_loads
    if fl is None:
        return []
    vn = _resolve_envelope(project, envelope).vn
    if not vn:
        return []
    ww = resolved_wing_weight(project)
    carried = wing_carried_weights(project)

    def carried_at(p: VnPoint) -> Tuple[float, str]:
        if p.cg not in carried:
            raise MissingInputError(
                f"V-n case {p.case} was balanced at CG case {p.cg!r}, which this project "
                "does not carry as a FLIGHT case. Re-run the flight envelope (FLTLOADS).")
        return carried[p.cg]

    def fus_on_wing(p: VnPoint) -> float:      # the body's load reacted at the wing
        return p.lzw - p.nz * carried_at(p)[0]

    def bending(p: VnPoint) -> float:          # aft-fuselage bending proxy, the manual's
        return -(p.lzw - p.nz * ww) * p.lt

    def note(p: VnPoint) -> str:
        return CARRIED_EMPTY_ONLY_NOTE if carried_at(p)[1] == CARRIED_EMPTY_ONLY else ""

    out: List[CriticalCondition] = []

    vsmax = extreme(vn, fus_on_wing)
    out.append(CriticalCondition(
        component="fuselage", label="MAX DOWN LOAD ON WING", far_reference="23.301", case=vsmax.case,
        loads=[LoadValue("Fuselage load on wing", fus_on_wing(vsmax), "lb", key="fuselage_load_on_wing"),
               LoadValue("Load factor NZ", vsmax.nz, key="load_factor_nz"),
               LoadValue("Tail load", vsmax.lt, "lb", key="tail_load")],
        note=note(vsmax)))

    pos = [p for p in vn if p.nz > 0]
    neg = [p for p in vn if p.nz < 0]
    if pos:
        bmmax = extreme(pos, bending)
        out.append(CriticalCondition(
            component="fuselage", label="AFT DOWN BENDING", far_reference="23.331", case=bmmax.case,
            loads=[LoadValue("Fuselage load on wing", fus_on_wing(bmmax), "lb", key="fuselage_load_on_wing"),
                   LoadValue("Load factor NZ", bmmax.nz, key="load_factor_nz"),
                   LoadValue("Tail load", bmmax.lt, "lb", key="tail_load")],
            note=note(bmmax)))
    if neg:
        bmmin = extreme(neg, bending, largest=False)
        out.append(CriticalCondition(
            component="fuselage", label="AFT UP BENDING", far_reference="23.331", case=bmmin.case,
            loads=[LoadValue("Fuselage load on wing", fus_on_wing(bmmin), "lb", key="fuselage_load_on_wing"),
                   LoadValue("Load factor NZ", bmmin.nz, key="load_factor_nz"),
                   LoadValue("Tail load", bmmin.lt, "lb", key="tail_load")],
            note=note(bmmin)))

    nzmax = extreme(vn, lambda p: p.nz)
    out.append(CriticalCondition(
        component="fuselage", label="GREATEST NZ", far_reference="23.301", case=nzmax.case,
        loads=[LoadValue("Load factor NZ", nzmax.nz, key="load_factor_nz"),
               LoadValue("Tail load", nzmax.lt, "lb", key="tail_load")]))
    return out


def _stamp_case_refs(project: Project, conditions: List[CriticalCondition],
                     envelope: Optional[EnvelopeResult] = None, *,
                     onto_points: bool = True) -> None:
    """Mint a :class:`CaseRef` per condition, in this list's fixed emission order
    (wing, then htail, then vtail, then fuselage -- ``build_critical``'s own call
    order), and **append** it to the originating :class:`VnPoint` in
    ``Project.envelope.vn`` when one exists, so the V-n table can show it too.

    Appended, not assigned (note 44 OR-200): a point is routinely selected more
    than once -- ``ga6_normal``'s V-n case 14 is VT-01, VT-02 and VT-03, case 74
    is HT-03 and HT-09, case 30 is W-03 and F-01 -- and the single slot this
    replaced kept only the last of them. Appendix A prints all of them, in this
    list's order, which is the order the selection made.

    One allocator, scoped to this call, mints the htail/vtail/fuselage sequences.
    **Wing conditions do not use it** (M4-2 decision 4): their ``seq`` comes from
    the fixed ``case_ids.WING_SLOTS`` table, so ``PHAA`` is ``W-01`` whatever else
    the envelope selected, and WINGINER/NETLOADS reach the *same* ID for the same
    condition (decision 1 -- one ID per physical condition, no separate SELECT
    wing band). A wing label outside the table falls back to the extra band.

    ``onto_points=False`` mints the conditions' refs and leaves the matrix
    alone. It is for a caller that stamps **part** of the selection
    (``body_loads``, the fuselage conditions only): clearing the points and
    appending a part would strip every other component's ids from a matrix that
    is shared -- a persisted ``Project.envelope``, or the one a resolution
    scope holds (#452).
    """
    allocator = CaseIdAllocator()
    allocator.seed("wing", WING_BAND_EXTRA)
    # The power-on conditions mint from their own bands (design note 21 §10),
    # so no power-off id depends on whether the project runs power on.
    power_allocator = CaseIdAllocator()
    power_allocator.seed("htail", HTAIL_BAND_POWER)
    power_allocator.seed("fuselage", FUSELAGE_BAND_POWER)
    # Substitutes too (design note 88 D-88.6): not the critical condition, so not
    # its id, and no other id depends on whether a project has one.
    substitutes = (CaseIdAllocator(), CaseIdAllocator())
    for component, bands in SUBSTITUTE_BANDS.items():
        for minting, band in zip(substitutes, bands):
            minting.seed(component, band)
    # The whole matrix, power-on twins included: a ``-P`` condition is stamped
    # onto its own twin (design note 21 §10).
    points = (envelope if envelope is not None else default_envelope(project)).vn
    # Cleared before appending, so stamping the same envelope twice is the same
    # as stamping it once. Assignment gave that for free; appending does not, and
    # ``build_critical`` is reachable more than once per envelope instance (the
    # report's Appendix A resolves the matrix and then asks for the selection).
    if onto_points:
        for point in points:
            point.case_refs.clear()
    vn_by_case = {p.case: p for p in points}
    for c in conditions:
        p = vn_by_case.get(c.case) if c.case is not None else None
        if c.component == "wing" and is_wing_slot(c.label):
            case_id = wing_case_id(c.label)
        elif is_substitute(c.label):
            on = is_power_on(c.label)
            band, place = substitute_band(c.component, family_label(c.label), on)
            case_id = (substitutes[on].next_id(c.component) if place is None else
                       band_case_id(c.component, band, place))
        elif is_power_on(c.label):
            case_id = power_allocator.next_id(c.component)
        else:
            case_id = allocator.next_id(c.component)
        ref = CaseRef(
            case_id=case_id,
            component=c.component,
            condition=c.label,
            cg=p.cg if p else "",
            speed_kt=p.v_eas_kt if p else None,
            altitude_ft=p.altitude_ft if p else None,
            far_reference=c.far_reference,
            # The run key beside the slot id (note 63 D-63.11): the point's
            # manoeuvre label and configuration name the balanced point the
            # condition was taken from, independent of its matrix position.
            run=p.condition if p else "",
            config=p.config if p else "",
            # A power-on twin and a substitute are their parent's type (D-90.5).
            load_type=load_types.of_label(c.label),
        )
        c.case_ref = ref
        if p is not None and not any(v.key == "altitude" for v in c.loads):
            # Every condition states the altitude of the point it was taken at,
            # as the wing's do (#529 item 10): select.csv printed a dash for
            # every fuselage and tail row. Appended last, so no value moves.
            c.loads.append(LoadValue("Altitude", p.altitude_ft, "ft", key="altitude"))
        if p is not None and onto_points:
            p.case_refs.append(ref)


def split_power_states(env: EnvelopeResult) -> Tuple[EnvelopeResult, Optional[EnvelopeResult]]:
    """``(power-off matrix, power-on matrix or None)`` (design note 21 §10, #226).

    A power-off project's matrix is returned as it is, so its searches see the
    very object they always did (G10-1). With power on, the power-on matrix is
    each twin under its **base** label (``MAN A-P`` searched as ``MAN A``), so
    every family table finds it, at its own case number."""
    on = [p for p in env.vn if p.power_state == STATE_ON]
    if not on:
        return env, None
    on_cases = {p.case for p in on}
    off_env = EnvelopeResult(
        vn=[p for p in env.vn if p.power_state != STATE_ON],
        tail_balance=[t for t in env.tail_balance if t.case not in on_cases],
        clamped_cases=[c for c in env.clamped_cases if c not in on_cases])
    on_env = EnvelopeResult(
        vn=[replace(p, condition=base_label(p.condition), case_refs=[]) for p in on],
        tail_balance=[replace(t, condition=base_label(t.condition))
                      for t in env.tail_balance if t.case in on_cases],
        clamped_cases=[c for c in env.clamped_cases if c in on_cases])
    return off_env, on_env


def select_fuselage_all(project: Project, envelope: Optional[EnvelopeResult] = None
                        ) -> List[CriticalCondition]:
    """The critical fuselage conditions in every power state the project runs:
    :func:`select_fuselage` over the power-off matrix, then over the power-on
    twins relabelled ``"... -P"`` (design note 21 §10) -- the body beam's case
    list, the same conditions ``build_critical`` emits for the fuselage."""
    env = envelope if envelope is not None else default_envelope(project)
    off_env, on_env = split_power_states(env)
    out = select_fuselage(project, off_env)
    if on_env is not None:
        out += [replace(c, label=power_label(c.label)) for c in select_fuselage(project, on_env)]
    return out + substitute_conditions(project, env, out)


def substitute_conditions(project: Project, env: EnvelopeResult,
                          conditions: List[CriticalCondition]) -> List[CriticalCondition]:
    """One stand-in for each wing, h-tail and fuselage condition of ``conditions``
    whose loading the weight items cannot produce (design note 88 D-88.5, #490).

    Such a condition has no inertia set, so no balanced case can carry it, and
    until #490 it left the deck: ``baron_58`` shipped with no h-tail case at all.
    The stand-in is **the same search over the V-n points that sit on derivable
    loadings**. It is a real condition, less severe by the difference its note
    states, under its own label and id. The critical condition is untouched
    and stays in the set.

    A family the restricted search does not name gets no stand-in (``NNZ`` where
    it coincides with ``NMAA``), nor does one past the end of its id band
    (:func:`substitutes_cut`); the assembly record says which. A flaps-down point
    is replaced, and offered, where the project carries the landing wing that a
    balanced case there needs (design note 89 D-89.7).

    Source: the search is SELECT's own, SELECT.BAS subroutines 3000 (wing),
    5000 (h-tail) and 4000 (fuselage), Appendix C pp. 432-449 and Reference 1
    Ch 9 pp. 67-80. Restricting it to derivable loadings, and the stand-in
    itself, are derived by hand (design note 88 D-88.5).
    """
    points = {p.case: p for p in env.vn}
    out: List[CriticalCondition] = []
    for c, alt in _numbered(_substitute_candidates(project, env, conditions))[0]:
        named = replace(alt, label=substitute_label(c.label))
        note = (f"SUBSTITUTE for {c.label}, whose loading the weight items cannot "
                "produce: " + substitute_statement(
                    c, points[c.case], named, points[alt.case],  # type: ignore[index]
                ).render(UnitSystem.IMPERIAL) + ".")
        out.append(replace(named, note="  ".join(n for n in (note, alt.note) if n)))
    return out


def substitutes_cut(project: Project, env: EnvelopeResult,
                    conditions: List[CriticalCondition]) -> List[Tuple[str, str]]:
    """``(component, label)`` of each condition that has a substitute and no id
    left to give it."""
    own = [c for c in conditions if not is_substitute(c.label)]
    return [(c.component, c.label)
            for c, _ in _numbered(_substitute_candidates(project, env, own))[1]]


_Candidates = List[Tuple[CriticalCondition, CriticalCondition]]


def _numbered(candidates: _Candidates) -> Tuple[_Candidates, _Candidates]:
    """The candidates split at the end of each id band: ``(kept, cut)``."""
    kept: _Candidates = []
    cut: _Candidates = []
    used: Dict[int, int] = {}
    for c, alt in candidates:
        band, place = substitute_band(c.component, family_label(c.label), is_power_on(c.label))
        if place is None:   # handed out in order, so the band can run out
            # default: a count not yet started
            used[band] = used.get(band, 0) + 1
            place = used[band] - 1
        (kept if place <= band_last(c.component, band) - band else cut).append((c, alt))
    return kept, cut


def _substitute_candidates(project: Project, env: EnvelopeResult,
                           conditions: List[CriticalCondition]) -> _Candidates:
    """``(condition, the restricted search's answer for it)``, ids not considered."""
    from ..mass_distribution import derive_case_loadings

    lost = {ld.name for ld in derive_case_loadings(project) if not ld.derivable}
    points = {p.case: p for p in env.vn}
    # A flaps-down point can be flown only on the landing wing (note 89 D-89.7).
    from .wing_variants import carries_landing_wing  # lazy: see that module

    flapped = {} if carries_landing_wing(project) else flaps_by_config_name(project)
    dropped = [c for c in conditions
               if c.component in SUBSTITUTE_BANDS and c.case in points
               and points[c.case].cg in lost
               and not flapped.get(points[c.case].config)]
    if not dropped:
        return []
    keep = {p.case for p in env.vn if p.cg not in lost and not flapped.get(p.config)}
    split = split_power_states(EnvelopeResult(
        vn=[p for p in env.vn if p.case in keep],
        tail_balance=[t for t in env.tail_balance if t.case in keep],
        clamped_cases=[c for c in env.clamped_cases if c in keep]))
    searches = {"wing": select_wing, "htail": select_htail, "fuselage": select_fuselage}
    out: _Candidates = []
    for state in (0, 1):
        for component, search in searches.items():
            matrix = split[state]
            if matrix is None or not matrix.vn:
                continue
            here = [c for c in dropped
                    if c.component == component and is_power_on(c.label) == bool(state)]
            if not here:
                continue
            # A flaps-down point can hold two slots (note 89 D-89.6), in either
            # search: each slot is looked up on its own, so a slot whose stand-in
            # is a different point from its partner's gets it (#495).
            found: Dict[str, CriticalCondition] = {}
            for answer in search(project, matrix):
                for slot in slots_of(answer):
                    found.setdefault(slot, answer)
            given: Set[Tuple[str, Optional[int]]] = set()
            for c in here:
                for slot in slots_of(c):
                    alt = found.get(base_label(slot))
                    if alt is None or (alt.label, alt.case) in given:
                        continue    # no stand-in, or one an earlier slot was given
                    given.add((alt.label, alt.case))
                    out.append((c if slot == c.label else replace(c, label=slot), alt))
    return out


def substitute_of(conditions: Iterable[CriticalCondition],
                  cond: CriticalCondition) -> Optional[CriticalCondition]:
    """The substitute that stands in for ``cond``: the one under its name, else
    the one whose point also holds its slot (design note 89 D-89.6)."""
    stand_ins = [c for c in conditions
                 if c.component == cond.component and is_substitute(c.label)]
    name = substitute_label(cond.label)
    return next((c for c in stand_ins if c.label == name),
                next((c for c in stand_ins if cond.label in slots_of(c)[1:]), None))


def slots_of(cond: CriticalCondition) -> Tuple[str, ...]:
    """The slots ``cond`` is delivered for: its own, then the later flaps-down
    slots its point also wins (design note 89 D-89.6)."""
    from .wing_variants import also_slots  # lazy: see that module

    return (cond.label, *(also_slots(cond.note) if cond.component == "wing" else ()))


def substitute_quantities(cond: CriticalCondition, point: VnPoint,
                          stand_in: CriticalCondition, at: VnPoint
                          ) -> List[Tuple[str, str, float, float]]:
    """``(name, units, critical, substitute)`` of the loads the two are compared
    by: SELECT's tail load on the h-tail, else the V-n point's Nz and tail load."""
    if cond.component == "htail":
        return [("tail load", "lb", cond.loads[0].value, stand_in.loads[0].value)]
    return [("Nz", "g", point.nz, at.nz), ("tail load", "lb", point.lt, at.lt)]


def substitute_statement(cond: CriticalCondition, point: VnPoint,
                         stand_in: CriticalCondition, at: VnPoint,
                         carried_by: str = "") -> UnitText:
    """A substitute with both loads, both loadings and the difference (design
    note 88 D-88.5) -- the one wording the deck, the index and the note use.
    ``carried_by`` names an earlier case that is the same flight condition."""
    ref = stand_in.case_ref
    name = ref.case_id if ref is not None else stand_in.label
    parts: List[Union[str, Quantity]] = [
        name + (f", which is {carried_by}," if carried_by else "")
        + f" on '{at.cg}' in place of '{point.cg}'"]
    for what, units, critical, substitute in substitute_quantities(cond, point, stand_in, at):
        parts += [f", {what} ", Quantity(substitute, units), " against ",
                  Quantity(critical, units), ", difference ",
                  Quantity(substitute - critical, units)]
    return unit_text(*parts)


def substitute_pairs(critical: CriticalLoadSet, vn: Iterable[VnPoint]
                     ) -> List[Tuple[CriticalCondition, VnPoint, CriticalCondition, VnPoint]]:
    """``(condition, its point, its substitute, the substitute's point)`` for
    every substitute in the set, in the set's order."""
    points = {p.case: p for p in vn}
    # By slot: a condition is found under a later slot its point also holds, and
    # is returned under that slot's name (design note 89 D-89.6, #495).
    named: Dict[Tuple[str, str], CriticalCondition] = {}
    for c in critical.conditions:
        if not is_substitute(c.label):
            for slot in slots_of(c):
                named.setdefault((c.component, slot),
                                 c if slot == c.label else replace(c, label=slot))
    out = []
    for alt in critical.conditions:
        cond = named.get((alt.component, substituted_label(alt.label)))
        if (is_substitute(alt.label) and cond is not None
                and cond.case in points and alt.case in points):
            out.append((cond, points[cond.case], alt, points[alt.case]))
    return out


def _power_on_conditions(project: Project, on_env: EnvelopeResult) -> List[CriticalCondition]:
    """SELECT's second pass, over the power-on twins (P-15): the wing, h-tail and
    fuselage searches, each condition relabelled ``"... -P"``. The fin gets
    none -- a symmetric thrust adds no side load, and P-11 gives the v-tail no
    power variants."""
    found = select_wing(project, on_env)
    found.extend(select_htail(project, on_env))
    found.extend(select_fuselage(project, on_env))
    return [replace(c, label=power_label(c.label)) for c in found]


@stamps_factors
def build_critical(project: Project,
                   envelope: Optional[EnvelopeResult] = None) -> CriticalLoadSet:
    """Compute the critical-load set for ``Project.envelope.critical``: the wing
    conditions always, plus the rational horizontal-tail loads (when
    ``Project.tail_loads`` is present), the vertical-tail loads (when
    ``Project.vtail_loads`` is present) and the critical fuselage conditions.

    ``envelope`` is the caller's already-resolved V-n matrix, threaded in so a
    caller that needs both the matrix and the set does not build it twice."""
    # M2R-8: build the V-n envelope once and thread it into every search, instead of
    # each helper independently rebuilding it (up to 7x when nothing is persisted).
    env = envelope if envelope is not None else default_envelope(project)
    off_env, on_env = split_power_states(env)
    conditions = select_wing(project, off_env)
    conditions.extend(select_htail(project, off_env))
    conditions.extend(select_vtail(project, off_env))
    conditions.extend(select_fuselage(project, off_env))
    if on_env is not None:
        conditions.extend(_power_on_conditions(project, on_env))
    conditions.extend(substitute_conditions(project, env, conditions))
    _stamp_case_refs(project, conditions, env)
    critical = CriticalLoadSet(conditions=conditions)
    stamp_feasibility(project, critical, env)
    return critical


# --------------------------------------------------------------------------- #
# Balance feasibility (design note 73, #404)
# --------------------------------------------------------------------------- #
#: The 23.441 conditions whose fin angle the regulation prescribes (Q4): the
#: flag says the angle is the rule's, not the balance's.
_PRESCRIBED_VTAIL_ANGLE = {"YAW TO SIDESLIP": "23.441(a)(2)", "YAW 15 NEUTRAL": "23.441(a)(3)"}
#: The 23.423(a) conditions whose elevator throw the regulation prescribes (the
#: owner's 2026-11-02 ruling): flagged like any other, worded as the rule's.
_PRESCRIBED_ELEVATOR = {"UNCHECKED MAN DN": "23.423(a)", "UNCHECKED MAN UP": "23.423(a)"}
_WING_BASIS = ("rational balance at the V-n point; the case carries FLTLOADS' "
               "trim tail load")


def _trim_delta(p: VnPoint, vn: List[VnPoint], cg_map: Dict[str, CgCase], xw: float, zw: float,
                ti: TailLoadsInput) -> float:
    """The 1 g trim elevator of ``p``'s own CG, configuration and altitude, at the
    nearest 1 g speed in the matrix: what an adjustable stabiliser trims (D-73.5)."""
    ones = [q for q in vn if q.cg == p.cg and q.config == p.config
            and q.altitude_ft == p.altitude_ft and abs(q.nz - 1.0) < 0.05]
    if not ones:
        raise ValueError(f"V-n case {p.case}: no 1 g point at its CG {p.cg!r}, configuration "
                         f"{p.config!r} and altitude for the adjustable stabiliser's trim")
    trim = extreme(ones, lambda q: -abs(q.v_eas_kt - p.v_eas_kt))
    return htail_balance(trim, _cg_case(cg_map, trim), xw, zw, ti).delta


def condition_feasibility(project: Project, c: CriticalCondition,
                          vn: Dict[int, VnPoint], vn_all: List[VnPoint]) -> List[str]:
    """The feasibility flags of one critical condition (D-73.1 … D-73.7).

    * **h-tail** conditions are judged on their own published split
      (``lt25``, the total, ``delta_deg``);
    * **wing** and **fuselage** conditions re-run the rational balance at their
      V-n point (D-73.7, as BALLOADS does), since the case carries the trim tail
      load (the fuselage ones are cases of the deck since design note 88);
    * **v-tail** conditions -- SELECT's four and ONENGOUT's 23.367 -- judge their
      fin angle against an *entered* limit only (D-73.6).
    """
    from ..feasibility import htail_state, stabiliser_type, vtail_state

    if c.component == "vtail":
        vt = project.vtail_loads
        if vt is None or c.alpha_tail_deg is None:
            return []
        return list(vtail_state(c.alpha_tail_deg, vt.vtail_stall_alpha_deg,
                                prescribed_by=_PRESCRIBED_VTAIL_ANGLE.get(c.label, "")).flags)
    if c.component not in ("htail", "wing", "fuselage") or c.case is None or c.case not in vn:
        return []
    # A persisted critical set can be read past inputs the h-tail search refuses;
    # it is not judged against them.
    try:
        ti = effective_tail_inputs(project)
    # refusal: the h-tail search raises the same refusal by name on its own page
    except (MissingInputError, ValueError):
        return []
    wr = wing_reference(project)
    if ti is None or wr is None or project.flight_loads is None:
        return []
    p = vn[c.case]
    cg_map = _cg_map(project)
    trim = (_trim_delta(p, vn_all, cg_map, wr.xw, wr.zw, ti)
            if stabiliser_type(ti) == "A" else None)
    if c.component in ("wing", "fuselage"):
        b = htail_balance(p, _cg_case(cg_map, p), wr.xw, wr.zw, ti)
        return list(htail_state(b.lt25, b.lt, b.delta, p.v_eas_kt, ti,
                                trim_delta_deg=trim, basis=_WING_BASIS).flags)
    if c.lt25 is None or not c.loads:
        return []
    return list(htail_state(c.lt25, c.loads[0].value, c.delta_deg, p.v_eas_kt, ti,
                            trim_delta_deg=trim,
                            prescribed_by=_PRESCRIBED_ELEVATOR.get(substituted_label(c.label), "")).flags)


def stamp_feasibility(project: Project, critical: CriticalLoadSet,
                      envelope: Optional[EnvelopeResult] = None) -> None:
    """Set every condition's ``feasibility`` -- overwritten, so a re-stamp is
    idempotent. The one place the flags are made (D-73.1)."""
    vn_all = _resolve_envelope(project, envelope).vn
    vn = {p.case: p for p in vn_all}
    unsymmetrical = [c for c in critical.conditions if c.component == "htail"
                     and substituted_label(c.label) == "UNSYMMETRICAL"]
    for c in critical.conditions:
        if c not in unsymmetrical:
            c.feasibility = condition_feasibility(project, c, vn, vn_all)
    # 23.427(a) distributes its governing condition's state (AS-2): it carries
    # that condition's flags, named, rather than judging a scaled total against
    # the unscaled split it copied.
    for u in unsymmetrical:
        source = next((c for c in critical.conditions
                       if c.component == "htail" and c is not u and c.case == u.case
                       and c.lt25 == u.lt25 and c.lt50 == u.lt50), None)
        u.feasibility = ([f"{f} [the state of {source.label}, which 23.427(a) distributes]"
                          for f in source.feasibility] if source is not None else [])


def _critical_conditions(cls: CriticalLoadSet, concept: bool,
                         vtail_checked: bool = True) -> List[ConditionResult]:
    from ..feasibility import VTAIL_NOT_CHECKED

    note = ("Concept mode -- unverified extrapolation past the FAR23 band."
            if concept else "")
    out: List[ConditionResult] = []
    for c in cls.conditions:
        # D-73.6: with no fin limit entered, each fin condition says it was not judged.
        unchecked = VTAIL_NOT_CHECKED if c.component == "vtail" and not vtail_checked else ""
        notes = [n for n in (note, c.note, *c.feasibility, unchecked) if n]
        out.append(ConditionResult(
            title=f"Critical {c.component} load {c.label} (case {c.case})",
            far_reference=c.far_reference,
            values=list(c.loads),
            note="  ".join(notes),
            case_ref=c.case_ref,
        ))
    return out


def run(project: Project) -> ModuleResult:
    """Run SELECT against a :class:`Project`'s envelope / flight-loads inputs."""
    cls = build_critical(project)
    vt = project.vtail_loads
    return ModuleResult(module=MODULE_NAME,
                        conditions=_critical_conditions(
                            cls, project.is_concept,
                            vtail_checked=vt is not None and vt.vtail_stall_alpha_deg is not None))


register(MODULE_NAME, run)

# --------------------------------------------------------------------------- #
# Public surface (M4-12b). Names not listed here are module-private: an
# underscore-free name outside this list is still not an import contract, and
# ``app/`` must import nothing underscored from ``sloads``.
# --------------------------------------------------------------------------- #
__all__ = [
    "MODULE_NAME",
    "HtailBalance",
    "build_critical",
    "condition_feasibility",
    "default_critical",
    "default_envelope",
    "elevator_load",
    "elevator_load_parts",
    "flaps_by_config_name",
    "htail_balance",
    "rudder_load_parts",
    "run",
    "select_fuselage",
    "select_htail",
    "select_htail_balancing",
    "select_htail_gust",
    "select_htail_maneuver",
    "select_htail_unsymmetrical",
    "select_vtail",
    "select_wing",
    "stamp_feasibility",
    "vn_by_case",
    "vn_points",
]

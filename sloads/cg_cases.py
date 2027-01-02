"""The one resolver for weight/CG cases and the two design weights (step 10 piece 2).

Decisions **G-3**, **G-3a**, **G-4** and **G-14** of
``docs/25_notes/23_step10_ground_cases_plan.md`` collapsed three case lists and
six representations of MTOW into one owner each. This module *is* that owner, and
required practice 3 is why it is a module rather than a paragraph: a cross-cutting
convention gets a single-source code owner **plus a drift guard**, never a prose
rule alone.

What it replaced, and why each was a defect rather than a duplication:

* ``FlightLoadsInput.cg_cases`` -- a derived copy of ``WeightInput.cg_cases``
  since v19, kept in step by the *Flight Envelope page* rather than by the model.
  A calc-only front end (the CLI, a test) could hold two different lists.
* ``LandingInput.cg_cases`` -- the one case list that never joined the SSOT,
  entered separately and consumed **positionally** by LANDLOAD
  (``wl[19] = wcg[0]*wr``), with the order recovered by matching names against
  ``validation.LANDING_CG_NAMES`` and *falling back to entry order*. A renamed
  case silently reordered an oracle-locked reaction table.
* ``landing.gross_weight_lb`` -- fell back to ``max(landing cg_cases)``, which is
  **MLW, not MTOW**: ``WR = GW/W = 1.0``, understating cases 13-24 (braked roll,
  side, supplementary nose) by ~5 %. Every shipped fixture set the field
  explicitly, so it never bit; the fallback leaves with the field.

Every consumer reads from here and none filters for itself.
"""

from __future__ import annotations

import math
from typing import Dict, List, NamedTuple, Optional, Tuple

from .fuel_tanks import weight_rows
from .models import (
    GROUND_CASE_ROLE_ORDER,
    AnalysisKind,
    CgCase,
    GroundCaseRole,
    MassItemKind,
    MissingInputError,
    Project,
    same_name,
)

__all__ = [
    "FLIGHT_CASE_NAMES",
    "MZFW_CASE_NAMES",
    "CgSeedPlan",
    "cases_for",
    "database_total",
    "design_weight_name",
    "flight_cases",
    "ground_cases",
    "landing_role_cases",
    "max_landing_weight",
    "max_landing_weight_estimate",
    "max_takeoff_weight",
    "max_zero_fuel_weight",
    "max_zero_fuel_weight_estimate",
    "seed_flight_cases",
    "seed_landing_cases",
    "seed_plan",
]

#: The FLIGHT case set a WTENV envelope defines (decision D-27, 2026-08-17): the
#: four structural-limit points FLTLOADS.BAS prompts for, plus one mid-envelope
#: gross-weight loading for the balanced-airplane deliverable. Names are the
#: seed's own; :func:`seed_flight_cases` is their one writer.
FLIGHT_CASE_NAMES = ("aft gross", "fwd gross", "fwd regardless", "min weight",
                     "mid gross", "mzfw aft", "mzfw fwd", "full fuel aft",
                     "full fuel fwd")

#: The four of :data:`FLIGHT_CASE_NAMES` that a max zero-fuel weight adds --
#: note 75 §2's corners, built by :func:`sloads.mass_distribution.payload_corner`
#: (design note 76 D-76.2): MZFW with no fuel and MTOW with full fuel, each on
#: the forward and the aft limit or at the rows' extreme that way -- the mass
#: states a wing-fuel airplane's up-bending and down-bending slots are governed
#: at. Seeded **with** their loadings, and only when they do not coincide
#: with a case already seeded. ``full fuel fwd`` is last so the V-n numbering
#: of the three before it does not move (#422).
MZFW_CASE_NAMES = ("mzfw aft", "mzfw fwd", "full fuel aft", "full fuel fwd")


# --------------------------------------------------------------------------- #
# The case list
# --------------------------------------------------------------------------- #
def _all_cases(project: Project) -> List[CgCase]:
    return list(project.weight.cg_cases) if project.weight is not None else []


def cases_for(project: Project, kind: AnalysisKind) -> List[CgCase]:
    """The weight/CG cases tagged for ``kind``, in entry order (decision G-3).

    Entry order is the contract for ``FLIGHT`` -- it is what
    ``flight_loads.cg_cases`` carried, and the V-n case numbering is built from it
    -- so this filters and never sorts. ``GROUND``'s own ordering contract is
    :func:`landing_role_cases`, which is by *role* and not by entry.
    """
    return [c for c in _all_cases(project) if kind in c.analyses]


def flight_cases(project: Project) -> List[CgCase]:
    """The ``FLIGHT``-tagged cases -- what ``flight_loads.cg_cases`` used to be.

    Pinned per fixture by the migration guard: this set, after migration, equals
    the pre-hop ``flight_loads.cg_cases`` exactly.
    """
    return cases_for(project, AnalysisKind.FLIGHT)


def flight_case_ids(project: Project) -> Dict[str, str]:
    """``{case name -> "CG1"}`` -- the positional id of every FLIGHT case.

    The one owner of the CG ordinal (note 44 OR-199). McMaster's V-n data names
    its mass cases ``CG1``..``CG4`` (Ref 1 Appendix A p179) and prints the id in
    every balanced-flight row; a sloads project names them freely, so the id is
    **derived** from :func:`flight_cases` order rather than entered, and the name
    remains the identity everywhere else -- ``selected_case_ids``, ``CaseRef.cg``,
    deck labels and validation are untouched by this map.

    The ordinal is positional, and that costs nothing extra: entry order is
    already the FLIGHT contract (:func:`cases_for`), and the **V-n case numbers**
    are built from the same order, so a project that reorders its cases renumbers
    its conditions with or without this map.

    On ``ga6_normal`` the cases are themselves named ``CG1``..``CG4`` in entry
    order, so the derivation reproduces the manual exactly rather than resembling
    it -- which is what ``tests/test_oracle_report_vn.py`` asserts.
    """
    return {c.name: f"CG{i}" for i, c in enumerate(flight_cases(project), start=1)}


def ground_cases(project: Project) -> List[CgCase]:
    """Every ``GROUND``-tagged case, roled or not.

    A ``GROUND`` case *without* a role (a ramp loading, a second fuel state) is
    assembled and distributed like any other, but is never fed to LANDLOAD -- see
    :func:`landing_role_cases`. That is what lets the tag grow while the
    oracle-locked module keeps its exact three-loading contract.
    """
    return cases_for(project, AnalysisKind.GROUND)


def landing_role_cases(project: Project) -> List[CgCase]:
    """LANDLOAD's three loadings, **in role order** (decision G-3a).

    ``[AFT_MAX_LANDING, FWD_MAX_LANDING, FWD_LIGHT]`` -- the order
    ``landing.landing_reactions`` consumes positionally, oracle-locked to
    Appendix A p230. Raises rather than reordering or padding: exactly one case
    per role is a contract, and the failure mode this replaced was silence.
    """
    roled = [c for c in ground_cases(project) if c.role is not None]
    if not roled:
        raise MissingInputError(
            "landing needs three roled GROUND weight/CG cases (aft max landing, "
            "fwd max landing, fwd light) per UG fig 18.2. Tag them on the "
            "Weight & Mass Properties page's CG Cases group: analyses must include GROUND and "
            "each must carry a role. Auto-derivation from Project.mass was removed "
            "(M2-8) -- the heaviest mass case cannot supply distinct fwd/aft CG "
            "stations.")
    out: List[CgCase] = []
    for role in GROUND_CASE_ROLE_ORDER:
        hit = [c for c in roled if c.role == role]
        if len(hit) != 1:
            raise ValueError(
                f"exactly one GROUND case must carry role '{role.value}'; "
                f"found {len(hit)} ({[c.name for c in hit]})")
        out.append(hit[0])
    return out


def design_weight_name(name: str, loading_weight_lb: float, weight_lb: float) -> str:
    """``"aft max landing at 36,817 lb"`` -- a roled loading's name when a ground
    case runs it at another design weight (23.473(a): 23.485/23.493 at the
    maximum take-off weight), else ``name`` (#529 item 9).

    The one spelling: the assembled ground case is named with it, and the
    landing module's case id carries it, so the case index, ``gear_loads.csv``
    and the deck all name the weight the case runs at. An identifier: the
    weight is written in lb in every unit system.
    """
    if abs(weight_lb - loading_weight_lb) <= 1e-6:
        return name
    return f"{name} at {weight_lb:,.0f} lb"  # note 65 exempt: an identifier


# --------------------------------------------------------------------------- #
# The two design weights (G-4, G-14)
# --------------------------------------------------------------------------- #
def _weight_slice(project: Project):
    return project.weight


def max_landing_weight(project: Project, *, required: bool = True) -> float:
    """MLW -- ``weight.max_landing_weight_lb``, the single owner (decision G-4).

    A certified airplane-level limit, not a property of a loading, which is why
    the ``AFT_MAX_LANDING`` / ``FWD_MAX_LANDING`` cases take their *weight* from
    here and enter only their CG station. There is **no fallback**: ``0`` means
    not entered and the calc refuses, the suite's standing habit. The GUI offers
    the derived estimate (:func:`max_landing_weight_estimate`) for acceptance; it
    is never written silently.
    """
    w = _weight_slice(project)
    # default: 0 is 'not entered': refused below when the caller requires it
    mlw = w.max_landing_weight_lb if w is not None else 0.0
    if mlw <= 0.0 and required:
        raise MissingInputError(
            "the landing conditions need a max landing weight: set "
            "weight.max_landing_weight_lb (moved off landing at decision G-4). "
            "The Weight/CG page offers OEW + max payload (zero usable fuel) as "
            "a starting estimate.")
    return mlw


def max_zero_fuel_weight(project: Project, *, required: bool = True) -> float:
    """MZFW -- ``weight.max_zero_fuel_weight_lb``, the single owner (note 63, D-63.5).

    The Part 25 zero-fuel design weight (25.321), the third design weight
    beside MTOW and MLW in the G-4 / G-14 shape: ``0`` means not entered and
    nothing derives it silently -- the seed that needs it
    (:func:`seed_flight_cases`' three MZFW cases) simply does not run, and the
    GUI offers :func:`max_zero_fuel_weight_estimate` for acceptance. ``required``
    raises instead of returning ``0.0``.
    """
    w = _weight_slice(project)
    # default: 0 is 'not entered': refused below when the caller requires it
    mzfw = w.max_zero_fuel_weight_lb if w is not None else 0.0
    if mzfw <= 0.0 and required:
        raise MissingInputError(
            "no max zero-fuel weight: set weight.max_zero_fuel_weight_lb (design "
            "note 63 D-63.5 made it the single owner of the zero-fuel design "
            "weight). The Weight/CG page offers OEW + max payload as a starting "
            "estimate.")
    return mzfw


def max_zero_fuel_weight_estimate(project: Project) -> Optional[float]:
    """``OEW + max payload`` -- the zero-fuel loading the database can hold.

    The same sum as :func:`max_landing_weight_estimate`, stated under its own
    name because it is a different question: every ``EMPTY`` and ``MINIMUM``
    row that is not usable fuel, plus every discretionary row that is neither
    consumable nor fuel nor a ballast row. Zero **usable** fuel, the standard
    definition (Lomax §14.1 p233; design note 75 D-75.8): no structural reserve
    is credited (23.343(c) / 25.343(a) not selected). Offered by the GUI, never
    written by the calc.
    """
    return max_landing_weight_estimate(project)


#: Where :func:`max_takeoff_weight` looks when the SSOT is unset, in order. These
#: are the *derived reads* of decision G-14 -- the five representations that used
#: to each be a separate opinion of MTOW and that measurement showed agree on
#: every shipped fixture. A loaded project never reaches them (the v46 migration
#: seeds the SSOT from ``speeds.weight_lb``); a directly-constructed test project
#: does, which is why they stay. ``validation`` flags any that disagrees, so the
#: chain is a compatibility path and not a second authority.
_MTOW_FALLBACKS = ("weight.envelope.gross_weight", "max FLIGHT case weight")
#: ``speeds.weight_lb`` left this chain at v80 (design note 71 D-71.2): it is
#: a collapsed override *of* MTOW now, so reading it back as MTOW would be a
#: circle.


def max_takeoff_weight(project: Project, *, required: bool = True) -> float:
    """MTOW -- ``weight.max_takeoff_weight_lb``, the single owner (decision G-14).

    **A single scalar, constant between the forward and aft CG limits** -- a
    stated assumption, not an oversight. Some airplanes' maximum take-off weight
    varies with CG (the 777 among them), which is a change to the weight-CG
    envelope's *upper* boundary; the envelope is already not a rectangle, since
    ``fwd_regardless_weight`` makes the forward limit weight-dependent in the
    other direction. Filed as backlog "CG-dependent MTOW".

    Falls back through :data:`_MTOW_FALLBACKS` when the SSOT is unset, for
    directly-constructed projects only; see that constant for why.
    """
    w = _weight_slice(project)
    if w is not None and w.max_takeoff_weight_lb > 0.0:
        return w.max_takeoff_weight_lb
    if w is not None and w.envelope is not None and w.envelope.gross_weight > 0.0:
        return w.envelope.gross_weight
    cases = flight_cases(project)
    if cases:
        return max(c.weight_lb for c in cases)
    if required:
        raise MissingInputError(
            "no max take-off weight: set weight.max_takeoff_weight_lb (decision "
            "G-14 made it the single owner of the design take-off weight).")
    return 0.0


def database_total(project: Project) -> float:
    """The sum of every ``weight.items`` row -- the **ceiling**, not MTOW.

    A database can hold full fuel *and* full payload at once, which no real
    loading can: measured 2026-08-14 this exceeds the entered design weight by
    964 lb on the ATR fixture and 1,800 lb on ``concept_regional_jet``. It is the
    top of the ordering chain ``OEW <= MLW <= MTOW <= sum(items)``.
    """
    w = _weight_slice(project)
    # default: a project with no weight slice holds no item
    return math.fsum(it.weight_lb for it in w.items) if w is not None else 0.0


def max_landing_weight_estimate(project: Project) -> Optional[float]:
    """``OEW + max payload`` at zero usable fuel -- G-4's **floor**, not a prediction.

    ``sum(EMPTY)`` + ``sum(MINIMUM)`` + ``sum(DISCRETIONARY)``, less every row
    tagged ``usable_fuel`` (of any kind: a ``MINIMUM`` half-hour fuel row is
    fuel, not zero-fuel weight -- design note 75 D-75.8), consumable rows (G-5)
    and solved ballast rows. An airplane whose MLW sits below this cannot land
    at MLW with full payload even with empty tanks: the Baron (#309) does,
    true of the airplane. Until #424 the sum carried a reserve-fuel row, and
    ``concept_regional_jet`` fired on it (31,000 against 31,360).

    Returns ``None`` when there is no item database to estimate from. The GUI
    offers this for acceptance; the calc never falls back to it.
    """
    w = _weight_slice(project)
    if w is None or not w.items:
        return None
    total = 0.0
    for it in w.items:
        if it.usable_fuel or (it.kind == MassItemKind.DISCRETIONARY and (
            it.consumable or it.name.strip().lower().startswith("ballast")
        )):
            continue
        total += it.weight_lb
    return total


def seed_landing_cases(project: Project) -> Tuple[List[CgCase], List[str]]:
    """The three roled GROUND loadings, seeded from WTENV + MLW (was M4-17c).

    The seed the Landing Loads page used to own, moved here with the editor
    (decision G-3). Every cell comes from a real source or the seed is refused --
    it is **never zero-filled**, because LANDLOAD on a zero waterline puts the CG
    on the ground line, inverts the nose-gear reaction and inflates the
    braked-roll main loads ~2.6x, silently:

    * weight -- the two max-landing rows take MLW (the SSOT, G-4); the light row
      takes the WTENV fwd-regardless weight.
    * xcg -- the aft row from ``wtenv_cg_limits``' aft-gross station; each forward
      row from ``wtenv_fwd_cg_limit_at_weight`` interpolated **at that row's own
      weight**. Appendix A p230 reads 76.12 in at the 3230 lb landing weight, not
      the 72.64 in weight-agnostic hull value.
    * zcg -- the waterline of the loading that closes the row (D-26a, #300),
      searched from the WTONECG waterline of the mass-basis FLIGHT loading
      (``weight_onecg.basis_row`` -- the heaviest FLIGHT case, aft-most on a
      tie; design note 70 D-70.5) as a placeholder; the placeholder stands
      where no loading closes it. Until note 70 it was the all-items row's
      waterline, a loading that on most fixtures cannot fly.

    Returns ``(cases, missing)``: an empty list and the named missing sources when
    it cannot seed. The fwd/aft station split is a seed only -- WTENV cannot
    distinguish it per loading, so the user confirms it.
    """
    from .validation import wtenv_cg_limits, wtenv_fwd_cg_limit_at_weight

    missing = []
    # default: 0 is 'not entered': listed as missing on the next line
    w_land = project.weight.max_landing_weight_lb if project.weight else 0.0
    if not w_land:
        missing.append("the max landing weight (the Weight group of the Weight & Mass Properties page)")
    env = project.weight.envelope if project.weight is not None else None
    # default: 0 is 'not entered': listed as missing on the next line
    w_light = (env.fwd_regardless_weight or 0.0) if env is not None else 0.0
    if not w_light:
        missing.append("the WTENV forward-regardless weight (the Envelope group)")
    limits = wtenv_cg_limits(project)
    aft_limit = limits[1] if limits is not None else None
    if limits is None:
        missing.append("the WTENV CG envelope (the Envelope group)")
    from .modules.weight_onecg import basis_row

    row = basis_row(project.mass, project)
    # default: 0 is 'no mass properties yet': the next line handles it
    zbar = row.cg_z if row is not None else 0.0
    if not zbar:
        missing.append("the WTONECG waterline (Weight & Mass Properties -- a weight item data base)")
    if missing:
        return [], missing
    seeds = (
        (GroundCaseRole.AFT_MAX_LANDING, "aft max landing", w_land, aft_limit),
        (GroundCaseRole.FWD_MAX_LANDING, "fwd max landing", w_land,
         wtenv_fwd_cg_limit_at_weight(project, w_land)),
        (GroundCaseRole.FWD_LIGHT, "fwd light", w_light,
         wtenv_fwd_cg_limit_at_weight(project, w_light)),
    )
    if any(x is None or not x for _, _, _, x in seeds):
        return [], ["a forward CG limit at one of the seeded weights"]
    cases = [CgCase(name=name, weight_lb=w, xcg=x, zcg=zbar,
                    analyses={AnalysisKind.GROUND}, role=role)
             for role, name, w, x in seeds if x is not None]
    _enter_limit_point_loadings(project, cases)
    _echo_loading_waterlines(project, cases)
    return cases, []


def _echo_loading_waterlines(project: Project, cases: List[CgCase]) -> None:
    """Re-echo each seeded case's ``zcg`` from the loading that closes it (D-26a).

    A seed knows a case's weight and station, never its waterline, so it
    starts from a placeholder and asks the search for the loading --
    matching the station alone, since the placeholder is no target -- then
    writes that loading's waterline back, ballast excluded; a solved ballast
    lands on the same line, so echoing a seeded case again leaves its ``zcg``
    where it is (#314). The waterline is written unrounded (#309): a
    solved ballast re-solved from a rounded ``zcg`` moves by the rounding
    times ``W / ballast``, and ``baron_58``'s corrected database seeds a
    20 lb ballast that a 0.005 in rounding put 1 in off the line. Both seeds call this (#300): the landing seed
    once kept the WTONECG placeholder, and ``concept_regional_jet``'s ``fwd
    max landing`` flew a burn-down loading 2.16 in above the waterline its
    case stated.
    """
    from .mass_distribution import derive_case_loadings

    for case, loading in zip(cases, derive_case_loadings(project, cases,
                                                         match_waterline=False)):
        real = [it for it in loading.items if it is not loading.ballast]
        w = math.fsum(it.weight_lb for it in real)
        if loading.derivable and w > 0:
            case.zcg = math.fsum(it.weight_lb * it.z for it in real) / w


class CgSeedPlan(NamedTuple):
    """What seeding the CG cases from WTENV *would* do (#387, review B5).

    The items-seed contract (note 57 D-57.7, ``weight_estimate.SeedPlan``) on
    the case list: ``add`` are the seeded cases the list does not already
    name, ``kept`` names every entered case the seed will not touch, and
    ``reason`` is set only when nothing can be offered and says why -- the
    seeders' own missing-source sentences. Built before the click so the
    offer states it; a plan with an empty :attr:`add` is never written.
    """

    add: Tuple[CgCase, ...] = ()
    kept: Tuple[str, ...] = ()
    reason: str = ""
    #: The button's text -- the plan names its source, so the one seed button
    #: in the GUI can serve a table seeded from the estimate and one seeded
    #: from the envelope without spelling either here.
    button: str = "Seed the CG cases from the envelope"

    @property
    def offers(self) -> bool:
        return bool(self.add)

    def caption(self) -> str:
        if not self.offers:
            return self.reason
        flight = sum(1 for c in self.add if AnalysisKind.FLIGHT in (c.analyses or ()))
        ground = len(self.add) - flight
        what = " and ".join(part for part in (
            f"{flight} FLIGHT case(s) at the WTENV structural limits" if flight else "",
            f"{ground} roled GROUND case(s) at MLW and the light weight" if ground else "") if part)
        kept = (f"; the {len(self.kept)} case(s) already entered are kept" if self.kept
                else "; the list is empty, so nothing is overwritten")
        return (f"Adds {what}{kept}. The seed adds and never deletes or rewrites a "
                "case: it matches on name, and each added case's loading is searched "
                "from the data base (design notes 25 and 63) and may be entered on "
                "the case afterwards.")


def _coincides(a: CgCase, b: CgCase) -> bool:
    from .mass_distribution import cg_match_tolerance, echo_weight_tolerance

    return (abs(a.weight_lb - b.weight_lb) <= echo_weight_tolerance(b.weight_lb)
            and abs(a.xcg - b.xcg) <= cg_match_tolerance()
            and bool(set(a.analyses or ()) & set(b.analyses or ())))


def seed_plan(project: Project) -> CgSeedPlan:
    """What the two seeders would add to this project's case list (#387).

    :func:`seed_flight_cases` (the WTENV corner cases, the mid-gross loading and,
    with an MZFW entered, the three zero-fuel cases) and
    :func:`seed_landing_cases` (the three roled landing cases), each refused
    with its named missing sources when it cannot seed; a case the list
    already names (``same_name``) is kept as entered. Until #387 neither
    seeder had a caller in any front-end: the button that offered them went
    with the front-end retired at #270, and a new project typed every case by
    hand.
    """
    weight = project.weight
    existing = list(weight.cg_cases) if weight is not None else []
    if weight is None or not weight.items:
        return CgSeedPlan(reason="There is no weight data base yet, so there are no "
                                 "loadings to seed the CG cases from.")
    add: List[CgCase] = []
    missing: List[str] = []
    for seeder in (seed_flight_cases, seed_landing_cases):
        try:
            cases, absent = seeder(project)
        # refusal: a seeder that cannot run names what it lacks in ``absent``;
        # one that raises is stated the same way rather than taking the page down
        except ValueError as exc:
            cases, absent = [], [str(exc)]
        missing += absent
        for case in cases:
            # Kept by name, or by coincidence on weight and station (the D-25a
            # band and the search's CG tolerance, as the MZFW seed already
            # judges it): Appendix A's CG1..CG4 *are* the four WTENV corners
            # under their own names, and a second row for each is no seed.
            if any(same_name(case.name, c.name) or _coincides(case, c)
                   for c in existing + add):
                continue
            add.append(case)
    if not add:
        why = "; ".join(dict.fromkeys(missing)) if missing else "every seeded case is already entered"
        return CgSeedPlan(kept=tuple(c.name for c in existing),
                          reason=f"Nothing to seed: {why}.")
    return CgSeedPlan(add=tuple(add), kept=tuple(c.name for c in existing))


def seed_flight_cases(project: Project) -> Tuple[List[CgCase], List[str]]:
    """The FLIGHT cases **pinned to the WTENV limits** (decision D-27, 2026-08-17).

    The load analysis evaluates the weight/CG limits the user has defined --
    the forward and aft `%MAC` lines of ``weight.envelope`` -- not whatever
    corner the item database happens to reach. So a flight case is a
    structural-limit point by construction: the four FLTLOADS.BAS prompts (aft
    gross, fwd gross, fwd regardless, minimum weight) plus one mid-envelope
    gross-weight loading (``mid gross``, halfway between the fwd-gross and aft
    stations) for the balanced-airplane deliverable. ``weight_lb``/``xcg`` are
    the limit's own; the loading that closes each case is **derived**
    (``loading is None`` -> :func:`sloads.mass_distribution.derive_case_loadings`
    searches the discretionary subsets and solves the ballast, and D-25d's
    credibility gate applies), which is what keeps "the case is on the limit"
    and "the database can fly there" as two statements checked against each
    other rather than one bent to fit the other. Supersedes D-26's *"a case is
    the database's own extreme"* -- the database still owns *whether* a limit
    is reachable, the envelope owns *where* the case sits.

    ``zcg`` is the closing loading's own waterline (D-26a's rule, kept): the
    weight-averaged ``z`` of the base plus the chosen subset, so the solved
    ballast sits on that same waterline and no third number is invented. When
    no subset closes the case at all, the whole-database waterline stands in
    and the case still seeds -- the derivability pin, not the seed, is what
    reports an unreachable limit.

    **When a max zero-fuel weight is entered** (design note 76): each limit
    point but ``min weight`` carries the first real loading that reaches it --
    MZFW payload plus fuel, then full fuel -- and is otherwise left to the
    search (D-76.3); and **four corners** follow (D-76.2;
    :data:`MZFW_CASE_NAMES`): ``mzfw aft`` / ``mzfw fwd`` at MZFW with no
    fuel, ``full fuel aft`` / ``full fuel fwd`` at MTOW with the tanks full,
    each on its limit or at the rows' extreme that way
    (:func:`sloads.mass_distribution.payload_corner`, at most two rows
    part-filled, never ballast). Each is written **with** its loading, so the
    case is an entered loading from birth. A corner that coincides with a case
    already in the list -- weight within the D-25a echo band and CG within the
    search's own match tolerance -- is not written. Without MZFW the list is
    the five above, unchanged, as on the Appendix A airplane.

    Returns ``(cases, missing)`` exactly as :func:`seed_landing_cases` does: an
    empty list and the named missing sources when it cannot seed. Never
    zero-filled.
    """
    from .mass_distribution import _corner_rows, payload_corner
    from .validation import _wtenv_stations, wtenv_fwd_cg_limit_line

    missing = []
    weight = project.weight
    env = weight.envelope if weight is not None else None
    if env is None or not env.gross_weight or not env.fwd_regardless_weight:
        missing.append("the WTENV envelope with its gross and forward-regardless "
                       "weights (the Envelope group)")
    items = weight_rows(project)
    if not items:
        missing.append("the weight item database (the Items grid)")
    stations = _wtenv_stations(project) if not missing else None
    if stations is None and not missing:
        missing.append("a WTENV run (wing XLEMAC/MAC and the envelope)")
    if missing:
        return [], missing
    assert stations is not None and env is not None
    aft = stations["Aft gross station"]
    fwd_g = stations["Forward gross station"]
    fwd_r = stations["Forward regardless station"]
    w_min = stations["Minimum flight weight"]
    x_min = stations["Minimum flight weight station"]
    total = math.fsum(it.weight_lb for it in items)
    # default: an empty item set has no centroid
    z_all = math.fsum(it.weight_lb * it.z for it in items) / total if total else 0.0

    seeds = (
        ("aft gross", env.gross_weight, aft),
        ("fwd gross", env.gross_weight, fwd_g),
        ("fwd regardless", env.fwd_regardless_weight, fwd_r),
        ("min weight", w_min, x_min),
        ("mid gross", env.gross_weight, 0.5 * (fwd_g + aft)),
    )
    assert tuple(n for n, _, _ in seeds) == FLIGHT_CASE_NAMES[:len(seeds)]
    cases = [CgCase(name=name, weight_lb=round(w, 2), xcg=round(x, 2),
                    zcg=round(z_all, 2), analyses={AnalysisKind.FLIGHT})  # note 65 exempt: arithmetic, not text
             for name, w, x in seeds]
    _enter_limit_point_loadings(project, cases)
    _echo_loading_waterlines(project, cases)

    # Note 75 §2's corners (design note 76 D-76.2), each with its loading.
    mzfw = max_zero_fuel_weight(project, required=False)
    fwd_line = wtenv_fwd_cg_limit_line(project) if mzfw > 0.0 else None
    if mzfw > 0.0 and fwd_line is not None:
        mtow = max_takeoff_weight(project, required=False) or env.gross_weight
        base, tanks, _ = _corner_rows(project)
        full = min(math.fsum(it.weight_lb for it in tanks),
                   mtow - math.fsum(it.weight_lb for it in base))
        corners = (
            ("mzfw aft", mzfw, 0.0, "aft"),
            ("mzfw fwd", mzfw, 0.0, "fwd"),
            ("full fuel aft", mtow, full, "aft"),
            ("full fuel fwd", mtow, full, "fwd"),
        )
        assert tuple(n for n, *_ in corners) == MZFW_CASE_NAMES
        for name, w, fuel, edge in corners:
            found = payload_corner(project, w, fuel, edge, aft_limit=aft,
                                   fwd_limit_at=fwd_line)
            if found is None or any(_coincident(c, found.weight_lb, found.cg_x)
                                    for c in cases):
                continue
            cases.append(CgCase(name=name, weight_lb=round(found.weight_lb, 2),
                                xcg=round(found.cg_x, 2), zcg=found.cg_z,
                                analyses={AnalysisKind.FLIGHT}, loading=found.loading))  # note 65 exempt: arithmetic
    return cases, []


def _enter_limit_point_loadings(project: Project, cases: List[CgCase]) -> None:
    """Give each envelope limit point a real loading where one reaches it
    (design note 76 D-76.3): the point keeps its weight and station, and the
    first of :func:`sloads.mass_distribution.limit_point_loading`'s rules that
    lands on it -- MZFW payload plus fuel, then full fuel -- is entered on the
    case. A point no loading reaches is left to the D-27 search, its ballast
    flagged as before. ``min weight`` is OEW and has no choice to make."""
    from .mass_distribution import limit_point_loading

    for case in cases:
        if case.name == "min weight":
            continue
        found = limit_point_loading(project, case.weight_lb, case.xcg)
        if found is not None:
            case.loading = found[0].loading


def _coincident(case: CgCase, weight_lb: float, xcg: float) -> bool:
    """Is a seed the same point as ``case`` -- weight within the D-25a echo band
    and CG within the loading search's match tolerance (D-63.5's skip rule)?"""
    from .mass_distribution import cg_match_tolerance, echo_weight_tolerance
    return (abs(case.weight_lb - weight_lb) <= echo_weight_tolerance(case.weight_lb)
            and abs(case.xcg - xcg) <= cg_match_tolerance())

"""Per-module input dataclasses (split from models.py at M3-1).

The ``*Input`` slices of :class:`~sloads.models.project.Project`, the
MissingInputError guard type, and the fuselage-outline default helper.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Optional, Sequence, Set, Tuple, Type

from ..constants import (
    DEFAULT_REF_AXIS_PCT,
    MECH_FAILURE_DECAY_TIME_S,
    TAIL_STALL_ALPHA_DEG,
    ULTIMATE_FACTOR,
)
from .enums import (
    AnalysisKind,
    EngineType,
    EngineWeightType,
    GearCarrier,
    GearLeg,
    GroundCaseRole,
    MassComponent,
    MassItemKind,
    RotorDirection,
    RotorType,
    TailType,
    VdBasis,
    WingCarriage,
)

Vec3 = Tuple[float, float, float]




class MissingInputError(ValueError):
    """A module cannot run because a required ``Project`` input is absent.

    Raised at a module's entry guards when the slice (or a required upstream
    result/geometry/aero slice) it needs is missing, or a required input list is
    empty -- i.e. "not my turn" on a partially-filled project.
    :func:`sloads.registry.run_all_modules` catches **only** this and skips the
    module. A plain :class:`ValueError` from a module signals an *invalid domain
    input* or a genuine calc defect (per the error-handling contract in
    ``docs/10_standard/00_program_overview.md``) and now propagates instead of
    vanishing from run-all/export. It subclasses :class:`ValueError`, so every
    existing ``except ValueError`` (the GUI pages, the CLI) still catches it."""


#: The two refusals a caller may read as "this cannot be produced from this
#: project" (#316, #330; ``00_program_overview.md`` §Error handling):
#: :class:`MissingInputError`, the inputs are not there, and a plain
#: ``ValueError``, they are there and the calc refused them -- a curve half
#: entered, an area typed as zero -- which G-OR-7 keeps a report built
#: mid-entry building around (#71). **The one owner**: every handler in
#: ``sloads/`` that turns a refusal into an absence, a fallback or a withheld
#: warning catches this and nothing wider (guard
#: ``tests/test_report_absence.py``). Neither is silent where it becomes an
#: absence: ``report.oracle_content.run_sections`` states a section's refusal
#: in its own words. Here beside :class:`MissingInputError`, below every layer
#: that catches it, because the calc layer never imports ``report``.
#: ``report.render.NonFiniteValue`` is not in it and subclasses neither
#: member, so a NaN passes every such handler. A ``ZeroDivisionError`` is not
#: in it either: a divisor an input can zero is refused by name where it
#: divides (#330), and one that is not is a defect.
REFUSALS: Tuple[Type[Exception], ...] = (MissingInputError, ValueError)


@dataclass
class Rotor:
    """A turbine or compressor rotor, used for sudden-stoppage and gyro loads.

    Provide ``inertia`` directly when a measured polar moment of inertia is
    known; otherwise it is approximated as a solid disk from ``diameter_in`` and
    ``weight_lb``.

    ``max_rpm`` is **signed** and is the one owner of the rotor's spin sense:
    clockwise from the pilot's seat (viewed from the rear, looking forward) is
    positive -- ENGLOADS's own input convention. There is no separate direction
    field; the one that existed was read by nothing and retired at #332.
    """
    diameter_in: float          # rotor diameter, inches
    weight_lb: float            # rotor weight, lb
    max_rpm: float              # signed; clockwise (pilot's view) is positive
    rotor_type: RotorType = RotorType.TURBINE  # read by no calculation
    inertia: Optional[float] = None  # measured polar inertia, slug-ft^2 (overrides geometry)


@dataclass
class EngineInput:
    """Complete input set for an engine-mount loads run.

    Field names follow the manual; turboprop-only fields are optional and only
    required when ``engine_type`` is TURBOPROP.
    """
    # Identification
    engine_designation: str = ""        # e.g. "CONTINENTAL IO-520-BB"
    prop_designation: str = ""          # e.g. "HAM STD 1803"
    engine_type: EngineType = EngineType.RECIPROCATING

    # Common inputs
    limit_load_factor: float = 0.0      # LIMNZ
    engine_weight_lb: float = 0.0       # ENGWT
    engine_cg: Vec3 = (0.0, 0.0, 0.0)   # XENG, YENG, ZENG
    prop_weight_lb: float = 0.0         # PROPWT
    prop_diameter_in: float = 0.0       # PROPDIA
    prop_inertia: Optional[float] = None  # measured propeller polar inertia, slug-ft^2 (overrides geometry)
    prop_blades: int = 0                # NOBLADES
    takeoff_rpm: float = 0.0            # TORPM
    max_cont_rpm: float = 0.0           # CONTRPM
    prop_cg: Vec3 = (0.0, 0.0, 0.0)     # XPROP, YPROP, ZPROP

    # Reciprocating-only
    takeoff_hp: Optional[float] = None      # TOHP
    max_cont_hp: Optional[float] = None     # MAXCONTHP
    cylinders: Optional[int] = None         # CYL

    # Turboprop-only
    max_engine_torque: Optional[float] = None   # ENGTORQ, ft-lb
    cruise_torque: Optional[float] = None       # CRUZTORQ, ft-lb
    hub_weight_lb: Optional[float] = None       # HUBWT
    stop_time_s: Optional[float] = None         # DT, sudden-stoppage time
    rotors: List[Rotor] = field(default_factory=list)
    # FAR 25-only: read on the Part 25 basis (Project.is_part25, design note 80)
    max_accel_torque: Optional[float] = None    # FAR 25.361(a)(3)(ii) max accelerating torque, ft-lb
                                                # (blank -> falls back to max_engine_torque)
    # v54 (L-7 hop passenger, note 19 decision L-7.10): the engine's design
    # thrust, lb. Read by ``balance.hub_thrust_set`` (#10, shipped 2026-08-17),
    # which applies it as an axial ``FORCE`` at this engine's hub -- ``prop_cg``,
    # falling back to ``engine_cg`` -- in every assembled **flight** case.
    # ``None`` or ``0`` applies nothing, which is every shipped fixture.
    thrust_lb: Optional[float] = None
    # Concept-mode advisory rates: the concept's real 25.371 body pitch/yaw rates,
    # if known. Used ONLY to guard condition_25_371's fixed FAR 23.371(b) stand-in
    # (2.5 rad/s yaw, 1 rad/s pitch): when either declared rate exceeds the stand-in
    # the gyro moment (linear in body rate) is non-conservative, so the result
    # carries an under-prediction warning. Advisory only -- they do NOT change the
    # computed moment (D-2: keep the fixed stand-in, guard + warn, no rate-derivation
    # math). Blank -> no guard, fixed stand-in unchanged.
    design_yaw_rate_rad_s: Optional[float] = None    # concept real yaw rate (25.371)
    design_pitch_rate_rad_s: Optional[float] = None  # concept real pitch rate (25.371)
    # Weight-database row selectors (v56, note 36 OV-7 -- the D-25 mass SSOT
    # linkage, stated where it is consumed). Each names a ``weight.items`` row
    # by ``name`` (matched with ``same_name``); with a selector set the engine/
    # prop weight falsy-derives from the row's ``weight_lb`` and the CG derives
    # from the row's ``(x, y, z)`` when left ``(0, 0, 0)``; a typed value
    # overrides, and a disagreement warns (``engine_mass_row_mismatch``). Blank
    # = no derivation (today's behaviour); a selector naming no row is refused
    # by name (the C210-21 pattern). Identity stays an input, never inferred.
    engine_mass_item: str = ""
    prop_mass_item: str = ""
    # The engine's thrust line, entered as two points (design note 53, D-53.1).
    # Both or neither: one point alone is a half-entered line and is refused by
    # name (the C210-21 load-bearing-blank pattern), never silently half-used
    # and never completed from a derived second point. ``thrust_line_fwd`` is
    # the **forward** point, stated and never inferred from the smaller
    # fuselage station (D-53.2) -- which is what makes a pusher installation
    # expressible without a special case, since the torque's sense is about
    # which way the shaft turns as the pilot sees it and not about which end
    # the propeller is on.
    #
    # ``(0, 0, 0)`` on both means **not entered**, and the axis is then the
    # airplane's forward direction, marked ASSUMED wherever it is printed
    # (D-53.3). The zero sentinel rather than ``Optional`` follows
    # ``LandingGearInput.attach``, the schema's existing convention for an
    # optional station triple, and it is not merely for consistency: the oracle
    # GUI renders every field generically, and a ``None`` triple came back as
    # ``(0, 0, 0)`` from an untouched render -- the load-bearing-blank class
    # (#121/#145) reaching a field on its first day. Registered in
    # ``field_registry.SENTINEL_DEFAULTS`` beside ``attach`` for the same reason.
    # A point at the origin in all three coordinates is not a thrust line
    # anybody means: it is on the centreline, at the nose datum, at waterline 0.
    #
    # It is deliberately **not** derived from the engine CG and the hub: that is
    # a line between two *mass* stations and inherits every error in either --
    # measured 14.0 deg off x on ``ga6_normal`` and 71.6 deg, very nearly
    # straight up, on ``cessna_210``, whose engine CG waterline is a filed
    # defect. Owner: ``export/coordinates.engine_thrust_axis``.
    thrust_line_aft: Vec3 = (0.0, 0.0, 0.0)
    thrust_line_fwd: Vec3 = (0.0, 0.0, 0.0)
    # Which way the propeller turns, **viewed from the rear of the engine
    # looking forward** -- the pilot's view, and the same viewpoint
    # :class:`~sloads.models.enums.RotorDirection` already documents for a
    # turbine rotor (design note 53, D-53.4). One enum, one meaning.
    #
    # Per engine rather than per airplane, because a counter-rotating twin is
    # ordinary in this class and an airplane-level field would make the one
    # configuration that needs it the one that cannot be stated. Clockwise is
    # the default and is what every published torque assumed before this field
    # existed, so no shipped project moves by a pound-foot; a counter-clockwise
    # engine reverses the sign of every torque it delivers to the airframe
    # (D-53.5), and of nothing else -- the gyroscopic condition already
    # publishes all four sign combinations, so its envelope is the same either
    # way (D-53.6).
    prop_direction: RotorDirection = RotorDirection.CLOCKWISE
    # What the engine mount reacts into (v52, decision BM-4 / note 24 R-9):
    # "fuselage" or "wing". The LRA beam model ties the engine's mount + hub
    # nodes rigidly to this parent's beam. None -> inferred from the engine CG
    # butt line against the wing side of body, MARKED ASSUMED in the deck
    # header -- the same explicit-with-flagged-inference shape as the gear's
    # ``carrier`` (G-2), which is BM-4's gear half and is not duplicated here.
    mounted_on: Optional[str] = None            # "fuselage" | "wing"
    # v71 (design note 66 D-66.12a, #319): the windmilling propeller's disc drag
    # coefficient, on the disc area at the one-engine-out case's dynamic
    # pressure -- from the propeller maker's data or the 23.367(a)(3) history.
    # Read only by the balanced one-engine-out case, for the drag it delivers at
    # this engine's hub when this engine is the failed one. ``None`` delivers
    # ONENGOUT's Glauert term instead, which the manual (Ch 11 p88) calls the
    # most the drag can be (C_D,disc 0.50), and the case states it as that
    # bound. The ONENGOUT march reads it too (owner ruling 2026-10-04, which
    # reversed D-66.12a's (a')), so an entered value moves the fin loads.
    windmill_drag_cd: Optional[float] = None
    # v82 (design note 74 D-74.3, #405): the blade travel time to feather, s.
    # Entered, the pilot starts the feather 2 s after the failure (23.367(b),
    # owner assumption) and the drag ramps to Torenbeek's feathered G-83 drag
    # over this time, on the 23.367(a)(1) and low-end cases; never (a)(2).
    # ``None``: no feather, the drag holds at the peak (the v81 march).
    feather_travel_time_s: Optional[float] = None

    @property
    def is_turboprop(self) -> bool:
        return self.engine_type == EngineType.TURBOPROP


# --------------------------------------------------------------------------- #
# Mass properties (WTESTIMA / WTONECG) -- the Project.weight slice
# --------------------------------------------------------------------------- #
@dataclass
class MassItem:
    """One row of the weight database: a component's weight and station.

    ``weight_lb`` at fuselage station ``x``, butt line ``y`` and waterline ``z``
    (all inches). ``ixx``/``iyy``/``izz`` are the item's *own* moments of inertia
    about its CG in **lb-in^2** (the units the original data base stores), added
    to the parallel-axis transfer in WTONECG; leave them 0 for a point mass.

    ``component`` (step B1) tags which structural component carries the item —
    the partition :mod:`sloads.mass_distribution` needs to turn this database
    into per-component station inertia. ``kind`` and ``component`` are
    orthogonal: ``kind`` says *when* the item is aboard, ``component`` says
    *where its weight is reacted*. ``None`` means "not tagged" and the
    distribution falls back to
    :func:`sloads.mass_distribution.infer_component`; see
    :class:`~sloads.models.enums.MassComponent` for why the tag is explicit
    rather than inferred by default.
    """
    name: str
    weight_lb: float
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    ixx: float = 0.0
    iyy: float = 0.0
    izz: float = 0.0
    kind: MassItemKind = MassItemKind.EMPTY
    component: Optional[MassComponent] = None
    #: Mission fuel and anything else that can be **burned or expended down to a
    #: partial value** rather than only being aboard or absent (decision G-5).
    #: Deriving a loading for a ``GROUND`` target burns consumables down --
    #: continuously, proportionally across them so a tank layout is preserved --
    #: *before* dropping any discretionary payload, because a design landing
    #: weight is fuel burned off (23.473(b)/(c)), not a passenger left behind.
    #: Which rows are fuel is an **input**, not a name match, on the same
    #: reasoning that made ``component`` explicit. Three consumers, one field:
    #: this rule, wing-tank fuel separability, and G-4's max-landing-weight
    #: estimate, which leaves a consumable row out.
    #: ``False`` is today's behaviour, so no flight case moves by a pound.
    consumable: bool = False
    #: Fuel the engines can draw, wherever it sits -- a tank row or a
    #: ``MINIMUM`` 23.25(b)(3) half-hour row alike (design note 67 D-67.10).
    #: It is what the operating empty weight leaves out:
    #: :func:`sloads.mass_distribution.oew_items` is the ``EMPTY`` and
    #: ``MINIMUM`` rows less these. **Unusable fuel and oil is not usable fuel**
    #: -- it is part of the operating airplane and stays in OEW, which is why
    #: the tag is named for what it excludes and not just "fuel".
    #:
    #: Orthogonal to ``consumable``, which says what G-5 may *burn down*:
    #: a half-hour fuel row is usable and not consumable, mission fuel is
    #: both, and a non-fuel expendable is consumable and not fuel. No implication between them is enforced.
    #: An **input**, never a name match (note 63 OV-1): the v73 hop infers
    #: nothing, so a migrated row reads ``False`` until someone tags it, and the
    #: OEW mass set names every ``MINIMUM`` row it kept so an untagged fuel
    #: row is visible rather than silently aboard. Read by the OEW partition,
    #: the zero-fuel estimates and the fuel basis (design note 75); no load
    #: reads it.
    usable_fuel: bool = False
    #: Fraction of this row -- its weight **and** its own ``ixx``/``iyy``/``izz``
    #: -- reacted by the **wing (both sides together)**; the remainder by
    #: ``component`` (design note 29, decision WF-2). Both parts share the row's
    #: position, so WTONECG/WTENV weight, CG and inertia are unchanged; only the
    #: reaction partition (:func:`sloads.mass_distribution.reacted_parts`)
    #: splits it. It is a *fraction*, not a pound figure, so that G-5 burn-down
    #: and a D-25 loading fraction -- which scale the row in time -- leave the
    #: wing/body split invariant. ``0.0`` (default) is today's behaviour; a
    #: non-zero value on a row already tagged ``WING`` is rejected by validation.
    #: Written for the three fixtures whose wing-tank fuel sat inside an
    #: undivided ``"Fuel to gross"`` row and so rode both beams.
    wing_fraction: float = 0.0
    #: How the member that carries this row carries it (design note 63 D-63.3,
    #: design note 86 D-86.6). ``PANEL`` spreads it: over the wing by WINGINER's
    #: tapered density, over a tail surface by area, along the body outline for a
    #: fuselage row. ``POINT`` keeps it at its own ``x``/``y``/``z``. Blank is the
    #: component's rule (:func:`sloads.mass_distribution.carriage_of`): spread on
    #: the wing and tail, a point on the fuselage, so a body shell is spread only
    #: when it is tagged. The fifth orthogonal tag on a row -- ``kind`` (when
    #: aboard), ``component`` (which beam), ``consumable`` (burnable),
    #: ``wing_fraction`` (the wing's share) and this.
    carriage: Optional[WingCarriage] = None
    #: Which landing-gear leg this row is part of, if any (#384): ``MAIN`` rows
    #: are the main-gear pair, ``NOSE`` rows the nose leg, and a leg's own mass
    #: in the gear report's free body (G-12a) derives from them
    #: (:func:`sloads.gear_loads.leg_weight`) unless the Geometry page types
    #: it. ``None`` is "not a gear row". The sixth typed tag, for the same
    #: reason as the other five: the row's name cannot be trusted to say it.
    gear: Optional[GearLeg] = None
    #: The row is **required crew** (design note 75, #337): the 23.25(b)(2)
    #: minimum crew, "assuming a weight of 170 pounds for each crewmember" (UG
    #: §4.3.1.2 p4-3), which the minimum flight weight and therefore every
    #: zero-fuel weight carries. Orthogonal to ``kind`` as ``usable_fuel`` is;
    #: a crew row belongs in ``MINIMUM``, and validation says so by name
    #: (``crew_not_minimum``) and warns a database with none
    #: (``minimum_crew_missing``). The seventh typed tag, an **input** and never
    #: a name match (note 63 OV-1): the v82 hop infers nothing. Not ``crew``:
    #: that is :class:`WeightEstimationInput`'s numeric crew count.
    required_crew: bool = False
    #: The fuel tank this row's fuel is in, by name (``geometry.tanks``; design note 86
    #: D-86.15, #111). The tank then gives the row its ``x`` and ``y``, in the weight and
    #: CG as in the loads, and the fuel is spread along it; the row keeps its ``z``. The
    #: sign of ``y`` still says which side, and 0 is both. Blank: a point where entered.
    #: A row in a tank is not spread any other way, so its ``carriage`` is not read.
    tank: str = ""


@dataclass
class WeightEstimationInput:
    """Mission inputs for WTESTIMA (the statistical weight estimate).

    ``max_continuous_hp`` is the combined total installed max-continuous power the
    weight estimate correlates against. It is **single-sourced from the engine list**
    (Step M2-6): the estimator uses ``sum(engines[].max_cont_hp)`` unless
    ``override_max_continuous_hp`` is set, in which case the stored
    ``max_continuous_hp`` is used instead. This keeps the two power concepts distinct
    (per-engine max-continuous on the Engine Mount page vs. the combined-total figure
    the weight estimate needs) while removing the silent-drift path -- see
    :func:`sloads.derived_geometry` / ``weight_estimate._max_continuous_hp``. When
    no engine carries ``max_cont_hp`` (older files), the stored total is the fallback.
    """
    airplane: str = ""
    max_continuous_hp: float = 0.0   # HP -- combined total; override value (see class doc)
    override_max_continuous_hp: bool = False  # use the stored total instead of the engine sum
    engine_count: int = 0            # NOENGS; 0 = derive from len(Project.engines) (#385, OV-1)
    seats: int = 1                   # SEATS (170 lb each) -- total occupant seats
    crew: int = 1                    # flight crew (170 lb each); part of the operating
                                     # empty weight (OEW = empty + crew*170), not payload.
                                     # Also the required-crew count the FAR 23 seat-limit
                                     # check subtracts (passenger seats = occupants - crew).
    cruise_hours: float = 0.0        # HOURS on full tanks at cruise power
    baggage_lb: float = 0.0          # BAG
    pressurized: bool = False        # P$ = "P"
    engine_weight_type: EngineWeightType = EngineWeightType.RECIP_4CYCLE


@dataclass
class WeightEnvelopeInput:
    """Structural weight/CG limits for WTENV (the discretionary-loading envelope).

    The three CG limits are percentages of MAC; WTENV turns them into fuselage
    stations via ``X = XLEMAC + (pct/100)*MAC`` using the wing geometry
    (Reference 1 Ch 3). ``gross_weight`` is the structural gross weight (the aft-
    and forward-gross limits); ``fwd_regardless_weight`` is the reduced weight at
    which the forward-regardless limit applies. ``xlemac``/``mac`` are an optional
    direct override used only when no geometry slice is present (otherwise WTENV
    reads them from the ``wing_surface`` of ``Project.geometry``).

    ``fuselage_nose_x``/``fuselage_tail_x`` are an optional direct override of the
    physical fore/aft fuselage station extent used to reject a nonphysical
    moment-balance ballast station (a station outside the fuselage -- e.g. forward
    of the nose datum -- is emitted as a "(none -- ...)" marker rather than a wild
    number; M1-11). When absent WTENV reads the extent from the ``Project.geometry``
    fuselage outline, and failing that falls back to the station-0 datum (only a
    station ahead of the nose is rejected).
    """
    gross_weight: float = 0.0
    aft_gross_pct_mac: float = 0.0
    fwd_gross_pct_mac: float = 0.0
    fwd_regardless_pct_mac: float = 0.0
    fwd_regardless_weight: float = 0.0
    wing_surface: str = "wing"
    xlemac: Optional[float] = None
    mac: Optional[float] = None
    fuselage_nose_x: Optional[float] = None
    fuselage_tail_x: Optional[float] = None


@dataclass
class WeightInput:
    """The single shared weight database read by every mass-properties module.

    ``estimation`` drives WTESTIMA (the statistical first cut); ``items`` is the
    explicit, itemized mass list WTONECG and WTENV sum; ``envelope`` carries the
    structural CG limits WTENV needs. The pieces are loosely coupled: WTESTIMA
    estimates totals from the mission, the itemized list carries the per-item
    stations that estimation cannot supply, and the envelope adds the limit
    definitions.

    ``cg_cases`` (Step D5) is the shared list of named loading scenarios --
    weight + CG points entered once on the Weight/CG Grid & Payload Cases page
    and overlaid on the ``weight_envelope`` chart. Since **step 10 piece 2**
    (decision G-3) it is the *only* case list: each case carries the
    ``analyses`` it is run for, ``FlightLoadsInput.cg_cases`` and
    ``LandingInput.cg_cases`` are gone, and every consumer reads the one
    resolver in :mod:`sloads.cg_cases` rather than filtering for itself.

    ``max_landing_weight_lb`` (G-4) and ``max_takeoff_weight_lb`` (G-14) are the
    **single owners** of those two airplane-level limits -- certified numbers,
    not properties of a loading, so they sit beside ``items`` and ``envelope``
    where the estimate's own inputs live. ``max_zero_fuel_weight_lb`` (design
    note 63 D-63.5, v67) is the third: Part 25's zero-fuel design weight
    (25.321), ``0`` = not entered, nothing derives it silently -- stored by #289
    and read by nothing until #292 seeds the zero-fuel cases from it. Read the
    first two through :func:`sloads.cg_cases.max_landing_weight` /
    :func:`sloads.cg_cases.max_takeoff_weight`, never off a case list: the
    fallback that field replaced took ``max(landing cg_cases)``, which yields
    **MLW, not MTOW**. The ordering chain ``empty weight <= MLW <= MTOW <= sum(items)``
    is checked in one place by :mod:`sloads.validation`.

    ``0`` means "not entered": the calc **refuses** rather than falling back
    (the suite's standing habit), and only the GUI offers the derived estimate
    for acceptance.
    """
    estimation: Optional[WeightEstimationInput] = None
    items: List[MassItem] = field(default_factory=list)
    envelope: Optional[WeightEnvelopeInput] = None
    cg_cases: List["CgCase"] = field(default_factory=list)
    max_landing_weight_lb: float = 0.0   # MLW -- SSOT (G-4); moved off LandingInput
    max_takeoff_weight_lb: float = 0.0   # MTOW -- SSOT (G-14); a single CG-independent
                                         # scalar, constant between the fwd/aft CG limits
    max_zero_fuel_weight_lb: float = 0.0  # MZFW -- SSOT (note 63 D-63.5); 0 = not entered.
                                          # Stored since v67 (#289); the seeds it drives
                                          # ("mzfw aft"/"mzfw fwd"/"full fuel aft") are #292
    inertia_basis: str = "distributed"    # Iyy, IZZ for 23.423(b), 23.443(c) and 23.367:
                                          # "distributed" / "rod_estimate" (note 86 D-86.9)

    def database_totals(self) -> Tuple[float, float, float]:
        """``(database total, empty weight, useful)`` summed directly from ``items``.

        The concept-mode "direct-weight path": instead of WTESTIMA's GA-calibrated
        statistical estimate, derive the weights straight from the itemized data
        base -- the EMPTY rows' sum is the manufacturer's *empty weight* (it was
        named and displayed "OEW" until #94/C210-12, but OEW adds the MINIMUM
        crew), useful load the minimum + discretionary items. Returns
        ``(0, 0, 0)`` for an empty data base.

        **The first element is not MTOW** (decision G-14). It is the sum of every
        row, and a database can hold full fuel *and* full payload at once, which no
        real loading can: measured 2026-08-14 it exceeds the entered design weight
        by 964 lb on the ATR fixture and 1,800 lb on ``concept_regional_jet``. It is
        an upper bound, and the ordering chain treats it as the **ceiling** of
        ``empty weight <= MLW <= MTOW <= sum(items)``. For the design take-off
        weight read :func:`sloads.cg_cases.max_takeoff_weight`.

        Named ``direct_totals`` until 2026-08-15, when the FAR 23 gate was
        re-pointed: that name said where the numbers come from and not what they
        are, and every caller bound the first element to a variable called
        ``mtow``. The name now says "the database's totals", which is what the
        ceiling is.
        """
        database_total = math.fsum(it.weight_lb for it in self.items)
        empty = math.fsum(it.weight_lb for it in self.items if it.kind == MassItemKind.EMPTY)
        return database_total, empty, database_total - empty


# --------------------------------------------------------------------------- #
# Aerodynamic surface geometry (WINGGEOM) -- the Project.geometry slice
# --------------------------------------------------------------------------- #
# (fuselage station X, span coordinate), inches. The span coordinate is a butt
# line on a butt-line-span surface (wing, h-tail, their controls) and a
# **waterline** on a waterline-span one (fin, rudder) -- the plane is the
# surface's, owned by ``sloads.tail_geometry.surface_plane`` (D-54.2/#220).
XYPoint = Tuple[float, float]


@dataclass
class SurfaceInput:
    """One aerodynamic surface for WINGGEOM, defined by its edge polylines.

    ``leading_edge``/``trailing_edge`` are lists of ``(X, span)`` points ordered
    root -> tip (fuselage station X and the surface's span coordinate, both
    inches), exactly as the original program prompts for them. The span
    coordinate is a butt line on a butt-line-span surface and a waterline on a
    waterline-span one (fin, rudder) -- see :data:`XYPoint` and the plane owner
    ``sloads.tail_geometry.surface_plane``. ``elements`` is the strip count the
    chord is integrated over (``H`` in WINGGEOM.BAS; the Appendix A wing uses 20).
    ``symmetric`` marks a surface symmetric about the airplane centre plane (wing,
    horizontal/vertical tail) versus one defined on a single side (aileron, flap);
    whether the flag *draws* a mirror is the plane's decision, never the flag's
    alone -- a waterline-span surface has no mirror below the airplane.

    ``ref_axis_pct`` is the surface's **loads reference axis** as a fraction of
    the local chord — the elastic axis of the beam model the exported loads are
    applied to (typically 0.40–0.50 of chord for a wing box). The calc itself
    stays on the original suite's 25% chord (AIRLOADS/WINGINER/NETLOADS,
    oracle-locked); the cumulative torsion is *transferred* to this axis at the
    render/export boundary (``net_loads.to_loads_ref_axis``). ``None`` means
    "not entered" (v52, note 24 R-7c): every reporting consumer reads the
    effective value through :attr:`ref_axis`, which falls back to the original
    quarter-chord (so a bare project keeps the oracle reporting exactly), while
    the LRA beam-model exporter — a *structural* consumer, for which a beam on
    an unstated axis is the silently-defaulted case — refuses ``None`` rather
    than assuming.

    ``front_spar_x_in``/``rear_spar_x_in`` are the surface's front and rear spar
    **fuselage stations** (in, global X). For the wing they locate the
    **carry-through** the fuselage's unbalanced moment is reacted over (Ref 1
    Ch 15 p103; :func:`sloads.derived_geometry.carry_through`, backlog M4-1).
    They are the station an analyst measures off a drawing, which is what the
    chord fractions they replaced could not be: a fraction is taken on the
    centreline root chord, the fittings are at the fuselage, and on a swept or
    cranked wing no value of the fraction reconciles the two (v61, note 50
    OR-121). ``None`` means "not entered" and carries note 36's OV-1 contract —
    blank derives, typed overrides: the resolver computes the station from
    :data:`~sloads.constants.DEFAULT_FRONT_SPAR_PCT` /
    :data:`~sloads.constants.DEFAULT_REAR_SPAR_PCT` of the root chord and marks
    the result ``assumed``, so an assumed spar location is never reported as
    input.

    ``sob_y_in`` is the surface's **side-of-body butt line** (in) -- where the
    surface structurally attaches to the fuselage. One quantity, two consumers
    (decision BM-1): the wing side-of-body reporting node, and the h-tail
    fuselage attachment pair. ``None`` means "not entered": the resolver
    (:func:`sloads.derived_geometry.sob_station`) then falls back to half the
    fuselage width **marked assumed**, and never to ``wing_mass.inboard_rib_y``,
    which is the WINGINER mass-panel start, not a body dimension.

    ``tip_cap_width_in`` (v56, note 36 OV-4) is the **rounded tip cap's width**
    (in) -- the planform rounding the edge polylines cannot carry, because they
    end square by construction. It is geometry, entered once with the surface
    (GR-INPUT-2); the TAU rounded-tip ratio falsy-derives from it as
    ``tip_cap_width_in / semi-span``
    (:func:`sloads.derived_geometry.tip_ratio_from_planform`). ``0.0`` means a
    square tip, which is today's meaning of a blank ``tip_ratio``.

    ``hinge_line`` (v65, design note 54 D-54.1 / #25 step 2) is the control
    surface's **aerodynamic hinge axis** as an ``(X, span)`` polyline, entered
    on a control surface (elevator/rudder/aileron/flap) only. It is one of the
    boundary lines of the D-54.1 model: it splits the control's planform into
    the area forward of the hinge and aft of it
    (:func:`sloads.tail_geometry.control_hinge_areas`), which is what a blank
    ``elevator_fwd/aft_hinge_sqft`` / ``rudder_fwd/aft_hinge_sqft`` derives
    from. Empty means "not entered" -- the hinge-area scalars then stay typed,
    exactly as before the line existed. Distinct from
    ``TailMassInput.hinges_span_in``, which is the hinge **fittings'** span
    stations for the discrete control-load path, not the axis's planform line.

    A control surface's ``trailing_edge`` may be left **empty** (D-54.1): it
    then derives from its parent surface's TE over the control's span
    (:func:`sloads.tail_geometry.derived_control_trailing_edge` -- the
    physical fact that the two are one line). An entered control TE is
    validated to lie on the parent's
    (:func:`sloads.tail_geometry.validate_control_trailing_edge`), and is the
    right form where the true end-closure departs from the derivation (the
    GA6 aileron's root closure).
    """
    name: str
    leading_edge: List[XYPoint]
    trailing_edge: List[XYPoint]
    symmetric: bool = True
    elements: int = 20
    tip_cap_width_in: float = 0.0            # rounded tip-cap width, in; 0 = square tip (OV-4)
    ref_axis_pct: Optional[float] = None     # fraction of chord; None -> not entered (R-7c)
    front_spar_x_in: Optional[float] = None  # fuselage station, in; None -> derived default (OR-121)
    rear_spar_x_in: Optional[float] = None   # fuselage station, in; None -> derived default (OR-121)
    sob_y_in: Optional[float] = None         # side-of-body butt line, in; None -> assumed fallback (BM-1)
    hinge_line: List[XYPoint] = field(default_factory=list)  # control hinge axis; empty = not entered (D-54.1)
    #: How the control surface's own load enters its parent (design note 71
    #: D-71.9, moved here from ``TailMassInput`` at v80 -- beam-model geometry,
    #: entered with the surface it describes): ``"smeared"`` keeps the control
    #: part inside the parent's spanwise distribution; ``"discrete"`` removes it
    #: and re-enters it as hinge reactions plus an actuator load at the span
    #: stations below (plan 09 T-4/T6, note 56's bridge). Read on a control
    #: surface (elevator, rudder) through ``tail_span.control_load_mode``.
    control_load_mode: str = "smeared"
    #: Hinge span stations, measured from the surface root along its span (in);
    #: at least two for ``"discrete"``.
    hinges_span_in: List[float] = field(default_factory=list)
    #: The actuator's span station (in), inside the span the hinges hold.
    actuator_span_in: float = 0.0

    @property
    def ref_axis(self) -> float:
        """The effective LRA chord fraction: entered value, else the 25% default.

        The reporting consumers' accessor — with it a bare project's torsion
        stays about the original quarter chord, bit-identically. The LRA
        beam-model exporter deliberately reads the raw field instead and
        refuses ``None`` (note 24 R-7c / BM-3)."""
        return DEFAULT_REF_AXIS_PCT if self.ref_axis_pct is None else self.ref_axis_pct


@dataclass
class FuselageSection:
    """One fuselage cross-section station for the body outline (Step G1).

    ``x`` is the fuselage station (in); ``width``/``height`` the maximum body
    width and height (in) at that station. The cross-sectional area used by the
    G4 slender-body pitching-moment estimator is derived as an ellipse
    (``pi/4 * width * height``) -- the sections are the station-area table that
    both the three-view body profile and that estimator read.

    ``z_centre`` (v52, note 24 R-4) is the section's centre **waterline** (in)
    -- the fuselage LRA point at this station is ``(x, 0, z_centre)``. ``None``
    means "not entered": the LRA beam-model exporter then defaults the whole
    line from :func:`sloads.derived_geometry.body_drag_waterline` and marks it
    assumed, which is the suite's standing no-body-centreline-datum fallback.
    """
    x: float
    width: float
    height: float
    z_centre: Optional[float] = None


@dataclass
class FuselageOutline:
    """The fuselage body outline: cross-sections ordered nose -> tail (Step G1).

    A station-area table (:class:`FuselageSection` list) that gives both the
    three-view body profile and the cross-sectional-area distribution the G4
    fuselage pitching-moment estimator consumes, and -- since v77 (design note
    69 D-69.4) -- the two body scalars that belong with it:

    ``body_drag_waterline_z`` is the waterline the airplane's NON-WING drag is
    applied at in the assembled model (in). **0 -> derive it**
    (:func:`sloads.derived_geometry.body_drag_waterline`): the derived value is
    the wing reference plane ``zw``, marked assumed and stated in-band. Note 24
    D-1: the height this load acts at is the *only* free parameter in the
    body-axial carrier, so it is stated, not guessed from geometry that does
    not mean what it looks like. It also defaults the section centre line
    (:func:`~sloads.derived_geometry.fuselage_centreline`) where ``z_centre``
    is blank, which is why it lives on the outline it defaults. Moved here
    from ``LayoutInput`` at v77 with unchanged semantics.

    ``airplane_length_in`` is SELECT's LF, the whole-airplane length (in) both
    tail inertia defaults use -- the 23.423(b) pitch inertia
    ``Iyy = W*LF^2/g/12*0.44`` and the 23.441 default ``IZZ``. A **collapsed
    override** (note 39 OV-1): blank derives from the outline's own length
    (:func:`~sloads.derived_geometry.airplane_length_in`, the one read point),
    a typed value governs and is marked. An original SELECT input, so Appendix
    A types it. One home since v55 (#52); on ``EmpennageInput`` until v77.
    """
    sections: List[FuselageSection] = field(default_factory=list)
    body_drag_waterline_z: float = 0.0   # 0 -> derived (zw), marked assumed
    airplane_length_in: float = 0.0      # LF; 0 -> derived from the outline length
    #: The waterline the fuselage beam (its loads reference axis) runs on, in;
    #: ``0`` = not entered, the section-centre line stands in (design note 71
    #: D-71.7, moved here from ``FuselageMassInput.ref_waterline`` at v80:
    #: where the body beam sits is geometry, not mass).
    beam_waterline_z: float = 0.0


@dataclass
class FuelTank:
    """One fuel tank: where it starts and ends (design note 86 D-86.14, #111).

    One entry is a left and right **pair** of wing tanks, or one body tank. A dry bay
    is the gap between two tanks. Which fuel is in it is the weight rows' to say
    (``MassItem.tank``); how it lies in the tank is :mod:`sloads.fuel_tanks`.

    A wing tank runs from ``inboard_y_in`` to ``outboard_y_in`` (butt lines, in) and
    from ``front_chord_frac`` to ``rear_chord_frac`` of the local chord. A body tank
    runs from ``forward_x_in`` to ``aft_x_in`` (fuselage stations, in). The other
    member's fields are not read.
    """

    name: str
    #: The member that carries the tank: the wing or the fuselage.
    carrier: MassComponent = MassComponent.WING
    inboard_y_in: float = 0.0
    outboard_y_in: float = 0.0
    front_chord_frac: float = 0.0
    rear_chord_frac: float = 0.0
    forward_x_in: float = 0.0
    aft_x_in: float = 0.0
    #: The fuel weight the tank holds (lb), both sides together. 0: not entered, so the
    #: rows are not checked against it, and validation says so.
    capacity_lb: float = 0.0
    #: The ends are an estimate, not taken from the airplane's own data. Every result
    #: that reads the tank says so.
    extents_assumed: bool = False


@dataclass
class GeometryInput:
    """The single geometry source of truth (Step G1): parametric layout, the
    WINGGEOM lifting-surface planforms, and the fuselage outline.

    Unifies what used to be two slices -- ``Project.configuration`` (the
    parametric ``LayoutInput``) and ``Project.geometry`` (the surface planforms)
    -- into one, so geometry is owned and edited on exactly one page and every
    downstream page reads it read-only.

    ``surfaces`` is the ordered list of lifting surfaces to evaluate (wing first
    by convention, since wing ``XLEMAC``/``MAC`` seed WTENV and STRSPEED); the
    oracle-locked calc (AIRLOADS, WINGINER, NETLOADS, ...) reads it unchanged via
    :meth:`by_name`/``surfaces``. ``parametric`` is the parametric fuselage/wing/
    tail/gear geometry the Geometry page edits and then *seeds* into ``surfaces``
    (WINGGEOM polylines) and downstream (WTENV/STRSPEED ``XLEMAC``/``MAC``).
    ``fuselage`` is the body outline (station-area table) for the three-view and
    the G4 moment estimator. ``empennage`` (Step G6) is the single-source horizontal-
    /vertical-tail + elevator/rudder geometry the three-view draws and the rational
    tail-load analysis consumes (``Project.tail_loads``/``.vtail_loads`` proxy to it).
    """
    surfaces: List[SurfaceInput] = field(default_factory=list)
    parametric: Optional["LayoutInput"] = None
    fuselage: Optional[FuselageOutline] = None
    empennage: Optional["EmpennageInput"] = None
    landing_gear: Optional["LandingGearGeometry"] = None
    #: The fuel tanks (design note 86 D-86.14). A project with none carries its fuel
    #: as points.
    tanks: List[FuelTank] = field(default_factory=list)

    def by_name(self, name: str) -> Optional[SurfaceInput]:
        for s in self.surfaces:
            if same_name(s.name, name):
                return s
        return None


# --------------------------------------------------------------------------- #
# Spanwise airloads (TAU + AIRLOADS, Schrenk) -- the Project.aero slice
# --------------------------------------------------------------------------- #
@dataclass
class FlapsDownSectionInput:
    """The wing's section data with the flaps in the landing position (design note
    89 D-89.1, #491): AIRLOADS' own three spanwise tables, entered a second time
    for the landing run (Ref 1 pp. 49, 51; Appendix A pp. 171-179).

    Each is ``(butt line Y, value)`` ordered inboard -> outboard, over the whole
    semi-span: the deflected section's values over the flap, the clean section's
    outside it. A flap end is a step, entered as the same butt line twice, first
    with the inboard value (Ref 1 p. 51). All three are needed: a blank one is
    refused by name where the flaps-down wing load is asked for, never taken from
    the clean tables. The section slope, planform and TAU stay the clean wing's,
    the slope being the same at any flap angle (Ref 1 p. 49).
    """
    twist: List[XYPoint] = field(default_factory=list)          # (Y, zero-lift angle deg), flaps down
    profile_drag: List[XYPoint] = field(default_factory=list)   # (Y, CDO), flaps down
    section_cm: List[XYPoint] = field(default_factory=list)     # (Y, CM about 25 % chord), flaps down


@dataclass
class AeroSurfaceInput:
    """Per-surface aerodynamic inputs AIRLOADS needs on top of the WINGGEOM planform.

    AIRLOADS reads the planform (chord polylines, strip count) from the matching
    ``Project.geometry`` surface of the same ``name``; this slice carries the
    aero data that geometry does not: the section lift-curve slope ``mo``, the
    spanwise zero-lift (twist) angles that drive the basic distribution, the
    TAU lift-curve-slope correction (or the taper/tip ratios to compute it), and
    the wing ``CL`` the combined distribution is evaluated at (Reference 1 Ch 7).

    ``twist`` is a list of ``(butt line Y, zero-lift angle deg)`` points ordered
    inboard -> outboard (the "selected wing stations and their angles" of the
    original program); the section angle at each strip is linearly interpolated
    from it. Leave ``twist`` empty for an untwisted wing (basic distribution 0);
    the delivery then states it (``sloads.input_statements``, #538).
    ``tau`` overrides the computed value when given (else it is derived from
    ``taper_ratio``/``tip_ratio`` per TAU.BAS).
    """
    name: str = "wing"
    section_slope: float = 0.1075        # mo, section lift-curve slope, per degree
    taper_ratio: float = 0.0             # tip chord / centreline chord (for TAU)
    tip_ratio: float = 0.0               # rounded-tip width / semi-span (for TAU)
    tau: Optional[float] = None          # override; else computed from taper/tip ratio
    twist: List[XYPoint] = field(default_factory=list)  # (Y, zero-lift angle deg), inboard->outboard
    target_cl: float = 1.0               # wing CL the combined distribution is evaluated at
    # Section coefficient tables for the air-load distribution (AIRLOADS load
    # option, Step C3). ``profile_drag`` is the section profile-drag coefficient
    # CDO at selected butt lines (AIRLOADS.BAS line 2770; the induced drag is
    # computed from the lift distribution and added). ``section_cm`` is the
    # section pitching-moment coefficient at selected butt lines (line 2960). Both
    # are ``(Y, coeff)`` points inboard->outboard, linearly interpolated; leave
    # empty for the C1 span-load-only path.
    profile_drag: List[XYPoint] = field(default_factory=list)   # (Y, CDO)
    section_cm: List[XYPoint] = field(default_factory=list)      # (Y, CM)
    # Swept / high-Mach branch (AIRLOAD4.BAS, Step C7). ``sweep_deg`` is the 25%-
    # chord sweepback (deg; negative = sweptforward) and ``design_mach`` the Mach
    # at which airloads are wanted. AIRLOAD4's sweep redistribution of the additive
    # Schrenk distribution is auto-selected when ``|sweep_deg| > 15`` or
    # ``design_mach > 0.4`` (Ref 1 Ch 12); both default to 0 (the low-speed
    # AIRLOADS path, unchanged).
    sweep_deg: float = 0.0
    design_mach: float = 0.0
    # The same tables with the flaps in the landing position (design note 89
    # D-89.1); ``None`` = no flaps-down wing load. Chosen by the V-n point's
    # configuration through ``airloads.aero_at_point``, the one reader.
    flaps_down: Optional[FlapsDownSectionInput] = None


@dataclass
class AeroInput:
    """The aerodynamic-input database read by AIRLOADS (one entry per surface)."""
    surfaces: List[AeroSurfaceInput] = field(default_factory=list)

    def by_name(self, name: str) -> Optional[AeroSurfaceInput]:
        for s in self.surfaces:
            if same_name(s.name, name):
                return s
        return None


# --------------------------------------------------------------------------- #
# Structural design speeds & maneuver load factors (STRSPEED) -- Project.speeds
# --------------------------------------------------------------------------- #
@dataclass
class MachLimitInput:
    """Inputs for MACHLIM (the Mach-limit lines on the flight-limits diagram).

    MACHLIM tabulates the Mach-limited equivalent airspeeds from the shoulder
    altitude up to the max operating altitude in ``increment_ft`` steps
    (Reference 1 Ch 6).

    **MC/MD are not inputs** (F25-2, schema v40). They are derived from the
    design speeds by :func:`sloads.modules.structural_speeds.design_speed_values`
    and passed to :func:`sloads.modules.mach_limit.mach_limit_lines` explicitly.
    They used to be stored here *and* silently recomputed by the Streamlit page,
    so the CLI and the GUI produced different MNE for the same project; the
    v39 migration hop drops the stale stored values.

    **The shoulder altitude is not stored here either** (#52, schema v55). It
    lives once, on ``StructuralSpeedsInput.shoulder_altitude_ft``, and reaches
    :func:`mach_limit_lines` as an argument beside MC/MD: a second persisted
    copy let the Mach-limit table start at one altitude while MC/MD were derived
    at another, with nothing reconciling the two. The v54 hop folds the copy in.
    """
    max_operating_altitude_ft: float = 0.0
    increment_ft: float = 1000.0


def same_name(a: str, b: str) -> bool:
    """Whether two selector names pick the same thing: case and edge spaces are
    not identity. ``Wing`` and ``wing`` are one surface (review 2026-08-22 PB-9
    -- a fresh surface named ``Wing`` blocked eight pages); every ``by_name``
    and every uniqueness check reads this one rule."""
    return a.strip().casefold() == b.strip().casefold()


#: FAR 23 certification category codes (STRSPEED, UG Table 7.1) -> what they
#: mean. ``C`` is sloads' concept mode (decision D-1). The one table the
#: widgets offer and :func:`normalise_code` checks against: typed free text
#: ("Utility", "u") used to fall through every ``== "U"`` to Normal's 3.8
#: (review 2026-08-22 PB-8).
CATEGORIES: Dict[str, str] = {
    "N": "Normal / commuter",
    "U": "Utility",
    "A": "Acrobatic",
    "C": "Concept (no 23.337 cap; chosen load factors verbatim)",
}

#: LGFACTOR strut types -> the energy efficiency they select (landing.py).
STRUT_TYPES: Dict[str, str] = {
    "O": "Oleo (0.75 strut efficiency)",
    "S": "Spring (0.50 strut efficiency)",
}

#: Horizontal-stabiliser types (design note 73 D-73.4, #404; sconfig's
#: ``aero.stabiliser``) -> what carries the trim in the feasibility check.
STABILISER_TYPES: Dict[str, str] = {
    "F": "Fixed stabiliser, elevator trims",
    "A": "Adjustable stabiliser trims, elevator kept for the manoeuvre",
    "M": "All-moving stabiliser, no elevator",
}

#: ``AeroCoefficientsInput.power_cases`` -- the power states the flight cases
#: are delivered in (design note 21 P-18, #226; owner :mod:`sloads.power`).
POWER_CASE_CHOICES: Dict[str, str] = {
    "off": "Power off only -- zero thrust, the oracle's cases",
    "off_and_on": "Power off and on -- zero and maximum continuous thrust, 25.321(b)",
}


#: ``WeightInput.inertia_basis`` -- where the loads analysis takes the airplane's pitch
#: and yaw inertia (design note 86 D-86.9, #487; owner :mod:`sloads.airplane_inertia`).
INERTIA_BASIS_CHOICES: Dict[str, str] = {
    "distributed": "Distributed mass model -- each payload case's own inertia",
    "rod_estimate": "Rod estimate -- the original program's, or an entered yaw inertia",
}


#: Host surfaces a :class:`TabSpec` can sit on (#98, C210-46) -> the component
#: its case is filed under is ``modules/tab.py``'s ``_TAB_COMPONENT``, guarded to
#: match this tuple. Stored lowercase (``__post_init__`` normalises case); an
#: unknown surface is refused by :func:`require_surface`, never silently filed
#: under a default component.
TAB_SURFACES: Tuple[str, ...] = ("wing", "htail", "vtail")

#: Surfaces a :class:`TailMassInput` row can describe (#98). Same contract as
#: :data:`TAB_SURFACES`: lowercase storage, unknown names refused by name --
#: before this an unmatched row was silently inert and the surface kept its
#: derived weight with nothing said.
TAIL_SURFACES: Tuple[str, ...] = ("htail", "vtail")


def require_surface(value: str, choices: Sequence[str], what: str) -> str:
    """``value`` as its canonical lowercase surface name, or a ``ValueError``
    naming the choices.

    The surface-name sibling of :func:`normalise_code` (#98): case and edge
    spaces are forgiven, anything else is refused rather than read as a
    default -- a tab or tail-mass row on an unknown surface is a misrouted
    load case, not a normal one.
    """
    name = value.strip().lower()
    if name not in choices:
        raise ValueError(f"{what} {value!r} is not one of " + ", ".join(choices))
    return name


def normalise_code(value: str, codes: Mapping[str, str], what: str) -> str:
    """``value`` as its canonical code, or a ``ValueError`` naming the choices.

    Case and edge spaces are forgiven (``"u"`` is Utility); anything else is
    refused rather than read as the default -- a coded field with no match is
    a wrong airplane, not a normal one.
    """
    code = value.strip().upper()
    if code not in codes:
        choices = ", ".join(f"{k} = {v}" for k, v in codes.items())
        raise ValueError(f"{what} {value!r} is not one of {choices}")
    return code


@dataclass
class StructuralSpeedsInput:
    """Inputs for STRSPEED (design speeds & limit maneuver load factors).

    Speeds are knots equivalent airspeed (KEAS). ``category`` is "N" (normal/
    commuter), "U" (utility), "A" (acrobatic) or "C" (concept). The FAR23 categories
    apply the 23.337 limit-maneuver-load-factor cap; **concept ("C")** bypasses that
    GA-only cap for >12,500 lb configurations and so *requires* an explicit
    ``chosen_n`` and ``chosen_nneg`` (used verbatim, with no FAR floor). ``weight_lb``
    and the wing area drive the load factor and minimum cruise speed; the wing area
    is read from the ``Project.geometry`` wing surface when present (else
    ``wing_area_sqft``). Each ``chosen_*`` speed is verified against (and raised to)
    its FAR minimum; leave one ``None`` to take the computed minimum directly (in
    concept mode the speed minimums are out-of-band advisories).

    ``vd_basis`` selects which of 25.335(b)'s two disjunctive routes sets VD (see
    the field comments below); it defaults to the speed-ratio route, so an
    existing project's numbers are unchanged by F25-2.
    """
    category: str = "N"                        # a CATEGORIES code; normalised in __post_init__
    weight_lb: float = 0.0
    occupants: Optional[int] = None            # total souls on board; the FAR 23 seat-limit
                                               # check counts passenger seats = occupants - crew.
                                               # None -> seeded from Project.weight.seats by
                                               # sloads.applicability.effective_occupants
    wing_area_sqft: Optional[float] = None     # else read from geometry wing
    vh_kt: float = 0.0                          # max speed at sea level (KEAS)
    # Stall speeds VS/VSF are DERIVED from the maximum lift coefficients that live
    # on Project.aero_coeffs (clmax_clean/clmax_flap): VS = sqrt(295*(W/S)/CLmax)
    # at the design weight (User's Guide p7-5). CLmax is entered once, on the
    # Aerodynamic Data page; STRSPEED reads it (M1-1b). No stall-speed scalar here.
    shoulder_altitude_ft: float = 0.0           # for the MC/MD Mach numbers AND the
                                                # MACHLIM table's first row (single
                                                # home since v55, #52)
    wing_surface: str = "wing"
    chosen_vc: Optional[float] = None
    chosen_vd: Optional[float] = None
    chosen_va: Optional[float] = None
    chosen_vf: Optional[float] = None
    chosen_n: Optional[float] = None            # chosen positive maneuver load factor
    chosen_nneg: Optional[float] = None         # chosen negative maneuver load factor
    mach_limit: Optional[MachLimitInput] = None  # MACHLIM inputs (Project.speeds.mach_limit)
    # --- Dive-speed basis (F25-2, 14 CFR 25.335(b) / 23.335(b)(4)) -------------
    # 25.335(b) offers two routes disjunctively: the speed ratio VC/MC <= 0.8*VD/MD
    # (i.e. VD >= 1.25*VC -- the default, and all this suite implemented before
    # F25-2) OR a minimum Mach margin between MC and MD. ``vd_basis`` picks one.
    # The margin route is concept-category-"C"-only (decision D-1) and needs a
    # non-zero shoulder altitude and a chosen_vd; ``mach_margin_min`` defaults to
    # 0.07 M and may not be declared below 0.05 M, with 0.05-0.07 requiring a
    # written rational-analysis basis (25.335(b)(2)). Policy owner:
    # sloads.modules.structural_speeds.resolve_mach_margin. Regulation text:
    # reference/14CFR_25_335_design_airspeeds.md, 14CFR_MC_MD_speed_margin.md.
    vd_basis: VdBasis = VdBasis.SPEED_RATIO
    mach_margin_min: Optional[float] = None     # None -> MACH_MARGIN_DEFAULT (0.07)
    mach_margin_basis: Optional[str] = None     # rational-analysis / HSPF justification
    # Rough-air design speed VB (25.335(d)). INPUT ONLY -- F25-2 checks the
    # 25.335(a) ordering against VC; the full VC >= VB + 1.32*U_ref margin needs
    # the 25.341 U_ref schedule and is deferred to F25-1.
    vb_kt: Optional[float] = None               # ordering check against VC only
    # --- Operational-limitation targets (M2-10, Subpart G) --------------------
    # Optional *advisory* placard targets. They never change the design speeds or
    # any load (display/validation only); on Apply the ladder is inverted into the
    # required design minima and an infeasible target warns concretely (here and on
    # the dashboard via validation.py). ``no_yellow_arc`` marks a turbine / 23.335
    # (b)(4) airplane (no VNE yellow arc; VMO/MMO govern). See
    # reference/14CFR_operating_limitations.md (23.1505/23.1511; Ref 1 p47).
    no_yellow_arc: bool = False                 # turbine / 23.335(b)(4): use VMO/MMO
    target_vne: Optional[float] = None          # desired never-exceed VNE (KEAS)
    target_vno: Optional[float] = None          # desired max structural cruise VNO (KEAS)
    target_vmo: Optional[float] = None          # desired max operating VMO (KEAS, turbine)
    target_mmo: Optional[float] = None          # desired max operating MMO (Mach, turbine)
    target_vfe: Optional[float] = None          # desired flap extended VFE (KEAS)

    def __post_init__(self) -> None:
        # Case and edge spaces are not a category: ``"u"`` is Utility. An
        # unknown code is left for the consumer to refuse by name
        # (``normalise_code``) rather than refusing the whole file here.
        self.category = self.category.strip().upper()


# --------------------------------------------------------------------------- #
# Flight envelope & balancing tail loads (FLTLOADS) -- Project.flight_loads
# --------------------------------------------------------------------------- #
@dataclass
class AeroCoeffSet:
    """One configuration's airplane-less-tail aerodynamic coefficients.

    These are the polynomial fits FLTLOADS balances against (FLTLOADS.BAS lines
    150-220): lift ``CL = C0 + C1*a + C2*a^2 + C3*a^3 + C4*a^4`` in angle of
    attack ``a`` (deg); drag ``CD = D0 + D1*CL + ... + D4*CL^4`` in ``CL``;
    pitching moment ``CM = M0 + M1*a + ... + M4*a^4`` in ``a``. They are produced
    by the Ch 7 aerodynamic-coefficients program (airplane less tail) and entered
    here as input (AIRLOADS, Step C1, does not yet emit them). ``stall_cl`` /
    ``neg_stall_cl`` are the positive/negative section-stall limits at the
    reference Mach. ``flaps_down`` selects the flaps-extended tail CP ``XTF`` over
    the flaps-up ``XTC`` (cruise = up; landing = down).
    """
    name: str                                   # "CRUISE" | "LANDING" | "ENROUTE"
    lift: Tuple[float, float, float, float, float]    # C0..C4 (CL vs alpha deg)
    drag: Tuple[float, float, float, float, float]    # D0..D4 (CD vs CL)
    moment: Tuple[float, float, float, float, float]  # M0..M4 (CM vs alpha deg)
    # stall_cl/neg_stall_cl are DERIVED read-throughs of the parent
    # AeroCoefficientsInput's clmax_clean/clmax_clean_neg (cruise) or clmax_flap
    # (flaps_down); AeroCoefficientsInput.__post_init__ keeps them consistent.
    # FLTLOADS reads these; they are not authored per-config (M1-1b single-source).
    stall_cl: float = 0.0
    neg_stall_cl: float = 0.0
    flaps_down: bool = False


@dataclass
class FuselageMomentInput:
    """Munk slender-body fuselage pitching-moment increment (Step G4).

    An off-by-default augmentation of the airplane-less-tail moment slope: when
    ``enabled`` the FLTLOADS balance adds ``d_cm_dalpha`` (per degree) to every
    configuration's ``M1`` (dCm/dalpha), so a concept airplane built from a
    planform can pick up its fuselage pitching moment from the G1 outline instead
    of the user hand-folding it into the input coefficients. ``d_cm_dalpha`` is
    the Munk estimate (``sloads.fuselage_moment.estimate``) and is overridable.

    Default ``enabled=False`` / ``0.0`` contributes nothing, so the Appendix A/B
    oracles (whose coefficients already include the fuselage) are untouched.
    """
    enabled: bool = False
    d_cm_dalpha: float = 0.0    # per degree; added to the airplane-less-tail M1


@dataclass
class LateralBodyAeroInput:
    """Lumped wing-body lateral aero in sideslip -- ``Cy_beta`` / ``Cn_beta`` (L-7).

    Off-by-default (design note 19, decision L-7.3): when ``enabled`` the
    balanced lateral cases (23.441 / 23.443) carry the wing-body side force and
    yawing moment in sideslip beside the fin's load (``balance``,
    ``source="body-aero"``), which raises ``|n_y|`` and lowers the yaw
    acceleration -- a load-increasing change on one degree of freedom and a
    load-decreasing one on the other, hence a user's decision rather than a
    silent default. Default ``False`` contributes nothing, so every existing
    deck is bit-for-bit unchanged (gate G8).

    ``cy_beta`` / ``cn_beta`` are **per degree of sideslip**, in the suite's
    sign convention (``CONVENTIONS.md`` §1: ``+fy`` starboard, ``+mz`` nose to
    port -- so a destabilizing body ``cn_beta`` is *positive*), ``cn_beta``
    about the wing 25 %-MAC station ``xw``. ``None`` means **compute** it per
    case from the G1 fuselage outline by DATCOM 5.2.1.1 / 5.2.3.1
    (:mod:`sloads.lateral_body_aero`; the yaw term's ``K_Rl`` is a function of
    the case's Reynolds number, which is why the computed default is per case
    and not one stored number); a value overrides the computed one for every
    case, exactly as ``FuselageMomentInput.d_cm_dalpha`` overrides the Munk
    estimate. Same shape, same "computed default, overridable" contract.
    """
    enabled: bool = False
    cy_beta: Optional[float] = None    # per degree; None -> DATCOM 5.2.1.1
    cn_beta: Optional[float] = None    # per degree about xw; None -> DATCOM 5.2.3.1


@dataclass
class AeroCoefficientsInput:
    """Airplane-less-tail aerodynamic coefficient sets -- ``Project.aero_coeffs``.

    The single owner of the Ch 7 aero-coefficients program's output (cruise and,
    optionally, flaps-down): the Airplane-section **Aero Coefficients** page
    writes this slice; ``flight_envelope`` (FLTLOADS) reads it read-only rather
    than asking for coefficients itself (Phase D, Step D4.1). ``cruise`` is the
    flaps-up set balanced at every altitude in ``FlightLoadsInput.altitudes_ft``;
    ``flaps_down`` (when present) is balanced at sea level only per FLTLOADS.BAS
    line 3000 -- see ``flight_envelope.build_envelope``. ``fuselage_moment`` is
    the optional off-by-default Munk fuselage dCm/dalpha increment (Step G4),
    added to both configs' ``M1`` when enabled; ``lateral_body_aero`` (v54, L-7)
    is its lateral sibling -- the off-by-default wing-body ``Cy_beta`` /
    ``Cn_beta`` in sideslip the balanced lateral cases apply beside the fin.
    """
    cruise: Optional[AeroCoeffSet] = None
    flaps_down: Optional[AeroCoeffSet] = None
    fuselage_moment: Optional[FuselageMomentInput] = None
    lateral_body_aero: Optional[LateralBodyAeroInput] = None   # v54, L-7
    # Maximum lift coefficients -- the single authored source for stall (M1-1b).
    # clmax_clean/clmax_clean_neg = clean (cruise) positive/negative CLmax;
    # clmax_flap = flaps-down positive CLmax. STRSPEED/flap/one_engine_out derive
    # VS/VSF from these; FLTLOADS reads the mirrored per-config stall_cl. Kept
    # decoupled from the polynomial sets so an airplane with stall data but no
    # balance polynomials (e.g. a GA single with no flaps-down set) still carries
    # its CLmax. __post_init__ keeps clmax_* and the config stall_cl consistent.
    clmax_clean: float = 0.0
    clmax_clean_neg: float = 0.0
    clmax_flap: float = 0.0
    #: Which power states the flight cases are delivered in (design note 21
    #: P-18, #226): ``"off"`` (default) -- zero thrust, the oracle's output;
    #: ``"off_and_on"`` -- each flaps-up V-n point also gets its power-on twin
    #: at the P-14 rating. Owner: :mod:`sloads.power`.
    power_cases: str = "off"

    def __post_init__(self) -> None:
        self.normalize()

    def normalize(self) -> bool:
        """Fill whichever stall representation is missing; ``True`` if it wrote.

        The single owner of the M1-1b fill, called from **both** paths that can
        produce a live slice (#81, C210-23): ``__post_init__`` for a slice built
        in one go (every file load, and the retired front-end's Apply, which
        rebuilt the whole slice), and :mod:`sloads.derived` for a slice assembled
        field by field -- which is how the GUI builds one. It creates the
        coefficient sets blank and assigns the CLmax trio afterwards, so the
        fill never ran, the live sets kept ``stall_cl = 0.0``, and Flight
        Envelope and SELECT died on ``float division by zero`` in the stall
        speed until the project was saved and reloaded. Same shape as the
        C210-4 lesson: an invariant enforced in one code path and bypassed by
        another.

        Idempotent by value and fill-if-missing in both directions, so a render
        pass may call it without dirtying the project and an authored value is
        never overwritten.
        """
        before = (self.clmax_clean, self.clmax_clean_neg, self.clmax_flap,
                  None if self.cruise is None else (self.cruise.stall_cl,
                                                    self.cruise.neg_stall_cl),
                  None if self.flaps_down is None else (self.flaps_down.stall_cl,
                                                        self.flaps_down.neg_stall_cl))
        # Keep the two stall representations consistent without ever overwriting an
        # explicitly-authored value (fill-if-missing, both directions). The top-level
        # clmax_* feed the *stall speed* VS/VSF (STRSPEED); the per-config stall_cl is
        # the FLTLOADS balance clamp. They usually coincide, but the manual enters
        # them independently and they can differ slightly (e.g. Appendix A ga6:
        # clmax_clean 1.4068 from the printed VS vs FLTLOADS stall_cl 1.41 -- the 0.9
        # stall-margin factor). So each is preserved when set; a missing one is filled
        # from the other so a project needs only provide whichever it has.
        if not self.clmax_clean and self.cruise is not None and self.cruise.stall_cl:
            self.clmax_clean = self.cruise.stall_cl
            self.clmax_clean_neg = self.cruise.neg_stall_cl
        if not self.clmax_flap and self.flaps_down is not None and self.flaps_down.stall_cl:
            self.clmax_flap = self.flaps_down.stall_cl
        if self.cruise is not None and not self.cruise.stall_cl and self.clmax_clean:
            self.cruise.stall_cl = self.clmax_clean
            self.cruise.neg_stall_cl = self.clmax_clean_neg
        if self.flaps_down is not None and not self.flaps_down.stall_cl and self.clmax_flap:
            self.flaps_down.stall_cl = self.clmax_flap
        # NOTE (#81): ``flaps_down.neg_stall_cl`` is filled in *neither* direction,
        # because there is no ``clmax_flap_neg`` for it to fill from and the clean
        # negative CLmax is not it (Appendix A's landing set prints -0.41 against a
        # clean -0.59). It is authored-only until that field exists; a flaps-down
        # set that leaves it 0 silently clamps the negative side of the flap
        # envelope at CL=0, which ``validation`` warns about rather than guessing.
        after = (self.clmax_clean, self.clmax_clean_neg, self.clmax_flap,
                 None if self.cruise is None else (self.cruise.stall_cl,
                                                   self.cruise.neg_stall_cl),
                 None if self.flaps_down is None else (self.flaps_down.stall_cl,
                                                       self.flaps_down.neg_stall_cl))
        return before != after


@dataclass
class LoadingDefinition:
    """Which useful load is aboard for one weight/CG case (decision **D-25**).

    A ``CgCase`` states a weight and a CG -- a corner of the weight/CG envelope,
    which is the real engineering input on a reference airplane. It does **not**
    say *what loading produces it*, and on 5 of 6 shipped fixtures no combination
    of the item data base reaches the entered point within a credible ballast
    fraction, so those cases produce no mass model and no balanced case at all.
    D-25 (user, 2026-08-15): the corner points stand and the **loading becomes an
    explicit input**, because the loading is the derived quantity of the two.

    The database stays the mass SSOT (plan 11 B1) -- nothing here duplicates a
    weight:

    * ``aboard`` names the **discretionary** rows of ``weight.items`` that are
      carried. ``EMPTY`` and ``MINIMUM`` rows are *implicitly* aboard: a loading
      is a statement about the useful load, and neither the empty weight nor the
      minimum-flight-weight rows (the crew; the Appendix A airplane's half-hour
      fuel, design note 75 D-75.8) are optional. Naming one
      is rejected as an entry error, on the reasoning that made G-3c reject an
      empty ``analyses`` set.
    * ``fractions`` scales a row to a partial value, keyed by item name, in
      ``(0, 1]``: a row tagged ``consumable`` (G-5) of any kind -- a part-full
      tank, named in ``aboard`` or implicitly aboard -- or, since #292, any
      discretionary row -- a part-filled hold, which is how a seeded case
      (design note 63 D-63.5) is clipped onto the envelope edge or the design
      weight. The station and inertias are unchanged, so the tank layout is
      preserved exactly as the derived burn-down preserves it. ``0`` is
      rejected: "not aboard" is said by omitting the name, not by a zero.
    * ``ballast`` is an explicit ballast row, entered when the loading needs one.
      Its waterline is **required, not defaulted** -- ``zcg`` is checked against
      it. Where the data base already carries a ballast row (``ga6_normal`` has
      one), name it in ``aboard`` instead.

    The loading is **authoritative** (D-25a): the case's ``weight_lb``/``xcg``/
    ``zcg`` become a checked echo of what this produces, not a target the loading
    is bent to hit. See ``docs/25_notes/25_d25_cgcase_loading_note.md``.
    """
    aboard: List[str] = field(default_factory=list)
    fractions: Dict[str, float] = field(default_factory=dict)
    ballast: Optional[MassItem] = None


@dataclass
class CgCase:
    """One weight / centre-of-gravity case balanced over the flight envelope.

    The four corners of the WTENV weight-cg envelope (FLTLOADS.BAS prompts for
    four per configuration). ``xcg``/``zcg`` are the fuselage station and waterline
    of the CG (inches). Entered explicitly for now; a later step seeds these from
    ``Project.weight.envelope``.

    **Since step 10 piece 2 this list is the only one** (decision G-3): the case
    states which analyses it is run for, instead of being copied into a
    per-analysis list. ``analyses`` is a *set* so one case may feed several
    (``{FLIGHT, GROUND}``) rather than being entered twice under two names and
    drifting apart; an empty set is rejected by validation, because a case that is
    run for nothing is an entry error, not a state (G-3c). The default
    ``{FLIGHT}`` is today's behaviour, so a directly-constructed test project is
    unchanged.

    ``role`` (G-3a) is how LANDLOAD is fed: it consumes the three ``GROUND`` cases
    that carry roles, **in role order**, retiring both the positional contract and
    the name matching against ``validation.LANDING_CG_NAMES``. A further
    ``GROUND``-tagged case without a role (a ramp loading, a second fuel state) is
    assembled and distributed but never fed to LANDLOAD, so the tag is free to
    grow while the oracle-locked module keeps its exact three-loading contract.
    A ``role`` on a case not tagged ``GROUND`` is rejected.

    ``loading`` (D-25) states the useful load behind the case explicitly. It is
    **optional**: ``None`` keeps the derived route --
    :func:`sloads.mass_distribution.derive_case_loadings` searches the
    discretionary subsets for a loading that reproduces the case -- so every
    pre-v50 file behaves bit-for-bit as it did.
    """
    name: str
    weight_lb: float
    xcg: float
    zcg: float
    analyses: Set[AnalysisKind] = field(
        default_factory=lambda: {AnalysisKind.FLIGHT})
    role: Optional[GroundCaseRole] = None
    loading: Optional[LoadingDefinition] = None


@dataclass
class FlightLoadsInput:
    """Inputs for FLTLOADS (the V-n flight envelope + balancing tail loads).

    Geometry scalars mirror FLTLOADS.BAS line 90: ``mac`` wing MAC (in);
    ``xtc``/``xtf`` the fuselage station of the horizontal-tail centre of pressure
    flaps-up (~5% tail MAC) / flaps-down (~25% tail MAC); ``xw``/``zw`` the
    fuselage station / waterline of 25% wing MAC; ``wing_area_sqft`` the wing area
    S (ft^2). ``mn`` is the Mach at which the aero coefficients were obtained
    (usually ~0.1; line 138). The design speeds (VA/VC/VD/VF), Mach limits
    (MC/MD) and the limit load factor come from ``Project.speeds`` (STRSPEED);
    the airplane-less-tail coefficient sets come from ``Project.aero_coeffs``
    (Step D4.1 -- previously carried here as ``configurations``). Each set is
    balanced over the ``FLIGHT``-tagged weight/CG cases -- read through
    :func:`sloads.cg_cases.flight_cases`, not stored here -- at every altitude in
    ``altitudes_ft``. ``cg_cases`` was removed from this slice by decision G-3b:
    it had been a derived copy of ``WeightInput.cg_cases`` since v19, and a
    second way to say the same thing is what that decision exists to remove.

    **The wing scalars are not held here** (note 33, DS-1). ``mac``,
    ``wing_area_sqft``, ``xw`` and ``zw`` were fields on this class, filled from
    ``Project.geometry`` on every run by ``sync_geometry_derived`` and never
    serialized -- an editable second opinion of numbers the planform owns. They
    are read where they are used, from
    :func:`sloads.derived_geometry.require_wing_reference` (or its tolerant
    sibling :func:`~sloads.derived_geometry.wing_reference` where the caller
    already degrades rather than refuses): ``mac``/``s_sqft``/``xw`` from the
    WINGGEOM wing surface (``xw = XLEMAC + 0.25*MAC``) and ``zw`` from the
    parametric wing reference plane
    (``root_waterline_z + Y_MAC*tan(dihedral)``).
    """
    xtc: float = 0.0
    xtf: float = 0.0
    mn: float = 0.1
    altitudes_ft: List[float] = field(default_factory=lambda: [0.0])

    def merged(self, *, xtc: float, xtf: float, mn: float,
               altitudes_ft: List[float]) -> "FlightLoadsInput":
        """One page-edit merged into this slice.

        Step D5 exposes ``altitudes_ft`` as a real, fully-editable list on the
        Flight Envelope page (multi-altitude V-n); the weight/CG cases left this
        slice entirely at G-3b and are read from ``WeightInput.cg_cases``, which
        the Weight/CG Grid page owns. The wing geometry (``mac``/``S``/``xw``/``zw``)
        is not on this slice at all since note 33 -- it is read from the planform
        where it is used -- so the only inputs this page owns are the tail-CP
        stations, the reference Mach and the altitude list, and this method now
        names every field there is.
        """
        return FlightLoadsInput(
            xtc=xtc, xtf=xtf, mn=mn, altitudes_ft=list(altitudes_ft),
        )


# --------------------------------------------------------------------------- #
# Wing inertia loads (WINGINER) -- the Project.wing_mass slice
# --------------------------------------------------------------------------- #
@dataclass
class WingCaseEntry:
    """One wing condition a project asks WINGINER/NETLOADS to run: a name
    (design note 92 D-92.7, v91).

    ``name`` is the label of a SELECT wing condition (``PHAA``, ``TORS``,
    ``ACRL``); the entered list is a filter on SELECT's slots (design note 63
    D-63.7). The load factors, CL, speed and V-n point of the case are the
    point's own and are not inputs: until v91 they could be typed here, and the
    wing files then ran at the typed values while the deck ran at the V-n point
    under one case id (#527). ``unbal_moment`` is an entered unbalanced rolling
    moment (lb-in) for an accelerated-roll case, blank to derive it (design note
    52 D-52.2). ``cg`` names the mass state, a FLIGHT weight/CG case (D-63.6).
    """
    name: str                              # a SELECT wing condition: "PHAA" / "ACRL" / "TORS" / ...
    unbal_moment: Optional[float] = None   # blank = derived on ACRL (D-52.2, v69)
    cg: Optional[str] = None               # mass state: a FLIGHT CG case name (D-63.6)


@dataclass
class WingLoadCase:
    """One wing condition as the program resolves it (WINGINER.BAS 1660-1710).

    **Not an input since v91** (design note 92 D-92.7): a project enters a
    :class:`WingCaseEntry`, and ``wing_inertia.resolve_wing_cases`` builds this
    from the entry and SELECT's V-n point. The wing functions take it directly,
    which is how the Appendix A gates feed the manual's typed factors.

    ``case`` references a :class:`VnPoint` in ``Project.envelope.vn``; ``nz``/``nx``
    (= ``-DX/W`` inertia drag factor) and the air-load ``cl``/``v_eas_kt`` default
    from that point when not given explicitly. ``unbal_moment`` is the unbalanced
    rolling moment (in-lb) for an accelerated-roll case (FAR 23.349). **Blank
    (``None``, v69) is derived** on an ``ACRL`` case -- ``-(1 - p/100)`` of
    condition A's root air bending (design note 52, D-52.2,
    :func:`sloads.modules.rolling.complete_rolling_case`) -- and zero on every
    other; a stated couple always wins. On ``ACRL`` a blank ``cl``/``v_eas_kt``
    is condition A's, not the AC ROLL point's averaged lift (D-52.10).

    ``cg`` (design note 63, D-63.6, v67) names the **mass state** the case's
    inertia is built from: a FLIGHT weight/CG case whose loading (entered, D-25,
    or searched) supplies WINGINER's panel and point masses. Resolution, owned
    by :func:`sloads.modules.wing_inertia.resolve_mass_case`: an explicit
    ``cg`` wins; else the referenced V-n point's own CG case; else the CG case
    of SELECT's condition of the same label; else the item database with every
    row aboard, stated in-band. Before v67 the case weight reached the label and
    nothing else -- the same project-wide list was distributed at every case.
    """
    name: str
    case: Optional[int] = None
    nz: Optional[float] = None
    nx: Optional[float] = None
    unbal_moment: Optional[float] = None
    cl: Optional[float] = None
    v_eas_kt: Optional[float] = None
    cg: Optional[str] = None


@dataclass
class WingMassInput:
    """Inputs for WINGINER (the spanwise wing-mass *shape* + load cases).

    The outboard wing panel mass is modelled as an area density that tapers
    linearly from root to tip: WINGINER iterates the root density until the
    integrated panel mass equals the panel weight (WINGINER.BAS lines 690-880).
    ``tip_root_density_ratio`` (DR) is the tip/root area-density ratio;
    ``inboard_rib_y`` (RSTA) the butt line where the panel begins.
    ``cases`` is the set of critical conditions to combine (vertical + drag +
    rolling inertia). The planform is read from the matching ``Project.geometry``
    surface (``surface``).

    **This slice holds no mass** (design note 63, D-63.2, v67). The panel weight
    is **derived**: half the ``WING``-carried ``PANEL`` parts of the item
    database (:func:`sloads.mass_distribution.panel_weight`), the fuselage
    precedent of note 50 applied to the wing; ``panel_weight_override_lb`` is
    the OV-1 override, ``None`` = derive. The concentrated masses are the
    ``POINT``-carriage WING rows of the case's own loading
    (:class:`~sloads.models.enums.WingCarriage`), so WINGINER, NETLOADS and the
    balanced deck read one mass model per case and no second list can disagree
    with it. The v67 hop dropped ``concentrated[]`` where the wing tie closed
    (every shipped fixture) and converted it to per-side POINT rows where it
    did not; ``panel_weight_lb`` became the override, written only where the
    derived value differed.

    **The wing plane is not held here** (note 33, DS-1). ``wrp_waterline`` and
    ``dihedral_deg`` were fields on this class, filled from the parametric wing by
    ``sync_geometry_derived`` and never serialized — a second, editable opinion of
    a number this class does not own. They are now resolved where they are used,
    by :func:`sloads.derived_geometry.wing_plane`, and passed to
    :func:`sloads.modules.wing_inertia.inertia_units` /
    :func:`sloads.modules.airloads.air_load_distribution` as arguments. A project
    with no parametric wing degrades to the centreline plane ``(0.0, 0.0)``,
    which is what the removed fields defaulted to.
    """
    tip_root_density_ratio: float = 1.0
    inboard_rib_y: float = 0.0
    surface: str = "wing"
    #: OV-1 override of the derived per-side panel weight (lb); ``None`` derives
    #: from the item database. Written by the v67 hop only where the entered
    #: ``panel_weight_lb`` differed from the derived value.
    panel_weight_override_lb: Optional[float] = None
    cases: List[WingCaseEntry] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Fuselage mass distribution (SELECT / fuselage net loads) -- Project.fuselage_mass
# --------------------------------------------------------------------------- #
@dataclass
class FuselageStation:
    """One longitudinal fuselage reference station for the net-load integration.

    ``x`` is the fuselage station (in); ``weight_lb`` the lumped mass carried at
    that station (structure + fixed equipment + the payload apportioned to the
    body). The body inertia distribution for the fuselage net loads is built from
    these stations.

    ``y``/``z`` are the butt line and waterline the lumped mass acts at (in, v62).
    They are **where the mass is**, which is a different quantity from
    ``FuselageMassInput.ref_waterline``, **where the beam runs** -- a station's
    mass can sit well above or below the structural axis carrying it, and on
    ``ga6_normal`` the body mass spans waterline 52 to 105 about a beam entered at
    55. Ch 15's solve is a symmetric-flight vertical beam, so neither coordinate
    enters its shear or bending -- only ``x`` does -- but they place the mass in
    the exported model, they are what a side view of the body is drawn from, and
    they are what a later analysis carrying a longitudinal load would take its
    moment arm from.

    ``0.0`` on both means *not entered*, and the resolver
    (:func:`sloads.mass_distribution.derived_fuselage_stations`) supplies the
    weight-weighted centroid of the item-database masses lumped into that
    station -- note 36's OV-1 contract, blank derives and typed overrides. A
    station table marked ``stations_are_override`` is taken exactly as typed,
    zeros included, because an override that was silently filled in from
    elsewhere would not be one.
    """
    x: float
    weight_lb: float = 0.0
    y: float = 0.0
    z: float = 0.0


@dataclass
class FuselageMassInput:
    """Inputs for the fuselage net-load distribution (SELECT / Ref 1 Ch 15).

    The fuselage longitudinal mass distribution (``stations``, nose-to-tail) carried
    along the body axis at waterline ``ref_waterline``. The applied external loads
    (balancing tail load, wing reaction, gear) are taken from ``Project.envelope``
    and ``Project.configuration``/``geometry`` at integration time, not stored here.
    A modern default (lumped per-station masses) with no manual precedent, fully
    user-overridable -- mirrors the C3 ``WingMassInput`` modelling note (a documented
    default that the user can override).

    **Since step B1 the station table is derived, not entered, by default.**
    :func:`sloads.mass_distribution.fuselage_beam_stations` builds it from the
    itemized ``weight.items`` data base -- the mass SSOT (plan 11 decision B-2) --
    so the beam cannot silently carry less mass than the airplane weighs; the
    shipped fixtures were short by 430 to 16,200 lb before this. ``stations``
    survives as an **explicit** override, taken only when
    ``stations_are_override`` is set, and
    :func:`sloads.mass_distribution.fuselage_reconciliation` reports the
    difference either way. A stale table therefore cannot outrank the SSOT by
    accident, and a deliberate one still can.
    """
    stations: List[FuselageStation] = field(default_factory=list)
    # ``ref_waterline`` moved to ``geometry.fuselage.beam_waterline_z`` at v80
    # (design note 71 D-71.7).
    stations_are_override: bool = False


# --------------------------------------------------------------------------- #
# Critical-load selection inputs (SELECT) -- Project.select_input
# --------------------------------------------------------------------------- #
@dataclass
class SelectInput:
    """Inputs for SELECT's critical-load search (Ch 9) beyond the V-n matrix.

    The wing steady-roll torsion condition (FAR 23.349(b)) scores the aileron-
    induced wing torsion ``(cm - 0.01*aileron_deg)*G*V^2`` (SELECT.BAS 3440-3460),
    so it needs ``full_down_aileron_deg`` (the full-down aileron deflection, DN)
    and ``basic_airfoil_cm`` (the section pitching-moment coefficient with no
    aileron deflection). The rational horizontal/vertical-tail and fuselage search
    inputs (tail incidence, elevator/rudder geometry, effectiveness) are added with
    those components in a later C6 increment.
    """
    full_down_aileron_deg: float = 0.0
    basic_airfoil_cm: float = 0.0
    # Critical fuselage-condition search (Ch 9): the manual's wing weight WW, in the
    # aft-bending proxy -(LZW - NZ*WW)*LT. 0 -> derived from the wing group's EMPTY
    # rows, else the 0.09*MTOW stand-in (select.resolved_wing_weight, #385). The
    # published load on the wing takes off what the loading's rows say the wing
    # carries (select.wing_carried_weights, #519) and reads this only when the
    # project has no weight items.
    wing_weight_lb: float = 0.0


# --------------------------------------------------------------------------- #
# Rational horizontal-tail load inputs (SELECT) -- Project.tail_loads
# --------------------------------------------------------------------------- #
@dataclass
class TailLoadsInput:
    """Geometry/aero inputs for SELECT's rational horizontal-tail loads (Ch 9).

    The rational balancing tail load resolves the total balanced load into the
    angle-of-attack load at 25% tail MAC and the camber (elevator) load at 50%
    (the BALLOADS method): tail angle of attack ``AT = alpha_wl + IT - E`` with
    downwash ``E = 114.6*CL/(pi*ARW)`` (Perkins & Hage Eq 5-23), tail lift slope
    ``AHT = 2*pi/(1 + 2/ARHT)``, ``LT25 = (AT*AHT/57.3)*Q*ST``, then the elevator
    deflection and camber load ``LT50`` from balancing the pitching moment about
    the CG; the total balanced tail load is ``LT = LT25 + LT50``.

    Fields mirror the manual's "General input for calculation of horiz tail loads":
    tail incidence ``IT`` (WL to chord), the wing zero-lift-line angle per
    configuration (``IW``: cruise / enroute / landing), the wing & tail aspect
    ratios, tail area ``ST``, the elevator effectiveness (the deflection lift as a
    fraction of ``AHT``), and the fuselage stations of 25% / 50% tail MAC. ``XW``/
    ``ZW`` (25% wing MAC) and the per-CG ``XCG``/``ZCG`` come from
    ``Project.flight_loads``. The horizontal-tail maneuver/gust/unsymmetrical, the
    flaps-extended balancing (which needs the flapped V-n envelope), the vertical
    tail and the fuselage net loads are later C6 increments.

    **Two groups of fields** (note 54 D-54.1 / #25). The first group is
    *planform geometry* -- every area, span, MAC station and aspect ratio here
    is a scalar reading of a surface that ``wing_geometry.surface_properties``
    integrates from the entered boundary lines, and since #25 step 2 a
    **blank** one derives from them (``select.effective_tail_inputs`` /
    ``tail_geometry.boundary_derived_scalars``; note 36 OV-1: typed overrides,
    blank derives). A **typed** scalar stays authoritative -- the shipped
    oracle fixtures keep their Appendix A transcriptions, and
    ``tail_geometry``'s 1 % validator holds a typed scalar and its polylines
    together. The membership is machine-read from
    :data:`HTAIL_BOUNDARY_DERIVED` (each such field marked ``[D]`` below).
    The second group -- incidences, zero-lift angles, effectiveness, travels,
    the wing lift slope -- is *aero and control settings*: no geometry derives
    them, and they stay entered.
    """
    # The two groups in field order since v65 (#25 step 2's schema bump; the
    # step-1 marking kept the old order because field order is a persisted
    # shape, `test_schema_guards.fields_hash`). Planform geometry first:
    aspect_ratio_wing: float = 0.0             # [D] ARW (downwash; from the wing planform)
    aspect_ratio_htail: float = 0.0            # [D] ARHT (tail lift slope)
    htail_area_sqft: float = 0.0               # [D] ST
    # Chordwise distribution (TAILDIST, Ch 10) -- the horizontal-tail semi-span
    # (BLHTAIL, inches) sets the average tail chord CAVE = S/B for the chordwise
    # profile. The elevator areas below (full both-sides, sq ft) supply the hinge-
    # line chord station; 0 disables the chordwise distribution for this surface.
    htail_semispan_in: float = 0.0             # [D] BLHTAIL (tail semi-span, inches)
    xt25: float = 0.0                          # [D] fuselage station of 25% tail MAC
    xt50: float = 0.0                          # [D] fuselage station of 50% tail MAC
    elevator_area_sqft: float = 0.0            # [D] SE (total elevator area)
    elevator_fwd_hinge_sqft: float = 0.0       # [D] SEFWDHL
    elevator_aft_hinge_sqft: float = 0.0       # [D] SEAFTHL
    # Aero and control settings -- the stays-entered side of the seam:
    tail_incidence_deg: float = 0.0            # IT (WL to tail chord)
    wing_zero_lift_cruise_deg: float = 0.0     # IW, cruise: read by no calculation (IW cancels)
    wing_zero_lift_enroute_deg: float = 0.0    # IW, enroute: read by no calculation (IW cancels)
    wing_zero_lift_landing_deg: float = 0.0    # IW, landing: read by no calculation (IW cancels)
    elevator_effectiveness: float = 0.0        # dalpha/ddelta_e as a fraction of AHT
    # Maneuver / gust (FAR 23.423 / 23.425) -- elevator travels and the wing
    # lift slope (for the gust downwash relief). Used by the unchecked/checked-
    # maneuver and gust searches.
    elevator_te_up_deg: float = 0.0            # EUP (full trailing-edge-up)
    elevator_te_down_deg: float = 0.0          # EDN (full trailing-edge-down)
    # LF (airplane length, for the approximate Iyy) is NOT here: it is a
    # whole-airplane quantity stored once on EmpennageInput.airplane_length_in
    # (#52, v55) and read from the Project by SELECT.
    wing_lift_slope_per_rad: float = 0.0       # AW (gust downwash relief 1 - 36*aw/ARW)
    # Feasibility limits (design note 73, #404): what the balance is checked
    # against, never what it solves with. The stabiliser travel is incidence,
    # LE-up +, the IT sense; ``nu`` is the most nose-up (LE-down, most negative).
    stabiliser: str = "F"                      # STABILISER_TYPES code
    stabiliser_incidence_nu_deg: Optional[float] = None  # required unless F (fixed)
    stabiliser_incidence_nd_deg: Optional[float] = None  # required unless F (fixed)
    tail_stall_alpha_deg: float = TAIL_STALL_ALPHA_DEG   # |alpha_tail| limit (Torenbeek p326)
    clh_max: Optional[float] = None            # |C_L,h| limit; blank -> Roskam Pt VII p44 by type


# --------------------------------------------------------------------------- #
# Rational vertical-tail load inputs (SELECT) -- Project.vtail_loads
# --------------------------------------------------------------------------- #
@dataclass
class VTailLoadsInput:
    """Geometry/aero inputs for SELECT's rational vertical-tail loads (Ch 9).

    The vertical-tail side loads (FAR 23.441 maneuver / 23.443 gust) are computed at
    the V-n ``BAL A`` (VA) and ``BAL C`` (VC) points with the tail lift slope
    ``AVT = 2*pi/(1 + 2/ARVT)`` and the rudder effectiveness ``EFFECTV`` (a cubic in
    the rudder/tail area ratio ``SR/SV``; SELECT.BAS):

      * sudden full rudder      ``LV = RD*EFV*EFFECTV*AVT/57.3 * V^2/295 * SV``
      * yaw to sideslip 19.5deg ``LV + (-19.5*AVT/57.3 * V^2/295 * SV)``
      * yaw 15deg rudder neutral ``-15*AVT/57.3 * V^2/295 * SV``
      * side gust at VC          ``KGT*UDE*V*AVT*SV/498`` with the gust mass ratio
                                 ``UGT = 2W/(rho*VMAC*g*AVT*SV*(K/LXVT)^2)``,
                                 ``KGT = .88*UGT/(5.3+UGT)``, radius of gyration
                                 ``K = sqrt(IZZ/(W/g))`` and tail arm
                                 ``LXVT = (XV25 - XCG)/12``.

    ``EFV`` is the large-deflection effectiveness factor. It is **entered**, 1.0
    by default, and not read from the chart (owner's ruling, #453): SELECT.BAS as
    listed calls subr 10000 for the rudder without setting the deflection, and the
    printed Appendix A fin loads correspond to 1.009, i.e. no large-deflection
    reduction. At 1.0 the rudder-deflection loads are 0.9 % below the page and
    conservative against the chart (theory ch 5 §Control-surface effectiveness);
    the angle-of-attack and gust loads are independent of it and match tightly.
    ``izz_slugft2`` acts only when ``WeightInput.inertia_basis`` is ``rod_estimate``: it
    replaces the program's own ``IZZ = (Wwing/g)*B^2/12 + ((0.62*GW - Wwing)/g)*LF^2/12``
    (``Wwing = 0.09*GW``). On ``distributed`` the inertia is each payload case's own,
    always calculated, and validation names an entered one (#487).

    **Two groups of fields** (note 54 D-54.1 / #25), the same seam as
    :class:`TailLoadsInput`: the planform-geometry group derives from the
    entered boundary lines where **blank** (#25 step 2; membership
    machine-read from :data:`VTAIL_BOUNDARY_DERIVED`, each such field marked
    ``[D]`` below; a typed scalar stays authoritative), the rest --
    deflections, effectiveness factors, mass and inertia -- stays entered.
    ``vtail_root_waterline_z`` is *placement*, not planform: it already has
    its own owner and resolution order
    (``tail_geometry.vtail_root_waterline``, plan 13 L-1) and is not part of
    the D-54.1 seam.
    """
    # The two groups in field order since v65 (#25 step 2's schema bump),
    # exactly as on TailLoadsInput above. Planform geometry first:
    vtail_area_sqft: float = 0.0               # [D] SV
    # Chordwise distribution (TAILDIST, Ch 10) -- the vertical-tail span (BLHTAIL,
    # inches; the single surface, so its full span) sets the average chord
    # CAVE = SV/B. 0 disables the chordwise distribution for the vertical tail.
    vtail_span_in: float = 0.0                 # [D] BLHTAIL (vertical-tail span, inches)
    vtail_mac_in: float = 0.0                  # [D] VMAC (inches; VMAC_ft = VMAC_in/12)
    aspect_ratio_vtail: float = 0.0            # [D] ARVT
    xv25: float = 0.0                          # [D] fuselage station of 25% vtail MAC
    xv50: float = 0.0                          # [D] fuselage station of 50% vtail MAC (ONENGOUT camber load)
    rudder_area_sqft: float = 0.0              # [D] SR
    rudder_fwd_hinge_sqft: float = 0.0         # [D] SRFWDHL
    rudder_aft_hinge_sqft: float = 0.0         # [D] SRAFTHL
    # LF (airplane length, for the default IZZ) lives once on
    # EmpennageInput.airplane_length_in (#52, v55); SELECT reads it from the Project.
    wing_span_in: float = 0.0                  # [D] B (inches; IZZ uses B_ft = B_in/12; from the wing planform)
    # Deflections, effectiveness, mass and inertia -- the stays-entered side:
    rudder_deflection_deg: float = 0.0         # RD (full rudder)
    # ``gross_weight_lb`` (SELECT GW) deleted at v80 (design note 71 D-71.4):
    # the fin's design weight is the airplane's MTOW, read from its one owner.
    rudder_large_deflection_factor: float = 1.0  # EFV, entered (not the chart; #453)
    izz_slugft2: float = 0.0                   # read on inertia_basis rod_estimate only; 0 -> the rods
    # Waterline of the fin root (in). **0 -> derive it** (see
    # ``tail_geometry.vtail_root_waterline``); the derived value is marked
    # ``assumed`` and stated in-band. Plan 13 decision L-1: the fin's height above
    # the CG is a first-order roll load in a lateral balanced case, so where it
    # comes from is a decision of record rather than an implicit zero.
    vtail_root_waterline_z: float = 0.0        # 0 -> derived, marked assumed
    # Fin stall (design note 73 D-73.6, #404): entered only. Blank -> the fin is
    # not checked and the report says so; the simplified method runs the linear
    # fin to large sideslip by practice (owner ruling Q3).
    vtail_stall_alpha_deg: Optional[float] = None  # |alpha_vtail| limit, deg


# --------------------------------------------------------------------------- #
# The boundary-derived field marking (note 54 D-54.1 / #25 step 1)
# --------------------------------------------------------------------------- #
#: The empennage scalars the boundary-line model derives, per input block:
#: ``{field name: the surface whose boundary lines derive it}``. This is the
#: **machine-readable half of the D-54.1 seam** -- step 2's derivation reads
#: these maps to know which entered scalars it replaces, and the drift guard
#: (``tests/test_empennage.py``) pins the membership against the dataclasses
#: so a field added to either block must declare which side of the seam it is
#: on.
#:
#: The values name the *deriving* surface, because two of the h-tail block's
#: scalars and one of the v-tail's are wing quantities: ``ARW``, ``AW``'s
#: companion ``B`` -- integrated from the **wing's** polylines by the same
#: ``wing_geometry.surface_properties`` owner (and already blank-deriving
#: today via ``select.effective_tail_inputs``/``effective_vtail_inputs``, the
#: note 36 OV-1 contract this marking extends to the whole group).
#:
#: Since step 2 (v65) a **blank** field of either map derives from the
#: entered boundary lines (``tail_geometry.boundary_derived_scalars``,
#: consumed by ``select.effective_tail_inputs``/``effective_vtail_inputs``
#: and by the planform resolver); a **typed** one stays authoritative, and
#: ``tail_geometry.validate_tail_planform`` holds a typed scalar and its
#: polylines together at 1 % -- retiring field-by-field exactly as the
#: scalars stop being typed. Appendix A's printed horizontal-tail, elevator
#: and rudder figures are thereby **predictions** of the boundary model
#: (±0.1 %, page-cited in ``tests/test_tail_geometry.py``) rather than
#: transcriptions.
HTAIL_BOUNDARY_DERIVED: Dict[str, str] = {
    "aspect_ratio_wing": "wing",
    "aspect_ratio_htail": "htail",
    "htail_area_sqft": "htail",
    "xt25": "htail",
    "xt50": "htail",
    "elevator_area_sqft": "elevator",
    "elevator_fwd_hinge_sqft": "elevator",
    "elevator_aft_hinge_sqft": "elevator",
    "htail_semispan_in": "htail",
}

VTAIL_BOUNDARY_DERIVED: Dict[str, str] = {
    "vtail_area_sqft": "vtail",
    "rudder_area_sqft": "rudder",
    "rudder_fwd_hinge_sqft": "rudder",
    "rudder_aft_hinge_sqft": "rudder",
    "aspect_ratio_vtail": "vtail",
    "vtail_mac_in": "vtail",
    "xv25": "vtail",
    "xv50": "vtail",
    "wing_span_in": "wing",
    "vtail_span_in": "vtail",
}


# --------------------------------------------------------------------------- #
# Single-source empennage geometry (Step G6) -- GeometryInput.empennage
# --------------------------------------------------------------------------- #
@dataclass
class TailMassInput:
    """Surface mass for one empennage surface's distributed inertia (plan 09 T-3).

    Deliberately simpler than :class:`WingMassInput`: the plan's decision T-3 is a
    **uniform area density** over the defined planform — no root/tip taper ratio,
    no concentrated-mass list. The strip inertia is therefore
    ``-n_case * panel_weight_lb * (c_j*dy)/S``, i.e. the surface weight shared out
    by strip *area*.

    ``panel_weight_lb`` is the **whole surface**: both sides for the horizontal
    tail, the single fin for the vertical. That matches how every other tail
    quantity in the suite is stated (``htail_area_sqft`` is both-sides, and
    SELECT's ``LT25``/``LT50`` are both-sides totals), so there is no factor of
    two anywhere in the tail path.

    Sign is d'Alembert and set by the load factor **alone** (decision T-9): the
    inertia load is ``-n``, never "opposing the air load". The governing GA6
    h-tail conditions are *down*-load cases, so a magnitude-opposing rule would
    relieve exactly the cases that size the surface.

    Upgrade path (plan 09 §8): taper and concentrated masses toward
    ``WingMassInput`` parity.
    """
    surface: str = "htail"            # "htail" | "vtail"
    panel_weight_lb: float = 0.0      # whole surface (both sides for the h-tail)
    #: Take ``panel_weight_lb`` as an **explicit override** of the item data base.
    #:
    #: The surface weight is derived from the ``htail``/``vtail``-tagged
    #: ``weight.items`` by default (:func:`sloads.mass_distribution
    #: .tail_surface_weight`) -- the mass SSOT of plan 11 decision B-2, which this
    #: input predates and was never brought into. The flag is the same escape
    #: hatch ``FuselageMassInput.stations_are_override`` is, and exists for the
    #: same reason: a hand-entered weight is a modelling decision somebody made,
    #: and it should outrank the SSOT only when they say so, not because a file
    #: is old. :func:`sloads.mass_distribution.tail_reconciliation` reports the
    #: difference either way.
    weight_is_override: bool = False
    # The control-load fields (``control_load_mode``, ``hinges_span_in``,
    # ``actuator_span_in``) moved to the control surface's ``SurfaceInput`` row
    # at v80 (design note 71 D-71.9): they are beam-model geometry.

    def __post_init__(self) -> None:
        # A TAIL_SURFACES name; unknown surfaces refused by name where the row
        # is read (#98) -- before this an unmatched row was silently inert
        self.surface = self.surface.strip().lower()


@dataclass
class EmpennageInput:
    """Single-source empennage + control-surface geometry (Step G6).

    The horizontal- and vertical-tail definitions (including the elevator and
    rudder) are entered **once** here, on the Geometry page, and drive *both* the
    three-view sketch (``configuration.tail_planform`` reads the areas/spans/stations
    and the hinge-line chord fraction ``Saft/S`` to draw the elevator/rudder) *and*
    the rational tail-load analysis. ``htail``/``vtail`` carry the native tail-load
    inputs -- the same :class:`TailLoadsInput` / :class:`VTailLoadsInput` the
    SELECT/TAILDIST/BALLOADS/ONENGOUT modules read via the ``Project.tail_loads`` /
    ``Project.vtail_loads`` properties (which now proxy to this slice); ``None`` means
    that surface's rational loads are not modelled.

    This supersedes the duplicated ``LayoutInput`` h-/v-tail area/span/arm fields
    (retired in G6): the three-view and the tail-volume static-margin estimate now
    read the analysis-native values here, so the empennage geometry is stored in
    exactly one place. The tail *arm* is derived where needed (25% tail MAC station
    ``xt25``/``xv25`` minus the 25% wing MAC station), not stored twice.

    SELECT's LF, the whole-airplane length, was stored here from v55 (#52) to
    v76; since v77 it is :attr:`FuselageOutline.airplane_length_in` (design
    note 69 D-69.4), the outline being the length's owner.
    """
    htail: Optional[TailLoadsInput] = None
    vtail: Optional[VTailLoadsInput] = None


# --------------------------------------------------------------------------- #
# Control-surface simplified loads (AILERON / FLAPLOAD / TABLOADS) -- Step C8
# --------------------------------------------------------------------------- #
@dataclass
class AileronLoadsInput:
    """Inputs for AILERON (FAR 23.349 / 23.455 / CAM 3.222), Ref 1 Ch 16.

    The deflected-aileron load ``LAIL = 0.04*DEFL*SA*V^2/295`` is evaluated at the
    three rolling-condition speeds (full deflection at VA, then ``(VA/VC)*DEFL`` at
    VC and ``0.5*(VA/VD)*DEFL`` at VD) and the largest up/down loads are selected.
    VA/VC/VD come from ``Project.speeds`` (STRSPEED); this slice carries only the
    aileron's own geometry: the up/down deflection limits and the area forward of
    and aft of the hinge line (``SAFWD``/``SAAFT``, sq ft). The chordwise pressure
    is constant from the leading edge to the hinge line (``W = LAIL/(SAFWD +
    0.5*SAAFT)``) and tapers to zero at the trailing edge.
    """
    down_deflection_deg: float = 0.0           # ADEG (full trailing-edge-down, +)
    up_deflection_deg: float = 0.0             # AUPDEG (full trailing-edge-up, magnitude)
    area_fwd_hinge_sqft: float = 0.0           # SAFWD
    area_aft_hinge_sqft: float = 0.0           # SAAFT
    surface: str = "aileron"
    # Spanwise placement + attachment geometry (v52, note 24 R-2 / §6) -- the
    # same shape T-17 put on TailMassInput, entered never invented. Consumers:
    # the Pri 10 aileron spanwise increment (butt lines) and the LRA beam
    # model's wing control-surface chain (hinges/actuator). All optional; the
    # LRA exporter builds no wing control chain until they are entered AND the
    # increment that would load it exists (implementation note 25 LM-6).
    inboard_y_in: Optional[float] = None       # surface inboard butt line, in
    outboard_y_in: Optional[float] = None      # surface outboard butt line, in
    hinges_span_in: List[float] = field(default_factory=list)  # hinge butt lines, in
    actuator_span_in: float = 0.0              # actuator butt line, in; 0 = not entered


@dataclass
class FlapLoadsInput:
    """Inputs for FLAPLOAD (FAR 23.345 / 23.457), Ref 1 Ch 17.

    The critical flap load is the largest of four flaps-extended conditions (1G and
    2G stall, 2G at VF, and the flaps-extended gust at VF), with the flap section
    lift built from the wing angle of attack plus the flap deflection (Abbott & von
    Doenhoff Fig 98): ``CLf = (-2.6E+2.6)*delta_rad + (0.59E+0.08)*CLw``. The
    chordwise distribution tapers from the leading edge to half that pressure at the
    trailing edge.

    Stall speeds VS/VSF are derived from the CLmax on ``Project.aero_coeffs``
    (``clmax_clean``/``clmax_flap``) at the design weight, and the flap design
    speed VF comes from ``Project.speeds``;
    the design weight from ``Project.speeds.weight_lb``; the wing area from the
    ``Project.geometry`` wing surface; and the propeller power/diameter from
    ``Project.engines[0]`` for the FAR 23.457(b) slipstream amplification. This
    slice carries the flap-specific data: the flaps-extended gust load factor, the
    flap area on one side, the flap deflection, the flap/wing chord ratio, and the
    nacelle/fuselage frontal area + engine butt line for the slipstream geometry.
    """
    gust_load_factor: float = 0.0              # NG (flaps-extended gust limit factor)
    flap_area_one_side_sqft: float = 0.0       # SF
    flap_deflection_deg: float = 0.0           # DELTA
    flap_chord_ratio: float = 0.0              # E = flap chord / wing chord
    nacelle_frontal_area_sqft: float = 0.0     # AF (nacelle or fuselage frontal area)
    engine_butt_line_in: float = 0.0           # BLPROP (0 -> fuselage-mounted)
    surface: str = "flap"
    # Spanwise placement + attachment geometry (v52) -- see AileronLoadsInput;
    # identical contract, entered never invented (T-17).
    inboard_y_in: Optional[float] = None       # surface inboard butt line, in
    outboard_y_in: Optional[float] = None      # surface outboard butt line, in
    hinges_span_in: List[float] = field(default_factory=list)  # hinge butt lines, in
    actuator_span_in: float = 0.0              # actuator butt line, in; 0 = not entered


@dataclass
class TabSpec:
    """One control-surface tab for TABLOADS (FAR 23.409 / CAM 3.224), Ref 1 Ch 18.

    Full tab deflection at VC: ``LTAB = 0.0446*(1-E)*delta*Q*STAB/144`` with the
    chord ratio ``E = MACTAB/CAIRFOIL`` and a trapezoidal chordwise distribution
    whose leading-edge pressure is twice the trailing-edge pressure. ``surface`` is
    the host surface the tab sits on ("wing" / "htail" / "vtail"); ``station_in`` is
    the butt line (wing/htail) or water line (vtail) of the tab MAC; ``area_sqft``
    is in square feet (the canonical display unit; the original program worked in
    square inches, STAB, which the calc restores internally via ``*144``)."""
    surface: str = "htail"                     # host surface (wing/htail/vtail)
    mac_in: float = 0.0                        # MACTAB (tab MAC chord, in)
    area_sqft: float = 0.0                     # STAB (tab area, sq ft; STAB_in = area_sqft*144)
    station_in: float = 0.0                    # BL (wing/htail) or WL (vtail) of tab MAC
    airfoil_chord_in: float = 0.0             # CAIRFOIL (host-airfoil chord at the tab MAC, in)
    deflection_deg: float = 0.0                # DELTATAB (max tab deflection, deg)

    def __post_init__(self) -> None:
        # A TAB_SURFACES name; unknown surfaces refused by name in TABLOADS (#98)
        self.surface = self.surface.strip().lower()


@dataclass
class TabLoadsInput:
    """Inputs for TABLOADS: the set of control-surface tabs to size (Ref 1 Ch 18).

    VC comes from ``Project.speeds`` (the shoulder-point cruise speed); each
    :class:`TabSpec` carries its own geometry and deflection."""
    tabs: List[TabSpec] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# One-engine-out vertical-tail loads (ONENGOUT) -- the Project.one_engine_out slice
# --------------------------------------------------------------------------- #
@dataclass
class OneEngineOutInput:
    """Inputs for ONENGOUT (FAR 23.367, Reference 1 Ch 11; ONENGOUT.BAS).

    ONENGOUT is a **time-marching yaw simulation**: the failed engine creates an
    unbalanced yaw moment about the airplane vertical axis (``IZZ``); the airplane
    yaws until the pilot -- assumed to act at peak yaw rate, but not earlier than 2 s
    after the failure (23.367(b)) -- applies full rudder over ``rudder_travel_time_s``
    and recovers. The headline output is the maximum vertical-tail load.

    This slice carries only the failure-transient timing the simulation needs; the
    rest is read from existing slices:

      * engine thrust / windmill drag <- the failed ``Project.engines[i]``
        (max-continuous HP, propeller diameter, engine butt line ``y``);
      * vertical-tail geometry (ARVT, area, rudder area, full deflection, 25%/50% MAC
        stations) <- ``Project.vtail_loads`` (the ``xv50`` station added with this step);
      * yaw inertia ``IZZ`` and the CG station <- every FLIGHT loading in turn, each
        with its own from the distributed mass model, the governing one delivered
        (design note 86, #487). On ``WeightInput.inertia_basis`` ``rod_estimate`` they
        are the original program's: WTONECG's for the heaviest derivable FLIGHT
        loading, aft-most among ties (#333 ruling 4), or ``izz_slugft2`` entered here.
        An entered ``xcg_in`` is the CG station on either basis;
      * the speeds <- ``Project.speeds`` (VC ultimate / VD limit) and the low
        end: ``vmc_kt`` when entered, else VS as the manual's substitute (Ref 1
        Ch 11 p87). VC and VD run at ``altitude_ft`` (blank: the shoulder); the
        low end runs at ``takeoff_altitude_ft``, because VMC is a take-off
        condition (#333 ruling 1).

    Time history (engine thrust schedule): thrust ramps to zero over
    ``thrust_decay_time_s``, windmill drag ramps up over
    ``[thrust_decay_time_s, windmill_drag_time_s]`` then holds (Glauert max),
    until a pilot feather (``EngineInput.feather_travel_time_s``, design note 74).
    The 23.367(a)(2) case decays over ``mech_failure_decay_time_s`` instead.
    ``time_step_s`` is the march's time step DT (the program suggests 0.05 s).
    """
    thrust_decay_time_s: float = 0.0           # TIME2DECAY (thrust -> 0)
    windmill_drag_time_s: float = 0.0          # TIME2DRAG (windmill drag -> max)
    rudder_travel_time_s: float = 0.0          # INCTIMERUD (time to full rudder)
    time_step_s: float = 0.05                  # DT (the march's time step; program suggests 0.05)
    failed_engine_index: int = 0               # the single-case view's engine; all fail in delivery
    use_takeoff_power: bool = False            # MAXHP = take-off HP (else max-continuous)
    altitude_ft: Optional[float] = None        # VC/VD; default: Project.speeds.shoulder_altitude_ft
    speeds_kt: List[float] = field(default_factory=list)  # default: [VC, VD, VMC or VS] from speeds
    izz_slugft2: float = 0.0                   # read on inertia_basis rod_estimate only; 0 -> from the loading
    xcg_in: float = 0.0                        # 0 -> from each FLIGHT loading marched
    vmc_kt: Optional[float] = None             # minimum control speed, KEAS, cited; blank -> VS substituted
    takeoff_altitude_ft: float = 0.0           # the low-end (VMC/VS) case's altitude
    # v82 (design note 74 D-74.5, #405): the 23.367(a)(2) mechanical failure's
    # thrust decay, s (Lomax p151, 0.02-0.10 s; the abrupt end by default).
    mech_failure_decay_time_s: float = MECH_FAILURE_DECAY_TIME_S


# --------------------------------------------------------------------------- #
# Landing / ground loads (LGFACTOR + LANDLOAD) -- the Project.landing slice
# --------------------------------------------------------------------------- #
@dataclass
class LandingGearInput:
    """One landing-gear leg's strut geometry for LANDLOAD (tricycle gear only).

    The axle ``(X, Z)`` fuselage-station / waterline (inches) at the three strut
    states LANDLOAD.BAS prompts for, ordered ``[compressed, static, extended]``:
    the 25%-compressed position (oleo) or 100%-compressed (spring), the static
    position, and the fully extended (reference) position. ``rolling_radius_in`` is
    the tyre rolling radius; ``strut`` is the strut type ("O" oleo / "S" spring)."""
    axle_compressed: XYPoint = (0.0, 0.0)   # (X, Z) at 25% (oleo) / 100% (spring) deflection
    axle_static: XYPoint = (0.0, 0.0)       # (X, Z) static
    axle_extended: XYPoint = (0.0, 0.0)     # (X, Z) fully extended (reference)
    rolling_radius_in: float = 0.0          # RM / RN
    strut: str = "O"                        # a STRUT_TYPES code; normalised in __post_init__
    # Decision G-2 -- where the leg's reaction goes once LANDLOAD has computed it
    # at the tyre contact patch (23.485(d) puts it there). ``attach`` is the
    # airframe attachment/trunnion node in airplane coordinates, and is also
    # G-12's "gear reference point": one point, named once, serving both the
    # airframe transfer and the gear report. The export transfers the reaction to
    # it with the lever-arm couple; where ``carrier is WING`` the point is
    # additionally resolved onto the wing loads reference axis, so a gear torsion
    # is stated about the same axis as every other wing torsion.
    #
    # ``carrier`` has **no default**: ``None`` means "not stated", and exporting a
    # ground case without it raises rather than guessing. ``+-tread/2`` is not the
    # answer -- that is a *wheel* dimension, and the axle butt line is not the
    # trunnion butt line.
    carrier: Optional[GearCarrier] = None   # BODY | WING -- no default (G-2)
    attach: Vec3 = (0.0, 0.0, 0.0)          # (X, Y, Z) trunnion / airframe node, in
    #: The leg's own weight (lb): **the whole leg, trunnion down** -- wheel, tyre,
    #: axle, oleo and back-up structure (decision G-12a). It closes the gear
    #: report's free body: contact-patch load minus ``weight_lb * NVP`` is the
    #: reaction delivered at :attr:`attach`, and without it the two ends of the
    #: leg sit ~12 % apart with no explanation (ga6's 155 lb main leg is 491 lb at
    #: NVP 3.167 against a 4,038 lb reaction).
    #:
    #: An **input** rather than a sum over ``weight.items``, because nothing marks
    #: a database row as gear: on every shipped fixture they are identifiable only
    #: by name (``Main gear wheel`` / ``Main gear structure``), and matching on
    #: that is the ``LANDING_CG_NAMES`` failure mode G-3a retired one layer up.
    #: Same reasoning that made ``MassItem.component`` and ``MassItem.consumable``
    #: explicit.
    #:
    #: ``0.0`` means **not stated**, and is a distinct state from "weightless":
    #: the gear report prints the inertia term blank and says why, showing the
    #: free body open rather than closing it with a guess.
    #:
    #: Deliberately **one** number and not a sprung/unsprung split. Only the
    #: unsprung mass (wheel, tyre, axle, lower oleo) sees the impact
    #: amplification that actually sizes an axle, and sloads does not model that
    #: -- it carries gear mass at the *airplane* load factor, which is a single
    #: quantity. Entering the split would imply a gear-design capability the tool
    #: does not have.
    weight_lb: float = 0.0                  # whole leg, trunnion down (G-12a)

    def __post_init__(self) -> None:
        self.strut = self.strut.strip().upper()  # "o" is an oleo; unknown codes refused by LGFACTOR


@dataclass
class LandingInput:
    """Inputs for the ground-load conditions (LGFACTOR + LANDLOAD), Ref 1 Ch 20.

    LGFACTOR (FAR 23.473(d)-(g)) estimates the landing load factor from the
    drop-test work-energy balance: the limit descent velocity ``V = 4.4*(W/S)^0.25``
    (clamped 7-10 fps), the flat-tyre deflection ``(OD - hub)/6`` and the strut
    stroke, with tyre/strut efficiencies (0.3 tyre; 0.5 spring / 0.75 oleo). The
    energy ratio is the **gear** factor ``NLG`` (the peak gear force over the
    weight, 23.473(e)) and the airplane inertia factor is ``N = NLG + L`` --
    LGFACTOR.BAS labels them the other way round, an approved deviation (#401,
    design note 72). Both are returned on ``LoadFactorResult``; M2R-4 removed
    the write-back ``n`` field -- rendering the page must not mutate the project.
    The **governing** N may be entered on ``airplane_load_factor`` (note 37: the
    manual's LANDLOAD runs at a rounded design N, 3.167 on p230); NLG is always
    derived as ``N - L``, so a change to the wing lift factor L always moves the
    gear reaction. The old ``gear_load_factor`` NLG override (removed at schema
    v57) made L inert -- see ``modules/landing.py:governing_load_factors``.

    LANDLOAD (FAR 23.473-23.499) then computes the tricycle-gear reaction loads for
    the level, tail-down, one-wheel, braked-roll, side and supplementary-nose-wheel
    ground conditions, reading the per-CG weight & CG from the three **roled**
    ``GROUND`` weight/CG cases (aft max landing, fwd max landing, fwd light; UG
    fig 18.2) -- resolved by :func:`sloads.cg_cases.landing_role_cases`, since
    decision G-3b retired this slice's own ``cg_cases`` list into the shared one.
    ``Project.mass`` is not read at all (M2-8 removed the auto-derivation -- a
    single heaviest mass case cannot supply distinct fwd/aft stations), so the
    landing workflow step requires no ``mass`` slice (M4-17a).

    The reduced landing weight (FAR 23.473(b)/(c); typically 0.95*MTOW) applies to
    the level / tail-down / one-wheel cases; the side, braked-roll and nose
    supplementary cases use the max take-off weight via ``WR = GW/W``. **Both
    weights left this slice** at G-4/G-14: MLW and MTOW are single inputs on
    ``WeightInput``, read through :mod:`sloads.cg_cases`. That removed a latent
    defect with the field -- ``gross_weight_lb`` fell back to
    ``max(landing cg_cases)``, which is MLW, not MTOW, making ``WR = 1.0`` and
    understating cases 13-24 by ~5 %. Every shipped fixture set it explicitly, so
    it never bit; nothing now can.
    **Tricycle gear only** (UG Table 2.1)."""
    # LGFACTOR (landing load factor)
    strut_stroke_in: float = 0.0               # SSTRUT (fully extended -> compressed)
    tire_od_in: float = 0.0                    # OD (outer diameter of tyre)
    hub_diameter_in: float = 0.0               # ID (hub diameter)
    lift_factor: float = 0.667                 # L (wing lift factor; 0.667 FAR 23.473, 1.0 FAR 25.473)
    # LANDLOAD -- the gear *geometry* is not held here (note 33, DS-1). ``main_gear``,
    # ``nose_gear`` and ``tread_in`` were fields on this slice, filled from
    # ``geometry.landing_gear`` (Step G6b's single stored home) on every run and never
    # serialized -- a second, independently editable opinion of the legs, which is the
    # duplication decision OG-8 said had to be resolved before either copy reached a
    # page. Consumers take the geometry as an argument, resolved once by
    # :func:`sloads.modules.landing.gear_geometry`.
    tail_down_angle_deg: float = 0.0           # GRA(3) (ground line to WL, tail-down bump)
    # N (governing airplane load factor); None -> LGFACTOR's energy value governs.
    # NLG = N - L is derived, never entered (note 37, LF-1/LF-2): entering NLG made
    # L inert on the vertical reaction. Optional, not a 0.0 sentinel -- 0 is not a
    # legal load factor here, but "unset" must not share an encoding with a value.
    airplane_load_factor: Optional[float] = None


# --------------------------------------------------------------------------- #
# Single-source landing-gear geometry (Step G6b) -- GeometryInput.landing_gear
# --------------------------------------------------------------------------- #
@dataclass
class LandingGearGeometry:
    """Single-source landing-gear geometry (Step G6b).

    The tricycle-gear geometry native to LANDLOAD -- the main/nose axle ``(X, Z)`` at
    the three strut states (compressed/static/extended), rolling radius and strut
    type, plus the ``tread`` between the main wheels -- is entered **once** here, on
    the Geometry page, and drives *both* the three-view (strut + wheels) and the
    ground-load analysis. It supersedes the duplicated coarse ``LayoutInput`` gear
    fields (``main_gear_x``/``nose_gear_x``/``track``/``gear_height``, retired in
    G6b): the three-view and the tip-back / overturn / prop-clearance estimate now
    derive the station/track/height from the native axle geometry (ground = static
    axle ``Z`` minus rolling radius). The LANDLOAD calc reads these via
    ``landing.build_landing`` (which resolves them onto a local *effective* input copy
    before the reaction solve -- M2R-4: no write-back to ``Project.landing`` -- so the
    math is unchanged); the non-geometry LANDLOAD inputs
    (weights, strut stroke, tyre OD/hub, lift factor, tail-down angle) stay on
    ``Project.landing``.
    """
    main_gear: LandingGearInput = field(default_factory=LandingGearInput)
    nose_gear: LandingGearInput = field(default_factory=LandingGearInput)
    tread_in: float = 0.0                       # TREAD (distance between main wheels)


# --------------------------------------------------------------------------- #
# General configuration & layout (modern addition) -- GeometryInput.parametric
# --------------------------------------------------------------------------- #
# Governing safety-factor policy (M4-8 / decision G-11)
# --------------------------------------------------------------------------- #
@dataclass
class SafetyFactorOverride:
    """One user-supplied replacement for a load type's safety factor.

    ``load_type`` is a key of :data:`sloads.load_types.LOAD_TYPES` (design note
    90 D-90.4): the kind of analysis case, not one condition, so two conditions
    of one type can never state different factors. The list of load types is
    the program's; a project edits a factor and cannot add a row.

    ``factor`` is any positive number (note 90 Q3). ``basis`` is **mandatory**:
    every row is editable, and the price of that reach is that an override says
    why it exists. A project file whose override names no load type, states no
    basis or a factor that is not positive is refused on load; ``validation``
    warns for one below the regulation's value and again for one below 1.0. The
    factor is stated and applied nowhere, so no override can move a load, but
    it can ship a deck that states a non-regulatory factor, and that must never
    happen quietly.
    """
    load_type: str = ""
    factor: float = ULTIMATE_FACTOR
    basis: str = ""


@dataclass
class SafetyFactorPolicyInput:
    """The project's safety-factor policy: the overrides laid over the derived table.

    Absent (or empty) means the governing table is the regulation's own values,
    which is what every shipped fixture carries. The derived rows themselves are
    code, in :mod:`sloads.load_types`; only the deviations are project data, exactly as
    ``APPROVED_CORRECTIONS`` holds deviations rather than the oracle.
    """
    overrides: List[SafetyFactorOverride] = field(default_factory=list)


#: The LRA beam mesh's default node count per member (note 56 D-56.4, owner
#: ruling 2026-09-11). The wing's 20 is the ruling's own number and matches the
#: WINGGEOM strip count **by coincidence, not by construction** -- the whole
#: point of D-56.4 is that the beam is meshed from geometry alone, so the two
#: are free to disagree and a project that changes either does not move the
#: other. The rest are chosen to give each member a comparable element length
#: on the shipped fixtures; none is an oracle number.
#: The range a per-member LRA grid count may take, ends included (note 67
#: D-67.12, #244). Two is the fewest nodes a beam can have -- its own two ends.
#: Two hundred is ten times the wing's default and past any count the LM-1
#: transfer gains from; the cap exists because one stray keystroke committed
#: 4,501 rows to a grid in the 2026-09-08 GUI review, and a 4,501-node wing is a
#: deck nobody asked for. The widget and the exporter read this one pair.
LRA_GRID_BOUNDS = (2, 200)

LRA_DEFAULT_GRIDS = {
    "wing": 20,        # per side, side of body -> tip
    "fuselage": 12,    # per cantilever, i.e. each side of the carry-through
    "htail": 12,       # per side
    "vtail": 10,       # root -> tip
}


# --------------------------------------------------------------------------- #
@dataclass
class LraMeshInput:
    """How finely the LRA beam model is meshed -- one count per member.

    **Persisted input, not a preference** (note 56 D-56.4): the count changes
    which grids a delivered deck carries, so a project that was exported at 20
    stations a side has to reopen at 20, which is what makes this a schema
    field rather than a CLI flag. It changes **no delivered resultant** -- only
    how finely the same load set is distributed along the same beam -- and
    ``tests/test_lra_model.py`` gates exactly that.

    Every count is a plain node count along the member, ends included, and is
    **dimensionless**: it is a discretisation, not a length, so no unit channel
    converts it (``units._PROJECT_FIELD_KIND``). ``None`` means "the default
    for that member" (:data:`LRA_DEFAULT_GRIDS`), which is what every bundled
    example carries -- so the slice is absent from every fixture file and the
    defaults are the only thing under test until someone states otherwise.

    A count is a floor rather than the final node count: the member's ends, the
    joint register's owned locations on it, and its gear / engine / hinge /
    actuator nodes are nodes whatever the count says, because dropping one
    would drop a load path. What the count controls is the equally spaced
    grids between them -- and equal spacing is the load-bearing half of the
    rule, because a mesh decided from geometry alone cannot coincide with the
    load stations, so the LM-1 transfer is exercised for real on every fixture
    instead of collapsing to an identity (note 56 SS1.4).
    """
    #: Suffixed rather than bare (``wing``, ``fuselage``, ...) because
    #: :func:`sloads.units.field_classification` keys on the **bare field
    #: name** across the whole schema, and three of those four names already
    #: belong to non-numeric fields elsewhere (``GeometryInput.fuselage`` is an
    #: outline). A bare name would have inherited that answer and slipped past
    #: the totality gate unclassified -- the gate now refuses the collision
    #: outright (``test_project_units``), and these names carry no ambiguity to
    #: refuse.
    wing_grids: Optional[int] = None
    fuselage_grids: Optional[int] = None
    htail_grids: Optional[int] = None
    vtail_grids: Optional[int] = None

    def count(self, member: str) -> int:
        """The node count for ``member`` -- the entered one, else the default.

        Raises ``ValueError`` for an unknown member or a count below 2: two is
        the fewest nodes a beam can have (its own two ends), and a member with
        one node is not a beam but a point, which would silently drop every
        element on it.
        """
        if member not in LRA_DEFAULT_GRIDS:
            raise ValueError(
                f"unknown LRA member {member!r} -- expected one of "
                f"{sorted(LRA_DEFAULT_GRIDS)}")
        n = getattr(self, f"{member}_grids")
        if n is None:
            return LRA_DEFAULT_GRIDS[member]
        floor, cap = LRA_GRID_BOUNDS
        if int(n) < floor:
            raise ValueError(
                f"LRA grid count for {member!r} is {n}: a beam needs at least "
                f"{floor} nodes (its own two ends)")
        if int(n) > cap:
            raise ValueError(
                f"LRA grid count for {member!r} is {n}: the most a member takes "
                f"is {cap} (note 67 D-67.12)")
        return int(n)


# --------------------------------------------------------------------------- #
@dataclass
class LayoutInput:
    """General configuration & layout: what the polylines cannot carry.

    A modern addition (no original ``.BAS``; **no manual regression oracle**).
    Since v77 (design note 69 D-69.2/D-69.3) this slice holds only the
    geometry the ``geometry.surfaces`` planforms and the ``geometry.fuselage``
    outline do not: the wing's vertical placement (``root_waterline_z``,
    ``dihedral_deg``), the nose datum, and the empennage *arrangement*
    (``tail_type``, ``h_tail_z``, ``htail_dihedral_deg``). The parametric wing
    scalars (area, AR, taper, LE sweep, LE root station) are gone: the
    configuration module integrates the stored ``wing`` surface through the
    planform owners, so the page's planform is the analysis's. The fuselage
    summaries (length, width, height) are gone too: readers call
    :func:`sloads.derived_geometry.fuselage_summary` on the outline.

    Coordinates are inches in the airplane axes used throughout the suite:
    fuselage station ``X`` (aft positive from the datum), butt line ``Y`` and
    waterline ``Z``. Engine positions are **not** stored here -- they stay owned by
    ``EngineInput.engine_cg``, per the ownership rule in ``PROGRAM_SPEC.md``.
    The empennage (tail + elevator/rudder) geometry lives in the single-source
    ``GeometryInput.empennage`` (Step G6) and the landing-gear geometry in
    ``GeometryInput.landing_gear`` (Step G6b).
    """
    datum_x: float = 0.0             # fuselage station of the nose datum reference, in
    # Wing vertical placement -- the two scalars a planform polyline (X, Y)
    # cannot carry; ``derived_geometry.wing_reference`` is their one reader.
    dihedral_deg: float = 0.0        # geometric dihedral
    root_waterline_z: float = 0.0    # waterline of the root chord (25% MAC reference), in
    # Empennage arrangement + vertical placement. The tail area/span/arm moved to
    # the single-source GeometryInput.empennage (Step G6); the three-view and the
    # stability estimate read the analysis-native values there (htail/vtail area,
    # span and the 25%-MAC stations), so nothing is entered twice. ``h_tail_z``
    # is a real analysis input since #236: ``tail_geometry.h_tail_waterline``
    # (the owner) reads it to place the h-tail's load stations and exported
    # GRIDs, the same branch the three-view draws from. 0 -> not entered: the
    # wing-root plane stands in, marked ASSUMED and stated in-band -- it enters
    # no load (the surface loads in fz only), only the printed/exported points.
    tail_type: TailType = TailType.CONVENTIONAL  # empennage arrangement
    h_tail_z: float = 0.0            # h-tail vertical offset from root_waterline_z, in
    #                                  (0 -> wing-root plane assumed, stated in-band)
    # Declared stabilizer (horizontal-tail) dihedral (v65, note 54 D-54.8).
    # **Declared, not yet modelled**: no load reads it -- the induced-moment
    # physics is deferred with a stated upgrade path (AC 23-9 ¶4b warns ~+50 %
    # on the T-tail induced roll moment at 6 deg; DATCOM carryover is note
    # 51's stated method). The field exists so note 51's dihedral guard has
    # something to read. The shipped ATR enters 0, owner-supplied (#336,
    # ``atr42_300.sources.md``), so the guard is gated on a constructed
    # project (G-51.10).
    htail_dihedral_deg: float = 0.0  # declared stabilizer dihedral, deg (physics deferred, D-54.8)
    # Landing-gear geometry moved to the single-source GeometryInput.landing_gear
    # (Step G6b): the three-view and the tip-back/overturn/clearance estimate derive
    # the station/track/height from the native LANDLOAD axle geometry there.


__all__ = [
    "CATEGORIES",
    "HTAIL_BOUNDARY_DERIVED",
    "INERTIA_BASIS_CHOICES",
    "LRA_DEFAULT_GRIDS",
    "POWER_CASE_CHOICES",
    "REFUSALS",
    "STABILISER_TYPES",
    "STRUT_TYPES",
    "TAB_SURFACES",
    "TAIL_SURFACES",
    "VTAIL_BOUNDARY_DERIVED",
    "AeroCoeffSet",
    "AeroCoefficientsInput",
    "AeroInput",
    "AeroSurfaceInput",
    "AileronLoadsInput",
    "CgCase",
    "EmpennageInput",
    "EngineInput",
    "FlapLoadsInput",
    "FlapsDownSectionInput",
    "FlightLoadsInput",
    "FuelTank",
    "FuselageMassInput",
    "FuselageMomentInput",
    "FuselageOutline",
    "FuselageSection",
    "FuselageStation",
    "GeometryInput",
    "LandingGearGeometry",
    "LandingGearInput",
    "LandingInput",
    "LateralBodyAeroInput",
    "LayoutInput",
    "LoadingDefinition",
    "LraMeshInput",
    "MachLimitInput",
    "MassItem",
    "MissingInputError",
    "OneEngineOutInput",
    "Rotor",
    "SafetyFactorOverride",
    "SafetyFactorPolicyInput",
    "SelectInput",
    "StructuralSpeedsInput",
    "SurfaceInput",
    "TabLoadsInput",
    "TabSpec",
    "TailLoadsInput",
    "TailMassInput",
    "VTailLoadsInput",
    "Vec3",
    "WeightEnvelopeInput",
    "WeightEstimationInput",
    "WeightInput",
    "WingCaseEntry",
    "WingLoadCase",
    "WingMassInput",
    "XYPoint",
    "normalise_code",
    "require_surface",
    "same_name",
]

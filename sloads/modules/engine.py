"""Pure engine-mount load calculations, ported from ENGLOADS.BAS.

Every function takes an :class:`EngineInput` and returns one or more
:class:`ConditionResult` objects. No printing, no I/O -- this is the testable
core that reproduces the FAR 23 LOADS manual's worked examples.

Sign convention: the engine-mount torque is reported in the sense
"clockwise from the pilot's view is positive", which is also the sense used for
rotor RPM and stoppage torque. It is **negative for a propeller turning
clockwise from that seat**, because that is the torque the engine delivers to
the airframe -- see :func:`torque_sense`, which signs every torque the engine
**drives** (design note 53, under the owner's OR-15 admission of 2026-09-07).
The torques that come from the **spin** -- the gyroscopic couples and the
sudden-stoppage torque -- read the rotation through :func:`spin_momentum`, the
one owner of the engine's spin sense: the propeller signed by
``prop_direction``, each rotor by its signed ``max_rpm`` (note 53 D-53.6 as
amended at #319; #332).
"""

from __future__ import annotations

import math
from dataclasses import replace
from typing import List, Optional, Sequence, Tuple

from .. import load_types
from ..basic import basic_int, basic_trunc3
from ..basis import is_part25_reference
from ..case_ids import ENGINE_BAND_PART25, CaseIdAllocator
from ..constants import (
    FT_LB_S_PER_HP,
    GYRO_VERTICAL_LOAD_FACTOR,
    HP_TO_TORQUE,
    IN_PER_FT,
    PITCH_RATE,
    RHO_SL,
    RPM_TO_RAD_S,
    TURBOPROP_MALFUNCTION_FACTOR,
    TURBOPROP_TORQUE_FACTOR,
    VSF,
    YAW_RATE,
    G,
    reciprocating_torque_factor,
)
from ..fuel_tanks import weight_rows
from ..load_keys import FZ_VERTICAL_A2, gyro_key, parse_gyro_key
from ..models import (
    CaseRef,
    ConditionResult,
    EngineInput,
    LoadValue,
    MassItem,
    MissingInputError,
    ModuleResult,
    Project,
    Rotor,
    Vec3,
    same_name,
)
from ..models.enums import RotorDirection
from ..registry import register
from ..units import format_value

# --------------------------------------------------------------------------- #
# Derived / shared quantities
# --------------------------------------------------------------------------- #

def selected_mass_row(project: Project, selector: str, engine_label: str,
                      which: str) -> MassItem:
    """The ``weight.items`` row an engine mass selector names (note 36, OV-7).

    Matched by ``name`` with ``same_name`` (identity stays an input, never
    inferred). A selector naming no row is **refused by name** -- the C210-21
    load-bearing-blank pattern: an engine that claims a database linkage which
    does not resolve must not fall back silently to whatever is typed beside it.
    """
    rows = weight_rows(project)
    for row in rows:
        if same_name(row.name, selector):
            return row
    raise ValueError(
        f"{engine_label}: {which} names the weight-database row {selector!r}, "
        "and no weight.items row has that name. Fix the selector on the Engine "
        "Mount page, or add the row on the Weight & Mass page.")


def effective_engine(project: Project, eng: EngineInput,
                     engine_label: str = "engine") -> EngineInput:
    """The engine input with the note 36 falsy-derives resolved (OV-1/OV-7).

    A local copy, never written back (the ``landing.build_landing``
    effective-input pattern). With a mass selector set, the engine/prop weight
    falsy-derives from the selected row and the CG derives from the row when
    left ``(0, 0, 0)``; a typed value overrides (``validation`` warns on a
    > 1e-6 disagreement, ``engine_mass_row_mismatch``). A blank
    ``limit_load_factor`` derives from the FAR 23.337 limit the design speeds
    already own (``design_speed_values(project).n``, selector-independent): a 0
    LIMNZ silently zeroed every mount load (C210-41). That derive reads the wing
    planform, so a half-entered one **refuses by name** out of this resolver
    rather than resolving to 0 (#122); only an incomplete *speeds* slice lets the
    blank stand. Every typed fixture passes through unchanged, field for field.
    """

    updates: dict = {}
    if eng.engine_mass_item:
        row = selected_mass_row(project, eng.engine_mass_item, engine_label,
                                "engine_mass_item")
        if not eng.engine_weight_lb:
            updates["engine_weight_lb"] = row.weight_lb
        if not any(eng.engine_cg):
            updates["engine_cg"] = (row.x, row.y, row.z)
    if eng.prop_mass_item:
        row = selected_mass_row(project, eng.prop_mass_item, engine_label,
                                "prop_mass_item")
        if not eng.prop_weight_lb:
            updates["prop_weight_lb"] = row.weight_lb
        if not any(eng.prop_cg):
            updates["prop_cg"] = (row.x, row.y, row.z)
    if not eng.limit_load_factor and project.speeds is not None:
        import contextlib

        from ..derived_geometry import planform_area_sqft
        from .structural_speeds import design_speed_values

        # A half-entered planform refuses by name and the refusal propagates
        # (#122): the derive reads the wing through STRSPEED, so it inherits the
        # #71 contract that every geometry consumer states, and it asks the
        # precondition's owner rather than restating it (rule 3). Swallowing it
        # here would leave LIMNZ at 0 -- exactly the silent zeroing of every
        # mount load that C210-41 added this derive to prevent, and this time
        # with no typed value on the page to show the user what went wrong.
        # ``None`` (no geometry, no such surface) is not a refusal: STRSPEED's
        # typed ``wing_area_sqft`` fallback is live there.
        planform_area_sqft(project, project.speeds.wing_surface)
        # Underivable (incomplete speeds): the blank stands, validation flags it.
        with contextlib.suppress(MissingInputError, ValueError):
            updates["limit_load_factor"] = design_speed_values(project, project.speeds).n
    return replace(eng, **updates) if updates else eng


def resolved_engines(project: Project) -> List[EngineInput]:
    """Every engine, through :func:`effective_engine` -- what consumers read.

    The one accessor for the resolved engine list, so the mount loads, the LRA
    beam model, the nacelle geometry and the OEI chain all see the same engine
    (rule 3: the resolver is the single source, not a per-consumer respelling).
    """
    return [effective_engine(project, eng, eng.engine_designation or f"engine {i}")
            for i, eng in enumerate(project.engines, start=1)]


def engine_tags(engines: Sequence[EngineInput]) -> List[str]:
    """One label per engine, distinct from every other (#241).

    A multi-engine result prefixes each condition title with the engine it
    belongs to, and a twin fits two of the same model: the Baron's two
    ``CONTINENTAL IO-550-C`` mounts published three conditions each under three
    *identical* titles, so the load-case index described ``EM-01`` and ``EM-04``
    the same way and the applied file had no column that told them apart.

    The designation is kept when it is already unique -- nothing renames on a
    single-model-per-side installation, and no shipped title moves that did not
    have to. When two engines share one, the **side** is added, read off the
    engine's own butt line (``+y`` is the right-hand side, ``CONVENTIONS.md``
    §Axes), because that is what a reader is actually trying to tell apart. Four
    engines two-per-side still collide on the side alone, so the engine's
    position in ``project.engines`` settles what remains.
    """
    names = [eng.engine_designation or f"engine {i}"
             for i, eng in enumerate(engines, start=1)]
    out: List[str] = []
    for eng, name in zip(engines, names):
        if names.count(name) == 1:
            out.append(name)
            continue
        y = eng.engine_cg[1]
        side = "left" if y < 0 else "right" if y > 0 else "centreline"
        out.append(f"{name}, {side}")
    for i, tag in enumerate(out, start=1):
        if out.count(tag) > 1:
            out[i - 1] = f"{tag}, engine {i}"
    return out


#: Quantity hint on the engine's **own** torque rating -- the input to a design
#: torque, not a load the mount carries (#170). 14 CFR 23.303's factor applies to
#: the ``mx_mount_torque`` derived from it, never to the rating, so the rating
#: takes no ``SF`` cell and no ``-ULT`` marker. Vocabulary owner:
#: :data:`sloads.units.NON_LOAD_QUANTITIES`.
ENGINE_RATING = "characteristic"


def torque_sense(inp: EngineInput) -> float:
    """``+1`` or ``-1``: the sign the engine's torque on the airframe carries.

    **The one place the propeller's rotation reaches a published load** (design
    note 53, D-53.4/D-53.5), and the whole of this module's part in that note.

    Derived, not asserted. A propeller turning **clockwise from the pilot's
    seat** is driven by ``+Q`` from the engine, so by the third law it returns
    ``-Q`` to the engine; the mount holds the engine against that with ``+Q``;
    and the engine therefore delivers ``-Q`` to the airframe. That ``-Q`` is
    what every ``mx_mount_torque`` below carries and what the manual prints as a
    negative ``ENG MOUNT TORQUE``. Reverse the rotation and every step of the
    chain reverses with it.

    Clockwise is the default (``EngineInput.prop_direction``), so this returns
    ``-1`` for every project written before the field existed and no shipped
    load moves by a pound-foot.

    The torques that come from the spin -- the 23.371(b) / 25.371 gyroscopic
    couples and the sudden-stoppage torque -- do not call this: they read the
    rotation through :func:`spin_momentum`, and a stoppage's sign follows the
    momentum shed, not the drive (#332).
    """
    return -1.0 if inp.prop_direction is RotorDirection.CLOCKWISE else 1.0


def engine_name(index: int, inp: EngineInput) -> str:
    """How a warning or a refusal names engine ``index`` (0-based position in
    ``project.engines``): ``engine 1``, with its designation when it has one.

    **1-based, everywhere a user reads it** -- the engine-loads section and the
    one-engine-out case labels number the same engines from 1, and one physical
    engine must not answer to two numbers on one page (#231, #367). Only a
    migration note, which quotes a path into the project file, keeps the
    0-based ``engines[0]``.
    """
    name = f"engine {index + 1}"
    return f"{name} ({inp.engine_designation})" if inp.engine_designation else name


def spin_sense(inp: EngineInput) -> float:
    """``+1`` for a propeller turning clockwise from the pilot's seat, ``-1``
    counter-clockwise: the sense a rotor's signed ``max_rpm`` already carries.

    The propeller's term in :func:`angular_momentum`. Until #319 it was added
    unsigned (note 53 D-53.6: every sign combination is published, so the set
    one mount is checked against does not depend on it) while a rotor's was
    signed, so a sub-case named the couples' signs on one engine and the
    airplane's rates on none. Signed, sub-case ``k`` is the same airplane yaw
    and pitch rate on every engine (design note 66 D-66.4a).
    """
    return 1.0 if inp.prop_direction is RotorDirection.CLOCKWISE else -1.0


def angular_momentum(inp: EngineInput) -> float:
    """The engine's spin angular momentum at max-continuous rpm, slug-ft^2/s,
    positive clockwise from the pilot's seat: the propeller's
    ``spin_sense * Iprop * omega`` plus each rotor's ``Irotor * omega(max_rpm)``
    with its own signed rpm. The gyroscopic couples are the airplane's rates
    times this (23.371(b), 25.371), so its sign is the engine's spin, one owner
    for both conditions and for the balanced case's statement of which engines
    spin together.
    """
    return spin_momentum(inp, _prop_rpm(inp, "max_cont_rpm"))


def spin_momentum(inp: EngineInput, prop_rpm: float) -> float:
    """The engine's signed spin angular momentum with the propeller at
    ``prop_rpm``, slug-ft^2/s, positive clockwise from the pilot's seat.

    **The one owner of the engine's spin sense** (#332): the propeller's term is
    signed by :func:`spin_sense` (``prop_direction``), each rotor's by its own
    signed ``max_rpm`` -- the only rotor field that says which way it turns.
    The gyroscopic conditions read it at max-continuous rpm
    (:func:`angular_momentum`); the sudden-stoppage torque at take-off rpm
    (:func:`_stoppage_torque`). Until #332 the stoppage summed the propeller
    unsigned against signed rotors, so an engine entered counter-rotating
    throughout lost the rotors' share twice over (an ATR-42 engine mirrored:
    +17,333 ft-lb against the +24,473 its mirror image publishes).
    """
    h = spin_sense(inp) * _prop_inertia(inp) * _omega(prop_rpm)
    for rotor in inp.rotors:
        h += _rotor_inertia(rotor) * _omega(rotor.max_rpm)
    return h


def _floored_torque(spin_torque: float) -> float:
    """The mount torque a stoppage publishes, as the oracle's floored whole number.

    ``spin_torque`` is the signed spin momentum shed per second
    (:func:`spin_momentum` over ``stop_time_s``, clockwise positive). The mount
    reacts it, so the published torque carries the **opposite** sign -- read
    from the total itself, never from a second direction field (#332: the
    rotors' sign used to be applied here and again by ``torque_sense``).

    ``ENGLOADS.BAS`` line 944 prints ``INT(-TORQSUDSTOP)``, and BASIC's ``INT``
    **floors** -- it does not truncate toward zero. So the floor is taken on
    the clockwise reading of the **magnitude** and the sign applied after:
    ``floor(-6824.6)`` is ``-6825`` while ``floor(+6824.6)`` is ``+6824``, and
    flooring the signed value would publish a counter-clockwise engine 1 ft-lb
    lighter than its mirror (G-53.1, 2026-09-07; the RJ's fans at #332). The
    oracle's own value is the clockwise one, so Appendix B is untouched and a
    counter-clockwise engine publishes its exact negative.
    """
    clockwise = basic_int(-abs(spin_torque))
    return clockwise if spin_torque >= 0 else -clockwise


def combined_weight(inp: EngineInput) -> float:
    """PPWT -- combined propeller + engine weight, lb (each refused by name
    unless zero or positive, #364: a negative weight reverses the inertia load)."""
    return (_positive(inp.prop_weight_lb, "prop_weight_lb", zero_ok=True)
            + _positive(inp.engine_weight_lb, "engine_weight_lb", zero_ok=True))


def combined_cg(inp: EngineInput) -> Vec3:
    """Weight-averaged CG of prop + engine (XPP, YPP, ZPP).

    Truncated to 3 decimals exactly as the BASIC did (INT(x*1000)/1000).
    """
    ppwt = combined_weight(inp)
    if ppwt == 0:
        return (0.0, 0.0, 0.0)

    out = []
    for prop_c, eng_c in zip(inp.prop_cg, inp.engine_cg):
        out.append(basic_trunc3(
            (inp.prop_weight_lb * prop_c + inp.engine_weight_lb * eng_c) / ppwt))
    return (out[0], out[1], out[2])


def _applied_at(point: Vec3) -> List[LoadValue]:
    """The three ``loc_*`` values every engine condition states (#210).

    One owner for the point of application, so that no condition can be
    emitted without one: the load-case index, the engine applied-load file and
    the report's engine section all read these three keys, and a condition that
    stated none used to be filled in at the render boundary from the condition
    it followed (note 44 OR-193). The producer states it now, on every
    condition, and the boundary no longer fills anything.
    """
    return [
        LoadValue("Applied at X", point[0], "in", key="loc_x"),
        LoadValue("Applied at Y", point[1], "in", key="loc_y"),
        LoadValue("Applied at Z", point[2], "in", key="loc_z"),
    ]


#: The point a pure couple states, and why (#210). A free moment is the same
#: at every point of a rigid body, so the sudden-stoppage torque needs no point
#: of its own; it states the combined CG so the index shows one point per
#: engine. Which beam-model grid takes the couple is #286's decision.
STOPPAGE_POINT_NOTE = (
    "A free couple about the thrust line; the stated point is the combined "
    "engine-plus-propeller CG for indexing only."
)


def gyro_point_note(vertical: str) -> str:
    """The three-point fact a gyroscopic condition's single stated point hides (#210).

    The condition carries loads at three places: the vertical load at the
    combined CG, the two gyroscopic couples anywhere, and the thrust on the
    thrust line at the hub. One point is stated -- the weight's -- and this
    sentence says so, so that a reader summing moments about the mount from the
    index does not put the thrust at the CG and lose ``thrust x (hub - CG)``.
    """
    return (
        "Point of application stated is the combined engine-plus-propeller CG, "
        f"where the {vertical} acts. The two gyroscopic moments are free couples "
        "and act at any point. The thrust acts along the thrust line at the "
        "propeller hub, offset from the stated point by the CG-to-hub distance."
    )


def _required(value: Optional[float], name: str) -> float:
    """An ``EngineInput`` field this condition needs, present -- else the error
    contract's ``ValueError`` (present-but-invalid input) instead of a ``TypeError``
    at the arithmetic. Which fields a condition needs follows the engine type
    (hp/cylinders for reciprocating, torques for turboprop); ``run`` selects the
    conditions per type, so on a well-formed input this never fires.

    Every field it reads is a magnitude, so it is :func:`_positive` too.
    """
    if value is None:
        raise ValueError(f"EngineInput.{name} is required for this condition")
    return _positive(value, name)


def _positive(value: float, name: str, zero_ok: bool = False) -> float:
    """An entered ``EngineInput`` magnitude, refused by name unless positive
    (#343). Each is a power, a torque, a time or an inertia whose sign the
    engine's own convention supplies (``torque_sense``, ``spin_momentum``), so a
    negative entry reverses a delivered load as cleanly as a right one closes,
    and a zero stoppage time divides by zero. ``zero_ok`` admits a zero that
    means *none* -- a measured propeller inertia of 0 on a fan with no propeller.
    """
    if value < 0.0 or (value == 0.0 and not zero_ok):
        raise ValueError(
            f"EngineInput.{name} is {format_value(value)}: it is a magnitude and must "
            f"be {'zero or ' if zero_ok else ''}positive -- the engine's convention "
            "supplies every load's sign (#343)")
    return value


def _prop_rpm(inp: EngineInput, name: str) -> float:
    """A propeller speed the spin momentum is taken at, refused by name when it
    is zero on an engine that has a propeller (#515, P1 rule 9).

    Zero is a jet's entry and stays legal there: the rotors carry their own
    speeds. With a propeller entered a zero rpm is a blank, and the stoppage
    torque or the gyroscopic couple would be delivered from the rotors alone
    (the ATR 42: -3,571 ft-lb for -24,473, 85 % low).
    """
    rpm = _positive(getattr(inp, name), name, zero_ok=True)
    if rpm == 0.0 and _prop_inertia(inp) > 0.0:
        raise ValueError(
            f"EngineInput.{name} is zero and the engine has a propeller (polar "
            f"inertia {format_value(_prop_inertia(inp))} slug-ft^2): the propeller's "
            "spin momentum would be left out of the load. Enter the rpm (#515)")
    return rpm


def torque_from_hp(hp: float, rpm: float) -> float:
    """Engine torque (ft-lb) from horsepower and RPM: HP*33000/(2*pi*RPM)."""
    return hp * HP_TO_TORQUE / (2.0 * math.pi * rpm)


def takeoff_torque(inp: EngineInput) -> float:
    """TOTORQ for reciprocating engines."""
    return torque_from_hp(_required(inp.takeoff_hp, "takeoff_hp"),
                          _positive(inp.takeoff_rpm, "takeoff_rpm"))


def max_cont_torque(inp: EngineInput) -> float:
    """CONTTORQ for reciprocating engines."""
    return torque_from_hp(_required(inp.max_cont_hp, "max_cont_hp"),
                          _positive(inp.max_cont_rpm, "max_cont_rpm"))


def torque_factor(inp: EngineInput) -> float:
    """Torque multiplication factor used in 23.361(a)(2)."""
    if inp.is_turboprop:
        return TURBOPROP_TORQUE_FACTOR
    if inp.cylinders is None:
        raise ValueError("EngineInput.cylinders is required for a reciprocating engine")
    return reciprocating_torque_factor(inp.cylinders)


def _omega(rpm: float) -> float:
    """RPM -> rad/s."""
    return rpm * RPM_TO_RAD_S


def ideal_static_thrust(power_ft_lb_s: float, prop_diameter_in: float) -> float:
    """The most thrust a propeller disc can make from a shaft power, lb (#408).

    Momentum theory at V = 0 -- FLAPLOAD.BAS sub 500's own equation (Ref 1
    Appendix C; :func:`sloads.modules.flap._slipstream_velocity`),
    ``P = rho*A*(U1 - V)*(U1 + V)^2 / 4`` with ``T = rho*A*U1^2 / 2``, gives
    ``T = (2*rho*A*P^2)^(1/3)``. An ideal disc makes less thrust at every
    V > 0 and a real propeller less than the ideal, so no propeller of this
    diameter absorbing this power exceeds it at any speed.
    """
    area = math.pi * (prop_diameter_in / IN_PER_FT) ** 2 / 4.0
    return (2.0 * RHO_SL * area * power_ft_lb_s ** 2) ** (1.0 / 3.0)


def gyro_thrust(inp: EngineInput) -> Tuple[float, str, str]:
    """The thrust 23.371(b) / 25.371 combine with the gyro couples:
    ``(lb, label, note sentence)``, one owner for both conditions (#408).

    23.371(b) asks for **maximum continuous** thrust. With ``max_cont_hp``
    entered it is that power over VSF, bounded by :func:`ideal_static_thrust`
    -- P/V with no propeller efficiency has no ceiling at 60 kt (9,239 lb on
    the ATR's 13 ft disc, whose bound of 8,203 lb is delivered). Blank, it is ENGLOADS's
    printed arithmetic, ``max_engine_torque * omega / VSF`` (Ref 1 Appendix A,
    4484.7 lb, ``test_gyro_thrust_matches_manual``): take-off torque at
    eta = 1, labelled as what it is, and the note says when it exceeds the
    ideal-disc bound. A record with no propeller disc is not bounded.
    """
    omega_prop = _omega(_positive(inp.max_cont_rpm, "max_cont_rpm", zero_ok=True))
    dia = inp.prop_diameter_in
    if inp.max_cont_hp is not None:
        power = _positive(inp.max_cont_hp, "max_cont_hp") * FT_LB_S_PER_HP
        thrust = power / VSF
        if dia <= 0.0:
            return thrust, "Max continuous thrust (MCP at VSF)", (
                "Thrust is maximum-continuous power over VSF; the record has no "
                "propeller disc, so no ideal-disc bound applies. ")
        bound = ideal_static_thrust(power, dia)
        if thrust <= bound:
            return thrust, "Max continuous thrust (MCP, ideal-disc bound)", (
                f"Thrust is maximum-continuous power over VSF, "
                f"{format_value(thrust, 'lb')} lb, inside the ideal-disc bound "
                f"{format_value(bound, 'lb')} lb. ")
        return bound, "Max continuous thrust (MCP, ideal-disc bound)", (
            f"Thrust is the ideal-disc bound of maximum-continuous power, "
            f"{format_value(bound, 'lb')} lb: power over VSF "
            f"({format_value(thrust, 'lb')} lb) exceeds what the disc can make. ")
    power = _required(inp.max_engine_torque, "max_engine_torque") * omega_prop
    thrust = power / VSF
    label = "Thrust at VSF from max engine torque (ENGLOADS basis)"
    note = ("Thrust is ENGLOADS's max engine torque x max-continuous rpm over VSF "
            "at 100 % propeller efficiency")
    bound = ideal_static_thrust(power, dia) if dia > 0.0 else math.inf
    if thrust > bound:
        note += (f", above the ideal-disc bound {format_value(bound, 'lb')} lb; "
                 "enter max_cont_hp to bound it")
    return thrust, label, note + ". "


def _prop_inertia(inp: EngineInput) -> float:
    """IPROP -- propeller blade polar inertia about the shaft, slug-ft^2.

    Uses the measured ``prop_inertia`` when supplied; otherwise approximates the
    blades only (PROPWT - HUBWT) as thin rods, I = m*L^2/3 with the blade length
    taken as the prop radius. A hub heavier than the propeller it is part of
    would give the blades a negative weight and the engine a negative spin
    inertia, so it is refused by name with the other magnitudes (#364).
    """
    if inp.prop_inertia is not None:
        return _positive(inp.prop_inertia, "prop_inertia", zero_ok=True)
    prop_weight = _positive(inp.prop_weight_lb, "prop_weight_lb", zero_ok=True)
    # default: a blank hub weight is no hub: zero is legal here (zero_ok)
    hub_weight = _positive(inp.hub_weight_lb or 0.0, "hub_weight_lb", zero_ok=True)
    if hub_weight > prop_weight:
        raise ValueError(
            f"EngineInput.hub_weight_lb ({format_value(hub_weight)} lb) exceeds "
            f"prop_weight_lb ({format_value(prop_weight)} lb): the hub is part of "
            "the propeller, so the blades would weigh less than nothing (#364)")
    blade_weight = prop_weight - hub_weight
    radius_ft = _positive(inp.prop_diameter_in, "prop_diameter_in", zero_ok=True) / 2 / IN_PER_FT
    val = blade_weight / G * radius_ft ** 2 / 3
    return basic_trunc3(val)  # BASIC truncated to 3 decimals


def _rotor_inertia(rotor: Rotor) -> float:
    """IROTOR -- rotor polar inertia, slug-ft^2.

    Uses the rotor's measured ``inertia`` when supplied; otherwise approximates a
    solid disk, I = 0.5*m*r^2. Each is a magnitude, refused by name unless
    zero or positive (#364); the signed ``max_rpm`` alone carries the spin.
    """
    if rotor.inertia is not None:
        return _positive(rotor.inertia, "rotors[].inertia", zero_ok=True)
    radius_ft = _positive(rotor.diameter_in, "rotors[].diameter_in", zero_ok=True) / 2 / IN_PER_FT
    return 0.5 * _positive(rotor.weight_lb, "rotors[].weight_lb", zero_ok=True) / G * radius_ft ** 2


# --------------------------------------------------------------------------- #
# Individual FAR 23 conditions
# --------------------------------------------------------------------------- #

def condition_361_a1(inp: EngineInput) -> ConditionResult:
    """FAR 23.361(a)(1): limit takeoff torque + 75% limit maneuver vertical load.

    **Approved correction (AC 23-19A).** 23.361(c) directs the mean-torque factor
    to be applied to the limit engine torque considered under *all* of paragraph
    (a) -- this takeoff case included -- so the design torque is
    ``factor x mean takeoff torque`` (the same factor as (a)(2)). Amendment 23-26
    omitted the factor here, a non-conservative drafting error that yields lower
    loads; Amendment 23-45 restored it, and AC 23-19A directs applying it
    regardless of certification basis. McMaster's manual encodes the pre-23-45
    *unfactored* form (Appendix A prints 554.39 ft-lb for the IO-520-BB); this
    suite applies the correction (737.34 ft-lb) -- an approved, documented
    deviation from the oracle (``docs/20_theory/02_approved_corrections.md``
    §23.361(a)(1)).
    For a turbopropeller the result (1.25 x mean takeoff torque) is identical to
    25.361(a)(1)(i).
    """
    ppwt = combined_weight(inp)
    cg = combined_cg(inp)
    n75 = 0.75 * inp.limit_load_factor
    vload = n75 * ppwt
    factor = torque_factor(inp)
    base_torque = (_required(inp.max_engine_torque, "max_engine_torque") if inp.is_turboprop
                   else takeoff_torque(inp))
    torque = factor * base_torque
    return ConditionResult(
        title="Limit takeoff torque (factor x mean) with 75% limit maneuver vertical load factor",
        far_reference="23.361(a)(1)",
        values=[
            LoadValue("Vertical load factor", n75, key="vertical_load_factor"),
            LoadValue("Vertical down load", vload, "lb", key="fz_vertical"),
            *_applied_at(cg),
            LoadValue("Torque factor", factor, key="torque_factor"),
            LoadValue("Mean takeoff torque", base_torque, "ft-lb",
                      quantity=ENGINE_RATING, key="mean_takeoff_torque"),
            LoadValue("Engine mount torque", torque_sense(inp) * torque, "ft-lb",
                      key="mx_mount_torque"),
        ],
        note=(
            "Mean-torque factor applied to the takeoff case per AC 23-19A "
            "(23.361(c); Amdt 23-45 correction of the Amdt 23-26 omission). "
            "McMaster's manual leaves this case unfactored (554.39 ft-lb)."
        ),
    )


def condition_361_a2(inp: EngineInput) -> ConditionResult:
    """FAR 23.361(a)(2): factor x max continuous torque + 100% limit vertical load."""
    ppwt = combined_weight(inp)
    cg = combined_cg(inp)
    n100 = inp.limit_load_factor
    vload = n100 * ppwt
    factor = torque_factor(inp)
    base_torque = (_required(inp.cruise_torque, "cruise_torque") if inp.is_turboprop
                   else max_cont_torque(inp))
    torque = factor * base_torque
    return ConditionResult(
        title="Factor times max continuous torque with 100% limit maneuver vertical load factor",
        far_reference="23.361(a)(2)",
        values=[
            LoadValue("Vertical load factor", n100, key="vertical_load_factor"),
            LoadValue("Vertical down load", vload, "lb", key="fz_vertical"),
            *_applied_at(cg),
            LoadValue("Torque factor", factor, key="torque_factor"),
            LoadValue("Max continuous torque", base_torque, "ft-lb",
                      quantity=ENGINE_RATING, key="max_continuous_torque"),
            LoadValue("Engine mount torque", torque_sense(inp) * torque, "ft-lb",
                      key="mx_mount_torque"),
        ],
    )


def condition_363(inp: EngineInput) -> ConditionResult:
    """FAR 23.363: side load independent of other flight loads."""
    ppwt = combined_weight(inp)
    cg = combined_cg(inp)
    ny = max(inp.limit_load_factor / 3, 1.33)
    side_load = ny * ppwt
    return ConditionResult(
        title="Side load independent of other flight loads",
        far_reference="23.363(a)&(b)",
        values=[
            LoadValue("Vertical load factor", 0.0, key="vertical_load_factor"),
            LoadValue("Side load factor", ny, key="side_load_factor"),
            LoadValue("Side load", side_load, "lb", key="fy_side"),
            *_applied_at(cg),
        ],
    )


def condition_361_a3(inp: EngineInput) -> ConditionResult:
    """FAR 23.361(a)(3): turboprop propeller control malfunction (turboprop only).

    **Approved correction (AC 23-19A).** Paragraph (a)(3) is *"a limit engine
    torque corresponding to takeoff power and propeller speed, multiplied by a
    factor accounting for propeller control system malfunction"* (1.6 absent a
    rational analysis). That base "limit engine torque corresponding to takeoff
    power and propeller speed" is the same quantity as (a)(1), and 23.361(c)
    directs the mean-torque factor (1.25 turbopropeller) onto *all* limit engine
    torques considered under paragraph (a). The design torque is therefore
    ``1.6 x 1.25 x mean takeoff torque`` (= 2.0 x mean). Amendment 23-26 omitted
    the (c) factor here, a non-conservative drafting error (lower loads) that
    Amendment 23-45 restored; AC 23-19A directs applying it regardless of
    certification basis. McMaster's manual / ``ENGLOADS.BAS`` (``TTP=1.6*ENGTORQ``)
    encode the pre-23-45 form (1.6 x mean only), so this is an approved, documented
    deviation from the oracle -- the same correction already applied to
    ``condition_361_a1`` (``docs/20_theory/02_approved_corrections.md`` §23.361(a)(3)).
    """
    ppwt = combined_weight(inp)
    cg = combined_cg(inp)
    factor = torque_factor(inp)  # 1.25 turbopropeller (23.361(c))
    base_torque = _required(inp.max_engine_torque, "max_engine_torque")  # mean takeoff torque
    torque = TURBOPROP_MALFUNCTION_FACTOR * factor * base_torque
    vload = 1.0 * ppwt
    return ConditionResult(
        title="Turboprop propeller control malfunction",
        far_reference="23.361(a)(3)",
        values=[
            LoadValue("Vertical load factor", 1.0, key="vertical_load_factor"),
            LoadValue("Vertical down load", vload, "lb", key="fz_vertical"),
            *_applied_at(cg),
            LoadValue("Torque factor", factor, key="torque_factor"),
            LoadValue("Malfunction factor", TURBOPROP_MALFUNCTION_FACTOR, key="malfunction_factor"),
            LoadValue("Mean takeoff torque", base_torque, "ft-lb",
                      quantity=ENGINE_RATING, key="mean_takeoff_torque"),
            LoadValue("Engine mount torque", torque_sense(inp) * torque, "ft-lb",
                      key="mx_mount_torque"),
        ],
        note=(
            "Mean-torque factor (1.25) applied to the malfunction case per "
            "AC 23-19A (23.361(c); Amdt 23-45 correction of the Amdt 23-26 "
            "omission): torque = 1.6 x 1.25 x mean takeoff torque. McMaster's "
            "manual / ENGLOADS.BAS leave this 1.25 factor off (1.6 x mean only)."
        ),
    )


def condition_361_b1(inp: EngineInput) -> ConditionResult:
    """FAR 23.361(b)(1): torque from sudden engine stoppage (turboprop only)."""
    torq_total, values = _stoppage_torque(inp)
    values.extend(_applied_at(combined_cg(inp)))
    values.append(LoadValue("Engine mount torque",
                            _floored_torque(torq_total), "ft-lb",
                            key="mx_mount_torque"))
    return ConditionResult(
        title="Torque for sudden stoppage due to malfunction or structural failure",
        far_reference="23.361(b)(1)",
        values=values,
        note="Clockwise from pilot's view is positive. " + STOPPAGE_POINT_NOTE,
    )


def condition_371_b(inp: EngineInput) -> ConditionResult:
    """FAR 23.371(b): gyroscopic loads at max continuous RPM (turboprop only).

    The two gyroscopic moments -- the pitching moment Myy produced by the
    2.5 rad/s yaw rate and the yawing moment Mzz produced by the 1 rad/s pitch
    rate -- each act in either direction. FAR 23.371(b) requires the engine
    mount to sustain *all* combinations of these loads, so the four sign
    permutations of (Myy, Mzz) are each enumerated below, every one applied
    simultaneously with the steady 2.5g vertical load and the max-continuous
    thrust (which act in a single sense in every case).

    A sub-case's signs are the airplane's **rates** (yaw, pitch); the couples
    are those rates times the signed :func:`angular_momentum`, so a
    counter-rotating engine's sub-case ``k`` carries both couples reversed
    against a clockwise one's -- the same airplane state (note 53 D-53.6 as
    amended at #319).
    """
    tpitch = angular_momentum(inp)

    m_yaw = YAW_RATE * tpitch     # Myy due to 2.5 rad/s yaw
    m_pitch = PITCH_RATE * tpitch  # Mzz due to 1 rad/s pitch
    thrust, thrust_label, thrust_note = gyro_thrust(inp)
    vload = GYRO_VERTICAL_LOAD_FACTOR * combined_weight(inp)
    cg = combined_cg(inp)

    # Component magnitudes (the four loads to be combined).
    values = [
        LoadValue("Myy due to 2.5 rad/s yaw (+/-)", m_yaw, "ft-lb", key="myy_due_to_2_5_rad_s_yaw_pm"),
        LoadValue("Mzz due to 1 rad/s pitch (+/-)", m_pitch, "ft-lb", key="mzz_due_to_1_rad_s_pitch_pm"),
        LoadValue("Vertical 2.5g load", vload, "lb", key="fz_vertical_2_5g"),
        LoadValue(thrust_label, thrust, "lb", key="fx_thrust"),
        *_applied_at(cg),
    ]

    # Enumerate each load case the mount must be checked against: every sign
    # combination of the two gyroscopic moments. The vertical 2.5g load and the
    # max-continuous thrust (listed once above) are applied simultaneously in
    # every case, so only the varying signed moments are spelled out per case.
    for case, (syaw, spitch) in enumerate(GYRO_SIGNS, start=1):
        ytag = "+" if syaw > 0 else "-"
        ptag = "+" if spitch > 0 else "-"
        prefix = f"Case {case} ({ytag}Myy, {ptag}Mzz)"
        values.append(LoadValue(f"{prefix}: Myy", syaw * m_yaw, "ft-lb",
                                key=gyro_key(case, "myy")))
        values.append(LoadValue(f"{prefix}: Mzz", spitch * m_pitch, "ft-lb",
                                key=gyro_key(case, "mzz")))

    return ConditionResult(
        title="Gyroscopic loads on engine mount at max continuous RPM",
        far_reference="23.371(b)",
        values=values,
        note=(
            "FAR 23.371(b) requires all four load cases above to be assessed: "
            "every sign combination of the gyroscopic pitching (Myy) and yawing "
            "(Mzz) moments, each combined with the 2.5g vertical load and the "
            "thrust acting simultaneously. "
            + thrust_note + gyro_point_note("2.5g vertical load")
        ),
    )


# --------------------------------------------------------------------------- #
# Optional FAR 25 supplemental conditions (turbopropeller installations)
# --------------------------------------------------------------------------- #
# An *additive* superset selected by the Part 25 basis (``Project.is_part25``,
# design note 80). Listed in ``sloads.basis.PART25_ROWS``. The FAR 23 core
# above is untouched and stays oracle-locked; these append on top. Ported from
# 14 CFR 25.361 / 25.371 (see ``reference/14CFR_Part25_engine_torque.md``).
#
# Scope: turbopropeller engines only. 25.361(a)(2) defines a limit-torque factor
# only for turbopropeller (1.25 x mean torque) and "other turbine engines"
# (= max accelerating torque); it is silent on reciprocating engines, and this
# tool's mass/gyro math is propeller-centric. No McMaster worked example exists
# for Part 25, so these are formula-closure checked, not locked to a printed
# figure (the LANDLOAD precedent).
#
# *Reduced to the non-duplicative cases only.* After the AC 23-19A correction to
# 23.361(a)(1) (which factors the takeoff torque), the FAR 25 torque cases
# 25.361(a)(1)(i)/(ii)/(iii) became bit-for-bit duplicates of the corrected
# 23.361(a)(1)/(a)(2)/(a)(3) for a turbopropeller, so they were removed. What
# remains is genuinely additive over the FAR 23 set:
#   - 25.361(a)(3)(ii) maximum engine acceleration torque -- no FAR 23 analog;
#   - 25.361(a)(3)(i) sudden stoppage combined with a simultaneous 1g vertical
#     load (23.361(b)(1) reports the torque alone);
#   - 25.371 gyroscopic loads using the project's A2 limit load factor for the
#     simultaneous vertical (23.371(b) uses the fixed 2.5g of the oracle).
# These stay behind the opt-in flag (off for any GA/oracle run) so the FAR 23
# Appendix A/B outputs are unchanged -- making them unconditional would alter the
# Appendix B turboprop case count and gyro vertical, breaking oracle-lock.


def _stoppage_torque(inp: EngineInput) -> Tuple[float, List[LoadValue]]:
    """Signed sudden-stoppage spin torque (ft-lb, clockwise positive) + the
    per-rotor inertia detail.

    The engine's :func:`spin_momentum` at take-off rpm shed over
    ``stop_time_s`` (ENGLOADS.BAS 853-926). The one copy, read by 23.361(b)(1)
    and the FAR 25 sudden-deceleration case alike (#332 retired the inline
    duplicate 23.361(b)(1) kept).
    """
    dt = _required(inp.stop_time_s, "stop_time_s")
    torq = spin_momentum(inp, _prop_rpm(inp, "takeoff_rpm")) / dt
    detail = [LoadValue("Ixx propeller", _prop_inertia(inp), "slug-ft^2", key="ixx_propeller")]
    detail.extend(LoadValue(f"Ixx rotor({i})", _rotor_inertia(rotor), "slug-ft^2",
                            key=f"ixx_rotor_{i}")
                  for i, rotor in enumerate(inp.rotors, start=1))
    detail.append(LoadValue("Time to stop", dt, "s", key="time_to_stop"))
    return torq, detail


def condition_25_361_a3i(inp: EngineInput) -> ConditionResult:
    """FAR 25.361(a)(3)(i): sudden engine deceleration (stoppage) torque at 1g.

    Same stoppage torque as 23.361(b)(1), but FAR 25 applies it simultaneously
    with 1g level flight loads.
    """
    ppwt = combined_weight(inp)
    cg = combined_cg(inp)
    torq_total, detail = _stoppage_torque(inp)
    values = list(detail)
    values.extend([
        LoadValue("Vertical load factor", 1.0, key="vertical_load_factor"),
        LoadValue("Vertical down load", 1.0 * ppwt, "lb", key="fz_vertical"),
        *_applied_at(cg),
        LoadValue("Engine mount torque", _floored_torque(torq_total),
                  "ft-lb", key="mx_mount_torque"),
    ])
    return ConditionResult(
        title="Sudden engine deceleration (stoppage) torque with 1g level flight loads",
        far_reference="25.361(a)(3)(i)",
        values=values,
        note="Clockwise from pilot's view is positive.",
    )


def condition_25_361_a3ii(inp: EngineInput) -> ConditionResult:
    """FAR 25.361(a)(3)(ii): maximum engine acceleration torque at 1g.

    Uses the supplied ``max_accel_torque``; if none is given it falls back to the
    max engine torque and the condition is flagged so the assumption is visible.
    """
    ppwt = combined_weight(inp)
    cg = combined_cg(inp)
    defaulted = inp.max_accel_torque is None
    accel_torque = (_required(inp.max_engine_torque, "max_engine_torque") if inp.max_accel_torque is None
                    else _positive(inp.max_accel_torque, "max_accel_torque"))
    note = ""
    if defaulted:
        note = "Max accelerating torque defaulted to max engine torque (no separate value supplied)."
    return ConditionResult(
        title="Maximum engine acceleration torque with 1g level flight loads",
        far_reference="25.361(a)(3)(ii)",
        values=[
            LoadValue("Vertical load factor", 1.0, key="vertical_load_factor"),
            LoadValue("Vertical down load", 1.0 * ppwt, "lb", key="fz_vertical"),
            *_applied_at(cg),
            LoadValue("Max accelerating torque", accel_torque, "ft-lb",
                      quantity=ENGINE_RATING, key="max_accelerating_torque"),
            LoadValue("Engine mount torque", torque_sense(inp) * accel_torque, "ft-lb",
                      key="mx_mount_torque"),
        ],
        note=note,
    )


def condition_25_371(inp: EngineInput) -> ConditionResult:
    """FAR 25.371: gyroscopic loads at max continuous RPM (turbopropeller).

    25.371 derives the body pitch/yaw rates from the maneuver/gust/ground
    conditions of 25.331/341/349/351/473/479/481 -- which this tool does not
    solve. As a conservative initial-concept stand-in the fixed FAR 23.371(b)
    rates (2.5 rad/s yaw, 1 rad/s pitch) are used: anything heavier than a light
    GA single maneuvers slower, so these bound the maneuver-derived rates and the
    gyro moment (linear in body rate) is over-estimated. The simultaneous vertical
    load uses the project's actual A2 limit load factor (25.333(b)) rather than the
    fixed 2.5g, so it is not under-conservative when A2 > 2.5.
    """
    tpitch = angular_momentum(inp)

    # Fixed FAR 23.371(b) stand-in rates -- the moment is ALWAYS computed at these
    # (D-2: keep the fixed stand-in). Declared concept rates, if any, only drive the
    # under-prediction guard below; they do not change m_yaw/m_pitch.
    m_yaw = YAW_RATE * tpitch
    m_pitch = PITCH_RATE * tpitch
    thrust, thrust_label, thrust_note = gyro_thrust(inp)
    vload = inp.limit_load_factor * combined_weight(inp)
    cg = combined_cg(inp)

    values = [
        LoadValue("Myy due to 2.5 rad/s yaw (+/-)", m_yaw, "ft-lb", key="myy_due_to_2_5_rad_s_yaw_pm"),
        LoadValue("Mzz due to 1 rad/s pitch (+/-)", m_pitch, "ft-lb", key="mzz_due_to_1_rad_s_pitch_pm"),
        LoadValue("Vertical limit-load (A2) load", vload, "lb", key=FZ_VERTICAL_A2),
        LoadValue(thrust_label, thrust, "lb", key="fx_thrust"),
        *_applied_at(cg),
    ]
    for case, (syaw, spitch) in enumerate(GYRO_SIGNS, start=1):
        ytag = "+" if syaw > 0 else "-"
        ptag = "+" if spitch > 0 else "-"
        prefix = f"Case {case} ({ytag}Myy, {ptag}Mzz)"
        values.append(LoadValue(f"{prefix}: Myy", syaw * m_yaw, "ft-lb",
                                key=gyro_key(case, "myy")))
        values.append(LoadValue(f"{prefix}: Mzz", spitch * m_pitch, "ft-lb",
                                key=gyro_key(case, "mzz")))

    note = (
        "Conservative concept stand-in: fixed FAR 23.371(b) rates (2.5 rad/s "
        "yaw, 1 rad/s pitch) used in lieu of the 25.371 maneuver-derived rates; "
        "valid while the concept's actual rates stay at or below these. All four "
        "sign combinations of Myy/Mzz are combined with the A2 vertical load and "
        "thrust acting simultaneously. "
        + thrust_note + gyro_point_note("A2 vertical load")
    )

    # Guard: if the concept declares a real 25.371 body rate above the fixed
    # stand-in, the gyro moment (linear in body rate) is under-predicted at the
    # stand-in rate. Warn so the non-conservative case cannot pass silently; the
    # reported moment is unchanged (advisory rates, not a re-derivation).
    exceed = []
    if inp.design_yaw_rate_rad_s is not None and inp.design_yaw_rate_rad_s > YAW_RATE:
        # The declared rate and 23.371(b)'s are echoed as entered/stated (rad/s has no row).
        rates = f"yaw {inp.design_yaw_rate_rad_s:g} > {YAW_RATE:g} rad/s"  # note 65 exempt: an entered value's echo
        exceed.append(f"{rates} (Myy x{format_value(inp.design_yaw_rate_rad_s / YAW_RATE)})")
    if inp.design_pitch_rate_rad_s is not None and inp.design_pitch_rate_rad_s > PITCH_RATE:
        rates = (f"pitch {inp.design_pitch_rate_rad_s:g} > {PITCH_RATE:g} "  # note 65 exempt: an entered value's echo
                 "rad/s")
        exceed.append(f"{rates} (Mzz x{format_value(inp.design_pitch_rate_rad_s / PITCH_RATE)})")
    if exceed:
        note = (
            "WARNING -- gyroscopic loads UNDER-PREDICTED: declared concept rate(s) "
            + "; ".join(exceed)
            + " exceed the fixed FAR 23.371(b) stand-in, so Myy/Mzz here are "
            "non-conservative (moment is linear in body rate). Scale by the rate "
            "ratio(s) above, or solve the 25.371 maneuver-derived rates. " + note
        )

    return ConditionResult(
        title="Gyroscopic loads on engine mount at max continuous RPM",
        far_reference="25.371",
        values=values,
        note=note,
    )


def run_far25(inp: EngineInput) -> List[ConditionResult]:
    """Optional FAR 25 supplemental engine cases. Turbopropeller only; empty otherwise.

    Only the cases that are *not* duplicated by the corrected FAR 23 set: sudden
    stoppage with a simultaneous 1g vertical, maximum engine acceleration torque
    (no FAR 23 analog), and the A2-vertical gyroscopic case. The FAR 25 torque
    cases 25.361(a)(1)(i)/(ii)/(iii) were removed as exact duplicates of the
    corrected 23.361(a)(1)/(a)(2)/(a)(3).
    """
    if not inp.is_turboprop:
        return []
    return [replace(cond, load_type=load_types.get(load_type).key)
            for load_type, cond in _typed_far25(inp)]


def _typed_far25(inp: EngineInput) -> List[Tuple[str, ConditionResult]]:
    """:func:`run_far25`'s conditions, each beside its load type."""
    if not inp.is_turboprop:
        return []
    return [
        ("SUDDEN DECELERATION", condition_25_361_a3i(inp)),
        ("MAXIMUM ACCELERATION", condition_25_361_a3ii(inp)),
        ("GYROSCOPIC 25", condition_25_371(inp)),
    ]


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #

def run_all(inp: EngineInput, *, part25: bool = False) -> List[ConditionResult]:
    """Evaluate every applicable FAR 23 condition for the given input.

    On the Part 25 basis (``part25``, the caller's ``Project.is_part25``) the
    FAR 25 cases (turbopropeller only) are appended after the FAR 23 set; the FAR 23 conditions themselves are
    unchanged either way.
    """
    # Each names its load type (#516): the class a renderer states is the load
    # type's, and a condition that names none is refused there.
    return [replace(cond, load_type=load_types.get(load_type).key)
            for load_type, cond in _typed(inp, part25=part25)]


def _typed(inp: EngineInput, *, part25: bool) -> List[Tuple[str, ConditionResult]]:
    """:func:`run_all`'s conditions, each beside its load type: the key of its
    row in ``sloads.load_types`` (design note 90 D-90.3), named here where the
    condition is chosen and never read back from its regulation reference."""
    results = [
        ("TAKEOFF TORQUE", condition_361_a1(inp)),
        ("MAX CONTINUOUS TORQUE", condition_361_a2(inp)),
        ("SIDE LOAD ENGINE", condition_363(inp)),
    ]
    if inp.is_turboprop:
        results.append(("PROPELLER MALFUNCTION", condition_361_a3(inp)))
        results.append(("SUDDEN STOPPAGE", condition_361_b1(inp)))
        results.append(("GYROSCOPIC", condition_371_b(inp)))
    if part25:
        results.extend(_typed_far25(inp))
    return results


#: The gyroscopic sign combinations in sub-case order: sub-case ``k`` is
#: ``GYRO_SIGNS[k - 1]``, the signs of the airplane's ``(yaw, pitch)`` rates --
#: the same state on every engine, since the couples are those rates times the
#: signed :func:`angular_momentum` (design note 66 D-66.4a, #319).
GYRO_SIGNS: Tuple[Tuple[int, int], ...] = ((+1, +1), (+1, -1), (-1, +1), (-1, -1))


def split_gyro(cond: ConditionResult) -> List[ConditionResult]:
    """One condition per gyroscopic sign combination (design note 66, D-66.8/Q7).

    23.371(b) and 25.371 publish their four ``(±Myy, ±Mzz)`` combinations inside
    one :class:`ConditionResult`; every other condition is returned as it is.
    Each combination is a physical load case the mount is checked against, so
    each is delivered as its own condition -- its own title, and in
    :func:`run` its own ``EM`` id -- carrying the shared magnitudes, vertical,
    thrust and point, and only its own signed pair (``gyro_key(k, ...)``).
    Before #286 the four shared one id and the render boundary suffixed it
    ``a``-``d``, which no solver subcase could be numbered from.
    """
    subs = sorted({p[0] for p in (parse_gyro_key(v.key) for v in cond.values) if p})
    if not subs:
        return [cond]
    shared = [v for v in cond.values if parse_gyro_key(v.key) is None]
    out: List[ConditionResult] = []
    for k in subs:
        own = [v for v in cond.values if (parse_gyro_key(v.key) or (None,))[0] == k]
        tag = own[0].label.split(":")[0].strip() if own else f"Case {k}"
        out.append(ConditionResult(
            title=f"{cond.title} — {tag}", far_reference=cond.far_reference,
            values=shared + own, note=cond.note))
    return out


def mount_conditions(inp: EngineInput, *, part25: bool = False) -> List[ConditionResult]:
    """The engine's **delivered** conditions: :func:`run_all` with each
    gyroscopic condition split into its four sign combinations (:func:`split_gyro`).

    The one list :func:`run` mints ids over and the report slices per engine,
    so the two can never count an engine's conditions differently. ``run_all``
    stays the packed, oracle-shaped calc the Appendix B tests read.
    """
    return [c for _, c in mount_cases(inp, part25=part25)]


def mount_cases(inp: EngineInput, *, part25: bool = False) -> List[Tuple[str, ConditionResult]]:
    """:func:`mount_conditions`, each beside its load type; a gyroscopic sign
    combination is its parent condition's type."""
    return [(key, c) for key, cond in _typed(inp, part25=part25) for c in split_gyro(cond)]


# --------------------------------------------------------------------------- #
# Project entry point + registration
# --------------------------------------------------------------------------- #

MODULE_NAME = "engine"


def run(project: Project) -> ModuleResult:
    """Run the engine-mount module against a :class:`Project`.

    Evaluates the FAR 23 conditions for **every** engine in ``project.engines``
    and concatenates them into one :class:`ModuleResult`. With a single engine the
    output is identical to evaluating that engine alone; with two or four
    (wing-mounted) engines each condition's title is prefixed with the engine's
    designation so the per-engine groups stay distinct. ``run_all`` remains the
    direct ``EngineInput`` -> conditions function used by the calc tests.
    """
    if not project.engines:
        raise MissingInputError("Project has no engines for the engine module")

    single = len(project.engines) == 1
    # Two bands, so an id names one condition on either certification basis: in
    # one sequence the first engine's Part 25 cases pushed every later engine's
    # Part 23 ids along (design note 87 D-87.1, #482). The list order is
    # unchanged: engine by engine, as the per-engine slices count it (D-87.2).
    part23, part25 = CaseIdAllocator(), CaseIdAllocator()
    part25.seed("engine_mount", ENGINE_BAND_PART25)
    conditions: List[ConditionResult] = []
    resolved = resolved_engines(project)
    # Minted for the whole installation, not per engine: a tag is unique or it
    # is not, and that is a property of the set (#241).
    tags = engine_tags(resolved)
    for i, eng in enumerate(resolved, start=1):
        for load_type, cond in mount_cases(eng, part25=project.is_part25):
            # Each gyroscopic sign combination is its own condition here and
            # mints its own EM- id (design note 66 Q7, #286); the render-time
            # a/b/c/d suffix it replaced could not be numbered as a subcase.
            # The tag goes on before the id is minted, so the ``condition`` the
            # load-case index prints is the engine's own (#241). Minting first
            # gave a twin's two mounts one condition string under two ids -- an
            # index that cannot say which engine ``EM-04`` is, which is the same
            # defect the applied file had and not a separate one.
            title = cond.title if single else f"[{tags[i - 1]}] {cond.title}"
            allocator = part25 if is_part25_reference(cond.far_reference) else part23
            ref = CaseRef(
                case_id=allocator.next_id("engine_mount"),
                component="engine_mount",
                condition=title,
                far_reference=cond.far_reference,
                load_type=load_types.get(load_type).key,
            )
            cond.case_ref = ref
            if not single:
                cond = ConditionResult(  # noqa: PLW2901  -- the tagged copy replaces the per-engine result
                    title=title,
                    far_reference=cond.far_reference,
                    values=cond.values,
                    note=cond.note,
                    case_ref=ref,
                )
            conditions.append(cond)
    return ModuleResult(module=MODULE_NAME, conditions=conditions)


register(MODULE_NAME, run)

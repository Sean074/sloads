"""Unit-system conversion at the input/output boundary.

The calculation core (:mod:`sloads.modules.engine`) works exclusively in the
Imperial units of the original ENGLOADS.BAS, so it reproduces the FAR 23 LOADS
manual's worked examples within tolerance. To offer SI input/output without
touching that physics, this module converts:

* SI **inputs** -> Imperial, before a run (:func:`to_imperial`), and
* Imperial **results** -> SI, for display/report (:func:`convert_results`).

Imperial is the canonical internal system; SI is purely a presentation choice.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace
from enum import Enum
from typing import Any, Dict, List, NamedTuple, Optional, Sequence, Tuple

from .models import ConditionResult, EngineInput, LoadValue


class UnitSystem(str, Enum):
    IMPERIAL = "imperial"
    SI = "si"


# --------------------------------------------------------------------------- #
# Base factors for the *deliverable* dimensions (M4-20). Named, and derived from
# each other where they are dimensionally related, so a moment factor can never
# drift out of step with the force and length factors it is the product of --
# which is the invariant the sbeam deck's correctness rests on (D-19).
# --------------------------------------------------------------------------- #
LBF_TO_N = 4.4482216152605       # pound-force -> newton (exact, NIST)
IN_TO_MM = 25.4                  # inch -> millimetre (exact)
FT_TO_M = 0.3048                 # foot -> metre (exact)
PSI_TO_KPA = 6.894757            # lb/in^2 -> kilopascal

# Moments are force x length, and are computed as such rather than quoted, so
# the identity holds exactly in every unit set (see ``deliverable_units``).

LB_IN_TO_N_M = LBF_TO_N * (IN_TO_MM / 1000.0)    # lb-in -> N*m  (0.112984829...)
LB_IN_TO_N_MM = LBF_TO_N * IN_TO_MM              # lb-in -> N*mm (solver set)
FT_LB_TO_N_M = LBF_TO_N * FT_TO_M                # ft-lb -> N*m
# Pressure is force / length^2, and the solver set's length is the millimetre, so
# its stress unit is N/mm^2 = MPa -- *not* the kPa a human-readable deliverable
# uses (M4-20 step 4). Same D-19 argument as the moment: a deck in N and mm whose
# pressures are kPa is wrong by 1000x, silently.
PSI_TO_MPA = LBF_TO_N / (IN_TO_MM ** 2)          # lb/in^2 -> N/mm^2 (solver set)

# --------------------------------------------------------------------------- #
# Mass (step C2, plan 12 decision C-5) -- the one channel whose Imperial factor
# is NOT 1.0, and deliberately so.
# --------------------------------------------------------------------------- #
# A ``CONM2`` card carries **mass**, and the weight database stores **weight**
# (lb) -- so this channel's job is the division by g that every other channel
# never has to do. There is no such thing as an "Imperial identity" here,
# because the suite has no canonical mass unit to be identical to: the canonical
# quantity is a pound of *force*, and a consistent Imperial deck (lbf, in, s)
# measures mass in lbf*s^2/in. Hence the factor below, and hence this block is
# exempt from the all-1.0 rule the other dimensions follow (which is why
# ``test_imperial_is_the_all_one_identity`` enumerates its dimensions explicitly
# rather than sweeping every field).
#
# One standard gravity, expressed in each deck's length unit -- *derived*, not
# quoted twice, so ``force / (mass x length)`` comes out to the same number in
# both systems **exactly**. That equality is this channel's dimensional identity,
# the mass analogue of ``moment == force x length`` (D-19), and quoting
# 386.088 alongside 9806.65 would break it in the eighth digit for no reason.
#
# This is ISO 80000 standard gravity (9.80665 m/s^2 -> 386.0886 in/s^2), which
# differs by 1.5e-6 relative from ``constants.G`` (32.174 ft/s^2 = 386.088
# in/s^2), the rounded figure the ported calc uses. The difference is deliberate
# and confined to this channel: ``constants.G`` is oracle-bearing and must not
# move, while a CONM2 deck has no oracle and should carry the exact standard.
G_MM_S2 = 9806.65                # standard gravity in mm/s^2 (exact, ISO 80000)
G_IN_S2 = G_MM_S2 / IN_TO_MM     # ... the same gravity in in/s^2 (386.0886)

#: lb (weight) -> lbf*s^2/in (mass), the consistent Imperial deck unit ("slinch").
LB_TO_SLINCH = 1.0 / G_IN_S2
#: lb (weight) -> tonne (= N*s^2/mm), the consistent SI solver deck unit.
LB_TO_TONNE = LBF_TO_N / G_MM_S2

# Mass moment of inertia is mass x length^2, computed as such for the same
# reason moments are: the identity then holds exactly in every set. The database
# stores it as lb-in^2 (a *weight* basis, matching the item weights).
LB_IN2_TO_SLINCH_IN2 = LB_TO_SLINCH                      # lb-in^2 -> lbf*s^2*in
LB_IN2_TO_TONNE_MM2 = LB_TO_TONNE * (IN_TO_MM ** 2)      # lb-in^2 -> tonne*mm^2
# Human-channel mass: the units a weights report reads in, not a deck.
LB_TO_KG = 0.45359237                                    # lb -> kg (exact)
LB_IN2_TO_KG_M2 = LB_TO_KG * (IN_TO_MM / 1000.0) ** 2    # lb-in^2 -> kg*m^2
# The remaining human-channel factors, each named once and derived from the base
# ones where the dimension is a product of them (rule 3: one owner per factor).
FT2_TO_M2 = FT_TO_M ** 2                                 # ft^2 -> m^2 (0.09290304)
IN2_TO_M2 = (IN_TO_MM / 1000.0) ** 2                     # in^2 -> m^2 (6.4516e-4)
# lb/ft^2 (wing loading, dynamic pressure) -> kPa, derived: lbf/ft^2 in N/m^2,
# over 1000. Same dimension as ``pressure``; a second row because the Imperial
# unit string differs and the factor must live in exactly one place (#232).
PSF_TO_KPA = LBF_TO_N / FT2_TO_M2 / 1000.0               # lb/ft^2 -> kPa (0.04788...)
HP_TO_KW = 0.745699872                                   # hp -> kW (exact, NIST)
# A slug is lbf*s^2/ft, so slug*ft^2 = lbf*ft*s^2 and kg*m^2 = N*m*s^2: the
# inertia factor *is* the torque factor (1.3558179483314), and is written so.
SLUG_FT2_TO_KG_M2 = FT_LB_TO_N_M                         # slug-ft^2 -> kg*m^2
# --------------------------------------------------------------------------- #
# What counts as a structural load (one owner, design note 48 OR-83)
# --------------------------------------------------------------------------- #
#: The unit strings whose values are structural loads — forces, moments and
#: design pressures — as opposed to the lengths, masses, inertias, areas, speeds,
#: angles and dimensionless load factors a condition also publishes. Both the
#: canonical Imperial strings the modules emit and the SI strings
#: :func:`convert_results` may produce.
#:
#: This lived in ``report/render.py`` until note 48, where the limit/ultimate
#: boundary was its only consumer. It has two now — the render boundary and
#: :func:`sloads.safety_factors.prescribes_factor`, which decides whether a
#: condition prescribes a safety factor at all — and a rule with two consumers
#: gets one owner (CLAUDE.md rule 3). ``units.py`` owns unit vocabulary, so it
#: owns this.
LOAD_UNITS = {
    "lb",        # force (lbf); a *weight* uses quantity="mass" and is excluded below
    "ft-lb",     # moment / torque
    "lb-in",     # moment (root bending/torsion, pitching moment)
    "lb/in^2",   # control-surface / tab / tail design pressure
    "N",         # SI force
    "N·m",       # SI moment (human-readable deliverables)
    "N·mm",      # SI moment (sbeam solver deck -- consistent N/mm set, M4-20 D-19)
    "kPa",       # SI design pressure
    "MPa",       # SI design pressure (sbeam solver deck -- N/mm^2, M4-20 D-19)
}


#: Quantity hints whose values are **not** structural loads, whatever their unit
#: string says — the producer's declaration that overrides :data:`LOAD_UNITS`.
#:
#: ``"mass"`` was the first: a weight is reported in ``"lb"``, which is also the
#: unit of a force, and only the producer knows which it minted.
#:
#: ``"characteristic"`` is the second (#170, note 48 §1.2/§2.4). A property of a
#: *machine* can carry load dimension without being a load the structure has to
#: sustain: ENGLOADS publishes the engine's own **mean takeoff torque** in
#: ``ft-lb`` beside the mount torque derived from it, and the unit string cannot
#: tell them apart. 14 CFR 23.303's factor has no meaning applied to a powerplant
#: rating — the factored quantity is the *design* torque, which the same condition
#: publishes separately — so the characteristic takes no ``SF`` cell and no
#: ``-ULT`` marker. It is a declaration by the producer for the same reason
#: ``"mass"`` is: the unit is not the question.
#:
#: ``"diagnostic"`` is the third (review 2026-09-04 R-8, the same finding's second
#: half). ``balance`` publishes its **pre-closure residual** force and moment so a
#: reader can judge how well the case closed before the residual was distributed.
#: They are a statement about the *solution's quality*, not loads the airframe
#: carries — the closed case is what it carries, and these are what is left over —
#: so factoring one, or marking it ``-ULT``, states a design quantity where there is
#: none. The percentage forms beside them were never in load units and so were never
#: affected, which is how the pair came to be marked inconsistently.
#:
#: **Not the same test as a dimension hint.** ``report.content._load_dimension``
#: and :data:`_SI_BY_QUANTITY` test ``"mass"`` alone, deliberately — they answer
#: "which SI dimension does this convert by", and a characteristic converts by its
#: unit string like any other torque (``ft-lb`` → ``N·m``). Load-ness and
#: dimensional ambiguity are two questions about one field; only this set answers
#: the first.
NON_LOAD_QUANTITIES = frozenset({"mass", "characteristic", "diagnostic"})


def is_load_unit(units: str, quantity: str = "") -> bool:
    """True if a value in these ``units`` is a structural load.

    A bare ``"lb"`` is pounds-force (a load) unless ``quantity == "mass"`` (a
    weight). Wing loading (``lb/ft^2``), positions (``in``), inertias, areas,
    speeds and angles are not loads.

    The unit alone is not sufficient and was the defect (#170): a producer that
    knows its value is not a load says so with a
    :data:`NON_LOAD_QUANTITIES` hint, and that declaration wins. ENGLOADS' mean
    takeoff torque in ``ft-lb`` is the case that earned it — an engine rating read
    as a structural load and carried a 1.5 that means nothing applied to it.
    """
    if quantity in NON_LOAD_QUANTITIES:
        return False
    return units in LOAD_UNITS



# --------------------------------------------------------------------------- #
# The human-channel SI table -- THE owner of every Imperial -> SI display factor
# (conventions finding (d), 2026-08-17). One row per physical dimension:
# ``(Imperial -> SI factor, SI label)``. Every table below that a caller reads
# (``SI_PER_IMPERIAL``, ``UNIT_LABELS``, ``_RESULT_TO_SI``, ``_SI_BY_QUANTITY``,
# ``_SCALAR_TO_SI``, ``_KIND_FACTORS``) is a *view* of this one, keyed the way
# its call site needs (by input kind, by result unit string, by JSON kind).
# A factor therefore exists in exactly one place; ``tests/test_units.py``
# asserts the views agree with the owner.
# --------------------------------------------------------------------------- #
class SIDimension(NamedTuple):
    factor: float   # multiply Imperial -> SI; divide SI -> Imperial
    label: str      # SI unit label


HUMAN_SI: Dict[str, SIDimension] = {
    "mass": SIDimension(LB_TO_KG, "kg"),                     # lb (mass) -> kg
    "force": SIDimension(LBF_TO_N, "N"),                     # lbf -> N
    "length_in": SIDimension(IN_TO_MM, "mm"),                # in -> mm
    "area_sqft": SIDimension(FT2_TO_M2, "m²"),               # ft^2 -> m^2
    "area_sqin": SIDimension(IN2_TO_M2, "m²"),               # in^2 -> m^2
    "torque": SIDimension(FT_LB_TO_N_M, "N·m"),              # ft-lb -> N·m
    "moment_in": SIDimension(LB_IN_TO_N_M, "N·m"),           # lb-in -> N·m
    "pressure": SIDimension(PSI_TO_KPA, "kPa"),              # lb/in^2 -> kPa
    # lb/ft^2 is a *state* (wing loading, dynamic pressure), never a delivered
    # load, and the unit string is what :func:`is_load_unit` discriminates on --
    # so its SI label is kN/m² (the same magnitude as kPa) rather than the
    # design-pressure load label "kPa", exactly as lb/ft^2 is not lb/in^2 (#232).
    "pressure_psf": SIDimension(PSF_TO_KPA, "kN/m²"),        # lb/ft^2 -> kN/m²
    "velocity_fps": SIDimension(FT_TO_M, "m/s"),             # ft/s -> m/s
    "power": SIDimension(HP_TO_KW, "kW"),                    # hp -> kW
    "inertia_slugft2": SIDimension(SLUG_FT2_TO_KG_M2, "kg·m²"),  # slug-ft^2 -> kg·m^2
    "inertia_lbin2": SIDimension(LB_IN2_TO_KG_M2, "kg·m²"),  # lb-in^2 -> kg·m^2
}


def _view(**alias: str) -> Dict[str, Tuple[float, str]]:
    """A ``{key: (factor, SI label)}`` view of :data:`HUMAN_SI` under new keys."""
    return {key: (HUMAN_SI[dim].factor, HUMAN_SI[dim].label) for key, dim in alias.items()}


# --------------------------------------------------------------------------- #
# Scalar conversion factors (engine-input kinds)
# --------------------------------------------------------------------------- #
# One Imperial unit equals this many SI units (multiply Imperial -> SI; divide
# SI -> Imperial). ``inertia_lbin2`` is a distinct mass-basis inertia, not a
# duplicate of ``inertia``.
_INPUT_KIND = {
    "weight": "mass", "length": "length_in", "torque": "torque", "power": "power",
    "inertia": "inertia_slugft2", "area_sqft": "area_sqft", "inertia_lbin2": "inertia_lbin2",
    # ``force`` is an entered *load*, lbf -> N, and is deliberately not
    # ``weight`` (lb mass -> kg): the two differ by g and conflating them is the
    # units defect this table exists to prevent. First needed by the entered
    # engine thrust (``EngineInput.thrust_lb``, backlog #10).
    "force": "force",
    # An entered *moment* (lb-in -> N·m). Distinct from ``torque`` (ft-lb), which
    # is the engine channel; first needed by the entered unbalanced wing moment
    # (``WingCase.unbal_moment``) when the oracle GUI's generic renderer had to
    # answer "what unit is this?" for every field rather than per call site.
    "moment": "moment_in",
}
SI_PER_IMPERIAL: Dict[str, float] = {k: HUMAN_SI[d].factor for k, d in _INPUT_KIND.items()}

# Display units for each "kind", by system. One unit per physical dimension
# (Phase G0): length -> in/mm, area -> ft²/m². The SI labels are the owner's.
UNIT_LABELS = {
    UnitSystem.IMPERIAL: {
        "weight": "lb", "length": "in", "torque": "ft-lb", "power": "hp", "inertia": "slug-ft²",
        "area_sqft": "ft²", "inertia_lbin2": "lb-in²", "force": "lbf", "moment": "lb-in",
    },
    UnitSystem.SI: {k: HUMAN_SI[d].label for k, d in _INPUT_KIND.items()},
}

# Conversion for result quantities, keyed by the Imperial ``units`` string a
# LoadValue carries. Value: (Imperial->SI factor, SI unit label). Units not
# listed (dimensionless "", "s", RPM, "deg") are system-independent and pass
# through. Note: a bare "lb" here is pounds-*force* (a load -> N); a *weight* in
# pounds-*mass* must instead set ``LoadValue.quantity = "mass"`` (see below), so
# the same "lb" label maps to kg, not N.
_RESULT_TO_SI = _view(**{
    "lb": "force",                  # lbf -> N (force/load)
    "in": "length_in",              # in -> mm (position)
    "in^2": "area_sqin",            # in^2 -> m^2 (surface area)
    "ft-lb": "torque",              # ft-lb -> N·m (moment/torque)
    "lb-in": "moment_in",           # lb-in -> N·m (root bending/torsion, pitching moment)
    "lb/in^2": "pressure",          # lb/in^2 -> kPa (design pressure)
    "slug-ft^2": "inertia_slugft2",  # slug-ft^2 -> kg·m^2 (inertia)
    "lb-in^2": "inertia_lbin2",     # lb-in^2 -> kg·m^2 (inertia, mass basis)
    # Three rows the SI report review found missing (#232): an echoed area, a
    # wing loading / dynamic pressure and a sink rate passed through
    # unconverted, wearing their Imperial labels beside converted neighbours.
    "ft^2": "area_sqft",            # ft^2 -> m^2 (planform/control-surface area)
    "lb/ft^2": "pressure_psf",      # lb/ft^2 -> kN/m^2 (wing loading, dynamic q)
    "ft/s": "velocity_fps",         # ft/s -> m/s (landing sink rate)
})
# Airspeed and altitude are deliberately absent: they are aviation-standard
# (KEAS / ft) in both systems and are never converted. The calc emits them as
# ``kt(EAS)`` and ``ft`` -- and ``kt(TAS)`` for the one true airspeed it states,
# the speed of sound at the Mach shoulder (#240 R20, which printed "633 kt(EAS)");
# a ``"knot"`` row lived here until M4-20 and converted
# nothing (no producer has ever emitted that string), but it would have silently
# broken the carve-out the day one did.

# SI conversion keyed by an explicit dimension hint, used when the unit string is
# ambiguous. Currently only "mass": a weight reported in "lb" is pounds-mass and
# must convert to kg (a load in "lb" is pounds-force and converts to N via the
# table above). Takes precedence over the unit-string table.
_SI_BY_QUANTITY = _view(mass="mass")            # lb (mass) -> kg


# --------------------------------------------------------------------------- #
# Scalar display converters for values *outside* LoadValue/ConditionResult --
# some modules (aileron/flap/tab, body_loads, net_loads, landing, taildist,
# one_engine_out) return small typed dataclasses (per-station/per-case) rather
# than LoadValue lists, so their GUI pages convert individual fields for
# display. These always convert Imperial -> the target system (one-way; the
# dataclass itself, which also feeds sbeam export and session-state
# persistence, is never touched -- only a display copy).
_SCALAR_TO_SI = _view(**{
    "lbf": "force",         # force
    "in": "length_in",      # length
    "sqft": "area_sqft",    # area
    "ft-lb": "torque",      # moment (large)
    "lb-in": "moment_in",   # moment (small)
    "psi": "pressure",      # pressure (lb/in^2)
})


def to_si_scalar(value: float, unit: str, system: UnitSystem) -> float:
    """Convert one display value from its Imperial ``unit`` into ``system``.

    ``unit`` is one of :data:`_SCALAR_TO_SI`'s keys. Imperial is a no-op.
    """
    if system == UnitSystem.IMPERIAL or value is None or value == "":
        return value
    factor, _ = _SCALAR_TO_SI[unit]
    return value * factor


def si_scalar_label(unit: str, system: UnitSystem) -> str:
    """The display unit string for ``unit`` in ``system`` (Imperial passes through)."""
    if system == UnitSystem.IMPERIAL:
        return unit
    return _SCALAR_TO_SI[unit][1]


def labels_for(system: UnitSystem) -> dict:
    """Display unit strings ({"weight": ..., "length": ...}) for a system."""
    return UNIT_LABELS[system]


def to_display(value: float, kind: str, system: UnitSystem) -> float:
    """Convert one canonical Imperial input value into the chosen system.

    Used to seed the GUI's default field values so they read sensibly in SI.
    """
    if system == UnitSystem.IMPERIAL:
        return value
    return value * SI_PER_IMPERIAL[kind]


def to_imperial_scalar(value: float, kind: str, system: UnitSystem) -> float:
    """Convert one user-entered value (in ``system``) back to Imperial."""
    if system == UnitSystem.IMPERIAL:
        return value
    return value / SI_PER_IMPERIAL[kind]


# --------------------------------------------------------------------------- #
# Whole-input conversion
# --------------------------------------------------------------------------- #
def to_imperial(inp: EngineInput, system: UnitSystem) -> EngineInput:
    """Return ``inp`` with every dimensional field converted SI -> Imperial.

    Dimensionless quantities (load factor, blade/cylinder counts), angular
    speeds (RPM) and times are system-independent and pass through unchanged.
    """
    if system == UnitSystem.IMPERIAL:
        return inp

    def w(v: Optional[float]) -> Optional[float]:  # weight: kg -> lb (optional field)
        return None if v is None else v / SI_PER_IMPERIAL["weight"]

    def w_(v: float) -> float:  # weight: kg -> lb (required field)
        return v / SI_PER_IMPERIAL["weight"]

    def ln(v: Optional[float]) -> Optional[float]:  # length: mm -> in (optional field)
        return None if v is None else v / SI_PER_IMPERIAL["length"]

    def ln_(v: float) -> float:  # length: mm -> in (required field)
        return v / SI_PER_IMPERIAL["length"]

    def tq(v: Optional[float]) -> Optional[float]:  # torque: N·m -> ft-lb
        return None if v is None else v / SI_PER_IMPERIAL["torque"]

    def p(v: Optional[float]) -> Optional[float]:  # power: kW -> hp
        return None if v is None else v / SI_PER_IMPERIAL["power"]

    def f(v: Optional[float]) -> Optional[float]:  # force: N -> lbf
        return None if v is None else v / SI_PER_IMPERIAL["force"]

    def j(v: Optional[float]) -> Optional[float]:  # inertia: kg*m^2 -> slug-ft^2
        return None if v is None else v / SI_PER_IMPERIAL["inertia"]

    def cg(vec: Tuple[float, float, float]) -> Tuple[float, float, float]:  # length triple
        return (ln_(vec[0]), ln_(vec[1]), ln_(vec[2]))

    rotors = [
        replace(r, diameter_in=ln_(r.diameter_in), weight_lb=w_(r.weight_lb), inertia=j(r.inertia))
        for r in inp.rotors
    ]

    return replace(
        inp,
        engine_weight_lb=w_(inp.engine_weight_lb),
        prop_weight_lb=w_(inp.prop_weight_lb),
        hub_weight_lb=w(inp.hub_weight_lb),
        engine_cg=cg(inp.engine_cg),
        prop_cg=cg(inp.prop_cg),
        thrust_line_aft=cg(inp.thrust_line_aft),
        thrust_line_fwd=cg(inp.thrust_line_fwd),
        prop_diameter_in=ln_(inp.prop_diameter_in),
        prop_inertia=j(inp.prop_inertia),
        max_engine_torque=tq(inp.max_engine_torque),
        cruise_torque=tq(inp.cruise_torque),
        max_accel_torque=tq(inp.max_accel_torque),
        takeoff_hp=p(inp.takeoff_hp),
        max_cont_hp=p(inp.max_cont_hp),
        thrust_lb=f(inp.thrust_lb),
        rotors=rotors,
    )


# --------------------------------------------------------------------------- #
# Result conversion
# --------------------------------------------------------------------------- #
def _convert_value(v: LoadValue) -> LoadValue:
    # A dimension hint (currently only "mass") disambiguates an otherwise
    # ambiguous unit string and takes precedence over the unit-string table.
    conv = _SI_BY_QUANTITY.get(v.quantity) if v.quantity else None
    if conv is None:
        conv = _RESULT_TO_SI.get(v.units)
    if conv is None:
        return v
    factor, label = conv
    return replace(v, value=v.value * factor, units=label)


def convert_results(
    results: List[ConditionResult], system: UnitSystem
) -> List[ConditionResult]:
    """Convert every result quantity from Imperial into the chosen system."""
    if system == UnitSystem.IMPERIAL:
        return results
    return [replace(r, values=[_convert_value(v) for v in r.values]) for r in results]


# --------------------------------------------------------------------------- #
# Whole-project display conversion (the Project JSON Editor page,
# app_shell/project_editor.py). Converts the *JSON dict* form of a Project (see
# sloads.io.project_to_dict) field-by-field, for display/hand-editing only.
# The canonical project.json on disk is always Imperial (io.py never calls
# this); the editor page converts SI -> Imperial before writing back via
# io.project_from_dict, so calc/tests/oracle fixtures are unaffected.
# --------------------------------------------------------------------------- #
# Kind -> (Imperial -> SI factor, SI label): the owner's rows under the JSON
# kind names, from an audit of every dimensional field in sloads/models.py;
# update ``HUMAN_SI`` (if the dimension is new) and _PROJECT_FIELD_KIND when a
# new dimensional field is added to the schema.
_KIND_FACTORS = _view(**{
    "mass": "mass", "force": "force", "length_in": "length_in",
    "area_sqft": "area_sqft", "torque": "torque", "moment_in": "moment_in",
    "inertia_slugft2": "inertia_slugft2", "inertia_lbin2": "inertia_lbin2",
    "power": "power", "pressure": "pressure",
})

# JSON leaf key name -> kind. This is the **converted** bucket of the schema's
# three-way unit classification (:func:`field_classification`); airspeeds and
# altitudes live in :data:`AVIATION_STANDARD` (stated, never converted) and
# everything else must be declared dimensionless. ``load_lb``, ``tail_load_lb``
# and ``thrust_lb`` are the ``_lb``-suffixed fields that are *forces*, not
# weights -- everything else ending ``_lb`` is a pounds-mass weight. The two
# factors differ by ~9.8x, so a force classified as a mass is a wrong number
# rather than a missing one; ``tests/test_project_units.py`` enumerates every
# numeric schema leaf and fails on one nothing classifies, which is how
# ``thrust_lb`` was caught (it shipped here unclassified, displaying raw lb in
# the SI view) and how the thirty-four unsuffixed lengths below were.
_PROJECT_FIELD_KIND = {
    # mass (lb -> kg)
    "baggage_lb": "mass", "engine_weight_lb": "mass", "gross_weight_lb": "mass",
    "hub_weight_lb": "mass", "max_landing_weight_lb": "mass", "panel_weight_lb": "mass",
    "panel_weight_override_lb": "mass",
    "prop_weight_lb": "mass", "weight_lb": "mass", "wing_weight_lb": "mass",
    "capacity_lb": "mass", "max_takeoff_weight_lb": "mass", "max_zero_fuel_weight_lb": "mass",
    # force (lb -> N)
    "load_lb": "force", "tail_load_lb": "force", "thrust_lb": "force",
    "fx": "force", "fy": "force", "fz": "force", "sx": "force", "sy": "force", "sz": "force",
    # length, inches (in -> mm) -- includes unsuffixed station/CG coordinates,
    # all documented as inches in models.py
    "airfoil_chord_in": "length_in", "diameter_in": "length_in",
    "engine_butt_line_in": "length_in", "htail_semispan_in": "length_in",
    "hub_diameter_in": "length_in", "mac_in": "length_in", "prop_diameter_in": "length_in",
    "rolling_radius_in": "length_in", "station_in": "length_in", "strut_stroke_in": "length_in",
    "tire_od_in": "length_in", "tread_in": "length_in", "vtail_span_in": "length_in",
    "xcg_in": "length_in", "x": "length_in", "y": "length_in", "z": "length_in",
    "cg_x": "length_in", "cg_y": "length_in", "cg_z": "length_in",
    "xcg": "length_in", "zcg": "length_in",
    "actuator_span_in": "length_in", "hinges_span_in": "length_in",
    "inboard_y_in": "length_in", "outboard_y_in": "length_in",
    "forward_x_in": "length_in", "aft_x_in": "length_in",
    "sob_y_in": "length_in",
    # The wing carry-through, entered as a fuselage station (note 50 OR-121).
    # A *length*, unlike the chord fractions it replaced, which were
    # dimensionless and matched the ``_pct$`` rule -- so the pair joins the
    # converted set and the GUI shows it in the display system's units.
    "front_spar_x_in": "length_in", "rear_spar_x_in": "length_in",
    "tip_cap_width_in": "length_in",
    # Bare ``[x, y, z]`` inch arrays rather than keyed dicts (io.py's
    # ``engine_to_dict``/``engine_from_dict``) -- ordinary rows since the
    # converter handles a numeric list under any classified key. ``attach`` and
    # the three ``axle_*`` gear points are the same shape one dimension down
    # (``Vec3``/``XYPoint``), and convert the same way.
    "engine_cg": "length_in", "prop_cg": "length_in", "attach": "length_in",
    # The engine's thrust line, as two entered stations (design note 53,
    # D-53.1). Points, exactly as the two CGs beside them are.
    "thrust_line_aft": "length_in", "thrust_line_fwd": "length_in",
    "axle_static": "length_in", "axle_compressed": "length_in",
    "axle_extended": "length_in",
    # Inch stations and waterlines that carry **no** ``_in`` suffix (2026-08-19).
    # These are the fields the old suffix-driven guard could not see: it decided
    # what counted as dimensional from the name, so a length whose name does not
    # follow the suffix convention was invisible to it and shipped unconverted
    # beside converted neighbours -- ``htail_semispan_in`` becoming 1856.7 mm
    # while ``xt25``, an inch station on the same record, stayed at 261.0. The
    # guard now runs the other way (every numeric leaf is classified or exempt
    # with a reason), which is what turned these up.
    "xt25": "length_in", "xt50": "length_in", "xv25": "length_in", "xv50": "length_in",
    "xtc": "length_in", "xtf": "length_in", "xw": "length_in", "zw": "length_in",
    "mac": "length_in", "xlemac": "length_in",
    "datum_x": "length_in", "le_root_x": "length_in", "h_tail_z": "length_in",
    "root_waterline_z": "length_in", "vtail_root_waterline_z": "length_in",
    "body_drag_waterline_z": "length_in", "beam_waterline_z": "length_in",
    "wrp_waterline": "length_in", "inboard_rib_y": "length_in",
    "fuselage_length": "length_in", "fuselage_width": "length_in",
    "fuselage_height": "length_in", "fuselage_nose_x": "length_in",
    "fuselage_tail_x": "length_in",
    "width": "length_in", "height": "length_in", "z_centre": "length_in",
    # geometry lengths formerly stored in feet, now canonical inches (Phase G0)
    "airplane_length_in": "length_in", "vtail_mac_in": "length_in", "wing_span_in": "length_in",
    "h_tail_span_in": "length_in", "v_tail_span_in": "length_in",
    # area (sq ft -> m^2); the tab area (bare ``area_sqft``) was formerly in^2 (G0)
    "area_aft_hinge_sqft": "area_sqft", "area_fwd_hinge_sqft": "area_sqft",
    "elevator_aft_hinge_sqft": "area_sqft", "elevator_area_sqft": "area_sqft",
    "elevator_fwd_hinge_sqft": "area_sqft", "flap_area_one_side_sqft": "area_sqft",
    "htail_area_sqft": "area_sqft", "nacelle_frontal_area_sqft": "area_sqft",
    "rudder_aft_hinge_sqft": "area_sqft", "rudder_area_sqft": "area_sqft",
    "rudder_fwd_hinge_sqft": "area_sqft", "vtail_area_sqft": "area_sqft",
    "wing_area_sqft": "area_sqft", "area_sqft": "area_sqft",
    # torque (ft-lb -> N·m)
    "max_engine_torque": "torque", "cruise_torque": "torque", "max_accel_torque": "torque",
    # moment (lb-in -> N·m)
    "mxx": "moment_in", "myy": "moment_in", "mzz": "moment_in",
    "unbal_moment": "moment_in",
    # weight (lb -> kg) without the ``_lb`` suffix -- the WTENV envelope's own
    # gross and forward-regardless weights.
    "gross_weight": "mass", "fwd_regardless_weight": "mass",
    # inertia
    "inertia": "inertia_slugft2", "prop_inertia": "inertia_slugft2",
    "izz_slugft2": "inertia_slugft2",
    "ixx": "inertia_lbin2", "iyy": "inertia_lbin2", "izz": "inertia_lbin2", "ixz": "inertia_lbin2",
    # power (hp -> kW)
    "takeoff_hp": "power", "max_cont_hp": "power", "max_continuous_hp": "power",
    # pressure (lb/in^2 -> kPa)
    "psi": "pressure",
}

#: JSON leaf key name -> the kind of **each member of a pair**, for the
#: ``[[a, b], ...]`` curve fields (``XYPoint`` lists).
#:
#: A flat numeric list -- ``engine_cg``, ``axle_static`` -- is one quantity
#: repeated, so a single row in :data:`_PROJECT_FIELD_KIND` describes it. These
#: are two *different* quantities per row and cannot be: the wing planform's
#: edges are (station, station) and convert on both members, while a spanwise
#: curve is (station, coefficient) and converts on the first only. Element-wise
#: conversion under one kind would multiply a profile-drag coefficient by 25.4.
#: ``None`` in either slot means that member is dimensionless.
_PROJECT_PAIR_KIND: Dict[str, Tuple[Optional[str], Optional[str]]] = {
    # (X, Y) planform corner points, both fuselage/butt stations in inches.
    "leading_edge": ("length_in", "length_in"),
    "trailing_edge": ("length_in", "length_in"),
    # The control's hinge axis (note 54 D-54.1, v65): same frame as the edges.
    "hinge_line": ("length_in", "length_in"),
    # (Y station, value) spanwise curves: the station converts, the value is a
    # coefficient or an angle in degrees and does not.
    "twist": ("length_in", None),
    "profile_drag": ("length_in", None),
    "section_cm": ("length_in", None),
}

#: Field names whose unit is **stated but never converted**: airspeed is KEAS
#: and altitude is feet in both systems, matching every other unit toggle in the
#: GUI (``app_shell.components.KEAS`` / ``ALTITUDE_FT`` are the display labels).
#:
#: Declared rather than implied by absence. Until 2026-08-19 this was a comment
#: on :data:`_PROJECT_FIELD_KIND` saying these names were "deliberately absent",
#: which reads identically to a name that is absent by oversight -- and the
#: guard could not tell the two apart either. A front-end asking "what unit does
#: this field carry?" needs the difference, because *stated in kt* and
#: *dimensionless* are different widgets.
#: The airspeed label, owned here because it is *also* a widget's ``fixed_unit``
#: (``app_shell.components.KEAS`` re-exports this one rather than spelling it a
#: second time). One word, not ``kt (EAS)``: a renderer that appends a unit as
#: ``f"{label} ({unit})"`` -- which is what the GUI does -- turned that into
#: *Chosen Vc (kt (EAS))*, parentheses inside parentheses (PB-22). **KEAS** is
#: what `CONVENTIONS.md` calls the quantity and what every help string in the
#: tool already says, so the fix is to stop spelling it two ways.
KEAS = "KEAS"

AVIATION_STANDARD: Dict[str, str] = {
    "altitude_ft": "ft", "altitudes_ft": "ft", "increment_ft": "ft",
    "max_operating_altitude_ft": "ft", "shoulder_altitude_ft": "ft",
    "takeoff_altitude_ft": "ft",
    "speeds_kt": KEAS, "vmc_kt": KEAS, "vb_kt": KEAS, "vh_kt": KEAS,
    # The design speeds and the concept speed targets: KEAS, entered and
    # reported as such (CONVENTIONS.md, "airspeed is always KEAS").
    "chosen_va": KEAS, "chosen_vc": KEAS, "chosen_vd": KEAS, "chosen_vf": KEAS,
    "target_vfe": KEAS, "target_vmo": KEAS, "target_vne": KEAS,
    "target_vno": KEAS,
}

#: Name patterns that make a numeric field dimensionless, each with its reason
#: and the unit a reader outside sloads needs to be told (design note 82): an
#: angle never converts, and is still in degrees.
#: A rule earns its place by covering a *family* the schema names consistently;
#: one-off names go in :data:`_NOT_DIMENSIONAL` instead, where they are read.
_DIMENSIONLESS_RULES: Tuple[Tuple[str, str, str], ...] = (
    (r"_deg$", "an angle in degrees -- the same number in both systems", "deg"),
    (r"_pct$|_pct_mac$", "a percentage", "%"),
    (r"_chord_frac$", "a fraction of the local chord", "chord fraction"),
    (r"ratio$", "a ratio of two like quantities", "ratio"),
    (r"_rad_s$", "an angular rate, rad/s in both systems", "rad/s"),
    (r"_s$", "a time in seconds", "s"),
    (r"rpm$", "a rotational speed, rev/min in both systems", "rev/min"),
    (r"mach", "a Mach number", "Mach"),
)

#: Numeric field names that no rule covers and that carry no unit, each with the
#: reason -- read by the drift guard in ``tests/test_project_units.py``, which
#: fails on any numeric schema leaf that is neither converted, aviation-standard,
#: covered by a rule, nor listed here. A field that *is* a quantity belongs in
#: :data:`_PROJECT_FIELD_KIND`, not here; this list is for the ones that are not.
_NOT_DIMENSIONAL: Dict[str, str] = {
    # A bool: "override the estimated max-continuous power?", not a horsepower.
    "override_max_continuous_hp": "a bool, not a horsepower",
    # The LRA beam mesh's per-member node counts (note 56 D-56.4). A
    # discretisation, not a length: the same integer in both systems, and
    # converting one would change how finely a deck is meshed by choosing a
    # unit system.
    "wing_grids": "a node count, not a length",
    "fuselage_grids": "a node count, not a length",
    "htail_grids": "a node count, not a length",
    "vtail_grids": "a node count, not a length",
    # Load factors (g) and the flight condition they belong to.
    "chosen_n": "a load factor, in g",
    "chosen_nneg": "a load factor, in g",
    "airplane_load_factor": "a load factor, in g",
    "gust_load_factor": "a load factor, in g",
    "limit_load_factor": "a load factor, in g",
    "lift_factor": "a fraction of the airplane weight carried by the wing",
    "mn": "a Mach number",
    "target_mmo": "a Mach number (the concept MMO target)",
    # Aerodynamic coefficients and slopes -- dimensionless by definition, or per
    # degree/radian, which is the same number in both systems.
    "clmax_clean": "a lift coefficient",
    "clmax_clean_neg": "a lift coefficient",
    "clmax_flap": "a lift coefficient",
    "stall_cl": "a lift coefficient",
    "clh_max": "a lift coefficient (the h-tail's, design note 73)",
    "neg_stall_cl": "a lift coefficient",
    "target_cl": "a lift coefficient",
    "basic_airfoil_cm": "a moment coefficient",
    "cn_beta": "a yawing-moment derivative, per degree",
    "cy_beta": "a side-force derivative, per degree",
    "d_cm_dalpha": "a moment-coefficient slope, per degree",
    "section_slope": "a section lift-curve slope, per degree",
    "wing_lift_slope_per_rad": "a lift-curve slope, per radian",
    "elevator_effectiveness": "a fraction of the tail lift slope",
    "rudder_large_deflection_factor": "a chart factor (EFV)",
    "tau": "the Schrenk tip-shape factor",
    "aspect_ratio_htail": "an aspect ratio",
    "aspect_ratio_vtail": "an aspect ratio",
    "aspect_ratio_wing": "an aspect ratio",
    "windmill_drag_cd": "a disc drag coefficient (note 66 D-66.12a)",
    "lift": "the C0..C4 polynomial coefficients of CL vs alpha",
    "drag": "the D0..D4 polynomial coefficients of CD vs CL",
    "moment": "the M0..M4 polynomial coefficients of CM vs alpha",
    "wing_fraction": "a fraction of the ballast carried by the wing",
    "fractions": "the fraction of each named item aboard",
    # Counts, indices and one duration.
    "crew": "a head count",
    "seats": "a seat count",
    "occupants": "a head count",
    "engine_count": "an engine count",
    "cylinders": "a cylinder count",
    "prop_blades": "a blade count",
    "elements": "a strip count (WINGGEOM's H)",
    "failed_engine_index": "an index into Project.engines",
    "cruise_hours": "an endurance in hours",
}


def field_classification(name: str) -> Optional[str]:
    """How the unit layer treats a schema leaf ``name``, or ``None`` if nothing does.

    The one place the schema's three-way answer is given, so a front-end asking
    *what unit does this field carry?* and the drift guard asking *is every field
    answered?* read the same table rather than two:

    * ``"converted"`` -- a quantity with a factor
      (:data:`_PROJECT_FIELD_KIND`, :data:`_PROJECT_PAIR_KIND`).
    * ``"aviation"`` -- a unit that is stated and never converted
      (:data:`AVIATION_STANDARD`).
    * ``"dimensionless"`` -- carries no unit (:data:`_DIMENSIONLESS_RULES`,
      :data:`_NOT_DIMENSIONAL`).

    ``None`` means the field is unclassified, which is the failure the guard in
    ``tests/test_project_units.py`` reports: an unclassified quantity is not a
    crash and not a data loss -- it round-trips perfectly, unconverted in both
    directions -- it is a **wrong number on screen**, beside converted
    neighbours, with no unit label.
    """
    if name in _PROJECT_FIELD_KIND or name in _PROJECT_PAIR_KIND:
        return "converted"
    if name in AVIATION_STANDARD:
        return "aviation"
    if name in _NOT_DIMENSIONAL:
        return "dimensionless"
    if any(re.search(pattern, name) for pattern, _reason, _unit in _DIMENSIONLESS_RULES):
        return "dimensionless"
    return None


#: The inverse of :data:`_INPUT_KIND`: an ``HUMAN_SI`` dimension -> the kind
#: name :func:`to_display` / ``unit_number_input`` take.
_KIND_BY_DIMENSION: Dict[str, str] = {dim: kind for kind, dim in _INPUT_KIND.items()}


class FieldUnit(NamedTuple):
    """What unit a schema field carries, as a widget needs to know it.

    Exactly one of the first two is set, or neither:

    * ``kind`` -- a :func:`to_display` kind. The value converts with the system.
    * ``fixed_label`` -- an aviation-standard unit, stated and never converted.
    * both ``None`` -- dimensionless; no unit to show.

    ``members`` is non-empty for an ``[[a, b], …]`` curve, holding one
    :class:`FieldUnit` per member (the planform edges are two stations; a
    spanwise curve is a station and a coefficient).
    """

    kind: Optional[str] = None
    fixed_label: Optional[str] = None
    members: Tuple["FieldUnit", ...] = ()


def field_unit(name: str) -> FieldUnit:
    """The unit a schema leaf ``name`` carries (:class:`FieldUnit`).

    The renderer-facing view of :func:`field_classification`: that function says
    *which of the three answers applies*, this one says *what to show*. An
    unclassified name returns a dimensionless :class:`FieldUnit` -- which is a
    real answer only because the drift guard in ``tests/test_project_units.py``
    makes "unclassified" a test failure rather than a silent state.
    """
    dimension = _PROJECT_FIELD_KIND.get(name)
    if dimension is not None:
        return FieldUnit(kind=_KIND_BY_DIMENSION.get(dimension))
    pair = _PROJECT_PAIR_KIND.get(name)
    if pair is not None:
        return FieldUnit(members=tuple(
            FieldUnit() if dim is None else FieldUnit(kind=_KIND_BY_DIMENSION.get(dim))
            for dim in pair
        ))
    if name in AVIATION_STANDARD:
        return FieldUnit(fixed_label=AVIATION_STANDARD[name])
    return FieldUnit()


def stored_unit(name: str) -> str:
    """The unit a schema leaf ``name`` is **stored** in, as text, or ``""``.

    What an outside tool reads (the project schema and the data dictionary,
    design note 82), where :func:`field_unit` is what a widget reads: the stored
    value is always Imperial, and a field that never converts still has a unit.
    The members of an ``[[a, b], ...]`` curve are joined, ``-`` standing for a
    member that does not convert.
    """
    unit = field_unit(name)
    if unit.members:
        return ", ".join(unit_label(m, UnitSystem.IMPERIAL) or "-" for m in unit.members)
    label = unit_label(unit, UnitSystem.IMPERIAL)
    if label or field_classification(name) is None:
        return label
    if name in _NOT_DIMENSIONAL:
        return _NOT_DIMENSIONAL[name]
    return next(text for pattern, _reason, text in _DIMENSIONLESS_RULES
                if re.search(pattern, name))


def unit_label(unit: FieldUnit, system: UnitSystem) -> str:
    """``unit``'s display label in ``system``, or ``""`` if it carries none."""
    if unit.kind is not None:
        return UNIT_LABELS[system].get(unit.kind, "")
    return unit.fixed_label or ""


#: What a widget shows a **dimensionless** value at: ``%g``, six significant
#: figures, trailing zeros dropped. Coefficients live here -- FLTLOADS' lift
#: polynomial is ``0.320479`` and its moment polynomial ``0.004128`` -- and the
#: fixed four decimals every float widget used to carry displayed those as
#: ``0.3205`` and ``0.0041`` (PB-22). The stored value was never touched, but
#: this persona reads the coefficients off the screen to check them against the
#: manual, and a coefficient the screen cannot show is a coefficient the screen
#: cannot check. ``%g`` also passes Streamlit's own format validator
#: (``float(fmt % 2)``) and sprintf.js renders it.
DIMENSIONLESS_FORMAT = "%g"

#: What a widget shows a value **with a unit** at. Four decimals, unchanged:
#: these are stations, areas and weights, where a fixed decimal place keeps a
#: column readable and ``%g``'s six significant figures would *lose* precision
#: (a wing area of 184.12113907866492 renders ``184.121``, worse than
#: ``184.1211``).
DIMENSIONAL_FORMAT = "%.4f"


def display_format(unit: FieldUnit) -> str:
    """The printf format a number widget shows a value of ``unit`` at.

    One owner for widget precision, because it is a property of the *quantity*
    and not of the page that happens to render it: every renderer that used to
    pass a format literal of its own had to be right about a field it does not
    know (:data:`DIMENSIONLESS_FORMAT` for the reason it was wrong). Guarded by
    ``tests/test_oracle_gui.py``, which fails on a hand-written float format in
    ``oracle_app/`` or ``app_shell/``.
    """
    return (DIMENSIONAL_FORMAT if unit.kind or unit.fixed_label
            else DIMENSIONLESS_FORMAT)


#: What a **delivered** cell prints a value at, keyed by the Imperial unit
#: string a ``LoadValue`` carries (the same key ``_RESULT_TO_SI`` converts by,
#: #232): a fixed decimal count, or ``None`` for four significant figures.
#: Design note 65 D-65.4 is the table's rationale row by row; the SI channel
#: has its own table below, each row resolving no coarser than the Imperial
#: cell it converted from (D-65.5 as amended at #298). A string
#: not tabled falls to the significant-figure rule and fails the gate
#: (``tests/test_platform_stability.py``), so a report never crashes on a new
#: unit and a new unit never ships without a row (§8 Q3).
DELIVERED_PRECISION: Dict[str, Optional[int]] = {
    # loads, moments, inertias and areas in in^2: to the whole unit
    "lb": 0, "lb-in": 0, "ft-lb": 0, "in^2": 0, "lb-in^2": 0, "slug-ft^2": 0,
    # an area in ft^2 to 0.1: a control surface is a few square feet, and a
    # whole foot printed a 5.2 ft^2 rudder as 5 (#312, owner 2026-10-01)
    "ft^2": 1,
    # lengths: stations and arms to 0.1 in; altitude to 0.1 ft (§8 Q2)
    "in": 1, "ft": 1,
    # speeds
    "kt(EAS)": 1, "kt(TAS)": 1, "ft/s": 1,
    # angles, rates, pressures, percentages, load factors
    "deg": 2, "deg/s": 2, "deg/s^2": 2,
    # the roll acceleration WINGINER prints to three places (p. 219, note 52)
    "rad/s^2": 3,
    # a pressure in psi to 0.001: a small control-surface pressure is a tenth of
    # a psi, and 0.01 printed 0.0957 as 0.10, 5 % off its SI twin (#529 item
    # 21, owner-approved). lb/ft^2 keeps 0.01: 0.01 psf is 7e-5 psi.
    "lb/in^2": 3, "lb/ft^2": 2,
    "lb/hp": 2,                     # the fleet view's power loading, beside W/S
    "%": 2, "%MAC": 2, "% tail MAC": 2,
    "g": 2,
    # engine ratings and speeds (entered engine records, section 10)
    "hp": 0, "rpm": 0,
    # dimensionless, slopes, times: four significant figures
    "": None, "1/deg": None, "/rad": None, "s": None,
    # the scalar converter's own spellings of rows above (``_SCALAR_TO_SI``:
    # the GUI station tables label a force ``lbf``), at the same precision
    "lbf": 0, "psi": 3, "sqft": 1,
}

#: The same table under the SI labels a converted ``LoadValue`` carries
#: (``convert_results`` rewrites ``units`` in place, so a cell rendered from a
#: converted result knows only the SI string). Each row is what
#: :func:`si_decimals` gives the Imperial unit it converted from -- the
#: Imperial row plus one decimal per decade the conversion factor divides by,
#: so the SI cell resolves **no coarser** than its source (D-65.5 as amended
#: at #298: the rows used to copy the Imperial count, which printed a 31.2 ft²
#: tail as ``3`` m²); a label two Imperial units convert to (``N·m`` from
#: lb-in and ft-lb, ``kg·m²`` from lb-in² and slug-ft², ``m²`` from the
#: wing geometry's in² and the tail's ft²) takes the larger need. The ASCII
#: spellings are the report's own (``report/content.py``
#: ``_EXTRA_DIMENSIONS``). Guarded (``tests/test_platform_stability.py``):
#: every ``HUMAN_SI`` label has a row, and every row equals the largest
#: :func:`si_decimals` of the Imperial units a shipped fixture or the report
#: converts to it.
DELIVERED_PRECISION_SI: Dict[str, Optional[int]] = {
    "N": 0,                                      # lbf (4.45): the factor is above one
    "kg": 1, "N·m": 1, "mm": 1, "kW": 1,         # lb (0.45), lb-in (0.11), in (25.4), hp (0.75)
    "m/s": 2, "kPa": 3,                          # ft/s (0.30), lb/in² (6.9)
    "m²": 4, "m^2": 4,                           # in² (6.5e-4) shares the label with ft² (0.093)
    "kg·m²": 4, "kg*m^2": 4, "kN/m²": 4,         # lb-in² (2.9e-4), lb/ft² (0.048)
}

#: Significant figures of the dimensionless rule, and the floor a fixed-decimal
#: row keeps: a non-zero cell whose magnitude would leave fewer than
#: :data:`DELIVERED_FLOOR_SIG` significant figures in front of its row's last
#: decimal -- at one, a cell smaller than one unit of that decimal -- falls to
#: the significant-figure rule instead (D-65.3), so a 0.3 lb-in moment prints
#: ``0.3000`` and a 0.7 lb load ``0.7000``, never ``0`` or ``1``, while a
#: 0.53 deg angle keeps its row's ``0.53``. The test is on the magnitude, not
#: on the rounded text (#303): rounding a 0.7 lb cell to ``1`` would state a
#: figure the value does not have.
DELIVERED_SIG = 4
DELIVERED_FLOOR_SIG = 1


def si_decimals(imperial_units: str, factor: float) -> Optional[int]:
    """The decimal count an SI cell converted from ``imperial_units`` by
    ``factor`` (Imperial -> SI, the dimension's own -- a ``lb`` is force or
    mass by its ``quantity``, so the string alone does not name it) needs to
    resolve no coarser than the Imperial cell it replaces (D-65.5 as amended
    at #298): the Imperial row, plus one decimal for every decade the factor
    divides by. A factor above one adds nothing, and a row is never made
    coarser than its Imperial source. ``None`` for a unit with no
    fixed-decimal row. The one owner of the rule; :data:`DELIVERED_PRECISION_SI`
    states its outcome per SI label and the gate asserts the two agree."""
    decimals = DELIVERED_PRECISION.get(imperial_units)
    if decimals is None:
        return None
    # -log10 of an exact decade lands on an integer; the nudge keeps a last-ulp
    # excess from adding a decimal the source does not need.
    return decimals + max(0, math.ceil(-math.log10(factor) - 1e-9))


def delivered_precision(units: str) -> Optional[int]:
    """The fixed decimal count a cell of ``units`` prints at, ``None`` for four
    significant figures. The one owner of delivered precision (note 65 D-65.1);
    read by ``report.render.format_value`` and nowhere else."""
    if units in DELIVERED_PRECISION:
        return DELIVERED_PRECISION[units]
    return DELIVERED_PRECISION_SI.get(units)


def _is_number(value: Any) -> bool:
    """A real number to convert -- ``bool`` is an ``int`` in Python and is not."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_number_list(value: Any) -> bool:
    """A non-empty list of numbers (an empty one has nothing to convert)."""
    return (isinstance(value, list) and bool(value)
            and all(_is_number(v) for v in value))


def _is_pair_list(value: Any) -> bool:
    """A non-empty list of two-number rows -- the ``XYPoint`` curve shape."""
    return (isinstance(value, list) and bool(value)
            and all(isinstance(row, (list, tuple)) and len(row) == 2
                    and all(_is_number(v) for v in row) for row in value))


def _scale(value: float, kind: str, invert: bool) -> float:
    factor = _KIND_FACTORS[kind][0]
    return value / factor if invert else value * factor


#: Returned by :func:`_convert_leaf` when a key is not a classified dimensional
#: leaf, so the caller recurses into it instead. A sentinel rather than ``None``
#: because ``None`` is a perfectly ordinary field value here.
_UNCONVERTED = object()


def _convert_leaf(key: str, value: Any, invert: bool) -> Any:
    """``value`` converted for ``key``, or :data:`_UNCONVERTED` if ``key`` names
    no classified dimensional leaf (or holds a shape this cannot convert)."""
    kind = _PROJECT_FIELD_KIND.get(key)
    if kind is not None:
        if _is_number(value):
            return _scale(value, kind, invert)
        if _is_number_list(value):
            # A classified key holding a list of numbers converts element by
            # element: the ``[x, y, z]`` CG arrays, the ``(X, Z)`` gear points
            # and the aileron hinge station list are the same quantity repeated,
            # not a different one. Without this the list passes through
            # unconverted while its scalar neighbours convert -- the defect class
            # ``thrust_lb`` was found in, one level down.
            return [_scale(v, kind, invert) for v in value]
        return _UNCONVERTED
    pair = _PROJECT_PAIR_KIND.get(key)
    if pair is not None and _is_pair_list(value):
        return [
            [v if pair[i] is None else _scale(v, pair[i], invert)  # type: ignore[arg-type]
             for i, v in enumerate(row)]
            for row in value
        ]
    return _UNCONVERTED


def _walk(obj: Any, invert: bool) -> Any:
    """Recursively convert every classified dimensional leaf in a project JSON dict.

    Unclassified numeric fields pass through unconverted -- safer than guessing a
    wrong factor for a field the tables do not yet know about, and the drift
    guard in ``tests/test_project_units.py`` is what stops that being a silent
    long-term state.
    """
    if isinstance(obj, dict):
        out: Dict[str, Any] = {}
        for key, value in obj.items():
            converted = _convert_leaf(key, value, invert)
            out[key] = _walk(value, invert) if converted is _UNCONVERTED else converted
        return out
    if isinstance(obj, list):
        return [_walk(item, invert) for item in obj]
    return obj


def project_dict_to_display(project_dict: dict, system: UnitSystem) -> dict:
    """Convert a ``project_to_dict`` result from Imperial into ``system`` for display.

    One-way (Imperial -> display). Airspeed and altitude fields are left
    Imperial/aviation-standard regardless of ``system`` (see module docstring).
    """
    if system == UnitSystem.IMPERIAL:
        return project_dict
    return _walk(project_dict, invert=False)


def project_dict_to_imperial(display_dict: dict, system: UnitSystem) -> dict:
    """Convert a (possibly hand-edited) display dict from ``system`` back to
    Imperial, the inverse of :func:`project_dict_to_display`."""
    if system == UnitSystem.IMPERIAL:
        return display_dict
    return _walk(display_dict, invert=True)


def project_field_si_label(key: str) -> Optional[str]:
    """The SI display label for a known project-schema field name, else ``None``."""
    kind = _PROJECT_FIELD_KIND.get(key)
    return _KIND_FACTORS[kind][1] if kind else None


# --------------------------------------------------------------------------- #
# Deliverable unit sets (M4-20)
# --------------------------------------------------------------------------- #
# Every deliverable is rendered in the unit system the user selected, not in the
# calc's internal Imperial (00_program_overview.md "Deliverable units follow the
# user's selection"; SUMMARY_REPORT.md 3.5). *Which* units that means depends on
# one more thing than the system: the channel the file belongs to.
#
# A human-readable deliverable reports a moment in N*m, because that is what an
# engineer reads and what the GUI already shows. A solver deck cannot: sbeam
# (NASTRAN) is only correct in a dimensionally *consistent* unit set, so a deck
# whose GRID coordinates are in mm and whose FORCE cards are in N must carry
# MOMENT cards in N*mm. Mixing the two is a silent 1000x torsion error in a file
# that parses perfectly and sizes structure wrongly (decision D-19).
#
# Both channels are the same *system*; they differ only in the moment unit, and
# every file states its own set in-band. One bundle is always one system.


class Channel(str, Enum):
    """Which kind of deliverable a unit set is for (see :func:`deliverable_units`)."""

    #: Report, load-case CSV, case index, text report, workbook -- read by people.
    HUMAN = "human"
    #: sbeam span/chordwise CSVs and FORCE/MOMENT bulk data -- read by a solver.
    SOLVER = "solver"


class Dimension(NamedTuple):
    """One dimension's conversion factor and its display label in some system."""

    factor: float
    label: str


class DeliverableUnits(NamedTuple):
    """The unit set one deliverable is written in.

    ``factor`` multiplies a canonical Imperial value to reach the target system,
    so **Imperial is the all-1.0 identity** -- a writer needs no
    ``if system == IMPERIAL`` branch anywhere, which is what makes "Imperial
    output is unchanged" structural rather than a promise.

    Airspeed and altitude are absent by design: they are aviation-standard
    (KEAS / ft) in both systems and are never converted.
    """

    system: UnitSystem
    channel: Channel
    force: Dimension
    length: Dimension
    moment: Dimension
    torque: Dimension
    pressure: Dimension
    mass: Dimension = Dimension(1.0, "lb")
    mass_inertia: Dimension = Dimension(1.0, "lb-in^2")

    @property
    def is_consistent(self) -> bool:
        """True if ``moment == force x length`` **and** ``pressure == force / length^2``.

        The invariant a solver deck rests on: every derived dimension is the
        product/quotient of the base ones, so a card cannot be off by a decimal
        power. Holds exactly for Imperial (1 x 1 = 1) and for the SOLVER set by
        construction. The HUMAN set deliberately fails it in SI (N*m and kPa
        against a mm length), which is why a deck must never be written from it.
        """
        moment_ok = abs(
            self.moment.factor - self.force.factor * self.length.factor) < 1e-12
        pressure_ok = abs(
            self.pressure.factor
            - self.force.factor / self.length.factor ** 2) < 1e-12
        return moment_ok and pressure_ok

    @property
    def gravity(self) -> float:
        """One standard gravity **in this set's own units** -- the ``GRAV`` value.

        The single owner of that number (CLAUDE.md practice 3). It is *not* the
        dimensional identity :attr:`is_mass_consistent` checks: that identity is
        ``force / (mass x length)``, which is 386.0886 in **both** systems by
        construction and is therefore g in in/s² wherever it is written. The
        acceleration a deck needs is ``force / mass`` -- 386.0886 in/s² Imperial,
        9806.65 mm/s² SI -- and the two differ by exactly ``length.factor``.

        Confusing them is invisible in Imperial (``length.factor == 1.0``) and
        25.4x low in SI, in a deck that parses cleanly: the D-19 failure class,
        found by the 2026-08-10 code review (finding C1) after shipping in the
        SI mass-check deck. Hence one owner and a drift guard, not an expression
        at the call site.

        Meaningful only for a mass-consistent set (:attr:`is_mass_consistent`);
        writers must resolve one through ``deliverable_units(system,
        Channel.SOLVER)`` before reading this.
        """
        return self.force.factor / self.mass.factor

    @property
    def is_mass_consistent(self) -> bool:
        """True if the mass pair satisfies ``F = m*a`` in this set's own units.

        The mass analogue of :attr:`is_consistent` (step C2, plan 12 decision
        C-5), and a **separate** property on purpose: the human channel carries
        readable mass (lb / kg) and deliberately fails this, exactly as it
        deliberately fails ``is_consistent`` in SI. Keeping them apart means
        adding the mass channel cannot change what any existing caller of
        ``is_consistent`` sees.

        Two identities, both exact by construction (the factors are derived, not
        quoted):

        * ``force / (mass x length) == g`` -- the same standard gravity in both
          systems, which is what makes a ``CONM2`` set accelerate to the right
          force under a ``GRAV`` card;
        * ``mass_inertia == mass x length^2``.
        """
        accel = self.force.factor / (self.mass.factor * self.length.factor)
        g_ok = abs(accel - G_IN_S2) < 1e-9 * G_IN_S2
        inertia_ok = abs(
            self.mass_inertia.factor
            - self.mass.factor * self.length.factor ** 2) < 1e-15
        return g_ok and inertia_ok


_IMPERIAL_LABELS = {
    "force": "lb", "length": "in", "moment": "lb-in",
    "torque": "ft-lb", "pressure": "lb/in^2",
}


def deliverable_units(
    system: UnitSystem, channel: Channel = Channel.HUMAN
) -> DeliverableUnits:
    """The unit set for a deliverable in ``system``, for ``channel``.

    Resolve this **once per bundle** and pass the result to every writer: that is
    what makes "one system per bundle" true by construction rather than by
    discipline, so two files in one export cannot disagree.
    """
    solver = channel == Channel.SOLVER
    if system == UnitSystem.IMPERIAL:
        one = {k: Dimension(1.0, v) for k, v in _IMPERIAL_LABELS.items()}
        # Mass is the one dimension with no Imperial identity to preserve: the
        # canonical stored quantity is a pound of *force*, so a consistent deck
        # unit is a division by g away (see LB_TO_SLINCH). The human channel
        # keeps the pound the whole suite reads in.
        mass = (Dimension(LB_TO_SLINCH, "lbf*s^2/in") if solver
                else Dimension(1.0, "lb"))
        mass_inertia = (Dimension(LB_IN2_TO_SLINCH_IN2, "lbf*s^2*in") if solver
                        else Dimension(1.0, "lb-in^2"))
        return DeliverableUnits(system=system, channel=channel,
                                mass=mass, mass_inertia=mass_inertia, **one)

    # The solver set's derived dimensions are the base ones combined, so the deck
    # is dimensionally consistent (D-19): N*mm = N x mm, MPa = N / mm^2. The human
    # set uses the units an engineering document reads in (N*m, kPa) and is
    # deliberately inconsistent against a mm length -- see ``is_consistent``.
    moment = (
        Dimension(LB_IN_TO_N_MM, "N·mm") if solver
        else Dimension(LB_IN_TO_N_M, "N·m")
    )
    pressure = (
        Dimension(PSI_TO_MPA, "MPa") if solver
        else Dimension(PSI_TO_KPA, "kPa")
    )
    mass = (Dimension(LB_TO_TONNE, "t") if solver
            else Dimension(LB_TO_KG, "kg"))
    mass_inertia = (Dimension(LB_IN2_TO_TONNE_MM2, "t·mm²") if solver
                    else Dimension(LB_IN2_TO_KG_M2, "kg·m²"))
    return DeliverableUnits(
        system=system,
        channel=channel,
        force=Dimension(LBF_TO_N, "N"),
        length=Dimension(IN_TO_MM, "mm"),
        moment=moment,
        torque=Dimension(FT_LB_TO_N_M, "N·m"),
        pressure=pressure,
        mass=mass,
        mass_inertia=mass_inertia,
    )


def unit_system_from(value: object, default: UnitSystem = UnitSystem.IMPERIAL) -> UnitSystem:
    """Parse a persisted/CLI unit-system string into a :class:`UnitSystem`.

    Anything unrecognised -- including ``None`` and ``""`` -- falls back to
    ``default`` (Imperial). A project file is not a place to raise: an unreadable
    preference must degrade to the documented default, never block the load of an
    otherwise-valid project.
    """
    if isinstance(value, UnitSystem):
        return value
    try:
        return UnitSystem(str(value).strip().lower())
    except (ValueError, AttributeError):
        return default


def system_name(system: UnitSystem) -> str:
    """The display name of a unit system, as an in-band statement spells it."""
    return "Imperial" if system == UnitSystem.IMPERIAL else "SI"


def units_statement(u: DeliverableUnits) -> str:
    """The in-band unit statement a deliverable carries, e.g. ``SI (N, mm, N·mm, MPa)``.

    Every exported file states its unit system in itself -- a header comment in a
    BDF, a header row or unit-suffixed column in a CSV, the title page and
    manifest in the report. A deliverable whose units must be inferred from the
    magnitude of its numbers is non-conforming (SUMMARY_REPORT.md 3.5).

    All four dimensions are named, pressure included: it is the dimension where a
    wrong set hides most easily (kPa vs. MPa is a silent 1000x, exactly as N*m vs.
    N*mm is -- see :meth:`DeliverableUnits.is_consistent`), and the tail/control
    solver CSVs carry a pressure column.
    """
    return (
        f"{system_name(u.system)} ({u.force.label}, {u.length.label}, "
        f"{u.moment.label}, {u.pressure.label})"
    )


#: Significant digits every deliverable value is canonicalised to before it is
#: printed, in any channel. See :func:`canonical`.
CANONICAL_SIG = 12


def canonical(value: float) -> float:
    """``value`` rounded to :data:`CANONICAL_SIG` digits, so a rounding tie cannot flip.

    **The one owner of printed-value reproducibility** (``CLAUDE.md`` rule 3).
    A computed load is not reproducible to the digits a deliverable prints: the
    arithmetic reassociates across platforms (x86 vs ARM, different libm/FMA
    builds) and the last bits differ. When a value lands on the decimal
    **rounding tie** of its last printed digit, round-half-even turns on exactly
    those bits, and the same load prints two different strings.

    It has now bitten twice, in two channels, with one cause:

    * the human channel -- ``-687258.0000000001`` against ``-687257.9999999999``,
      the same load through one more cosine, printing ``-6.873e+05`` two ways
      (``report.render._num``);
    * the solver channel -- ``-341426.25`` in the regional jet's ``MOMENT``
      cards, sitting 0.0 ulp from the tie of its seventh digit and printing
      ``-3.414262E+05`` here and ``-3.414263E+05`` on the Linux CI leg
      (``export.deck_format.fmt``).

    Both were found the same way -- the frozen Imperial digest passing on the
    developer's Mac and failing in CI -- and the second is why this became one
    function instead of a second copy of the first.

    Twelve digits is chosen to sit **between** the two scales: four orders above
    a double's ulp, so any platform difference is absorbed, and well above the
    4-7 digits a deliverable states, so no digit a reader relies on is disturbed.
    Measured over the six baseline examples, 159,407 emitted solver values: 248
    were tie-fragile under +-3 ulp before, none after, and 22 printed strings
    moved -- every one a value already on a tie, where the last digit carried no
    information to lose.

    The residual knife edge is a value within an ulp of a *twelfth*-digit
    boundary, which no quantization removes and no deliverable distinguishes.
    """
    return float(f"{value:.{CANONICAL_SIG}g}")  # note 65 exempt: the quantization owner, arithmetic


# --------------------------------------------------------------------------- #
# The delivered-precision formatter (design note 65), moved here from
# ``report/render.py`` at #338 so calc-side text can reach it without importing
# the report layer; ``report.render`` re-exports both names unchanged.
# --------------------------------------------------------------------------- #
class NonFiniteValue(Exception):
    """A NaN or an infinity reached a delivered cell (#303).

    No delivered quantity has one: it is an upstream defect (a lookup that
    found nothing, a division by zero), and printing ``nan`` or ``inf`` would
    ship it. Raised by :func:`format_value`, never caught by a renderer.

    **Deliberately not a** :class:`ValueError` (#316). The report and package
    paths turn a missing input into a stated absence by catching
    :class:`~sloads.models.MissingInputError`, and a good many catch a plain
    ``ValueError`` for a geometry the calc declines; as a ``ValueError``
    subclass this was caught by every one of them, and a NaN became an empty
    section or a file missing from the package. Derived from ``Exception``, it
    passes every narrowed handler, and the handler that could still catch it
    (``except Exception``, a bare ``except``) is refused everywhere in
    ``sloads/`` by ``tests/test_report_absence.py``. It is not in
    :data:`sloads.models.REFUSALS` and subclasses neither member.
    """



def format_value(value: float, units: str = "", *, signed: bool = False) -> str:
    """Format one numeric cell for a table, a CSV or the text report.

    Public since G8.1 (it was ``_fmt``; ``tests/test_results_review.py``
    imported it across the module boundary, which the M4-12b public-symbol
    contract makes a defect rather than a shortcut).

    **The rule is the unit's, not the caller's** (design note 65). ``units`` is
    the Imperial unit string the value carries -- ``lv.units``, or the
    ``content.py`` dimension label -- and :func:`sloads.units.delivered_precision`
    says what it prints at: a fixed decimal count (a load to the pound, a
    station to 0.1 in, an angle to 0.01 deg), or four significant figures for
    a dimensionless quantity. Neither branch ever switches to exponent form
    inside the delivered window (below 1e-4 or at 1e9 and above nothing
    sloads delivers lives, and there the plain spelling would be worse), and
    a significant trailing zero is kept, so two cells of one column read at
    one precision. A non-zero fixed-decimal cell smaller than one unit of its
    row's last decimal falls to the significant-figure rule (D-65.3 as
    amended): a 0.3 lb-in moment prints ``0.3000`` and a 0.7 lb load
    ``0.7000``, where rounding at the row would print ``0`` or ``1``. An ``int`` with no fixed-decimal row
    prints as itself (a count, a case number); one with a row prints at the
    row, so a typed ``170`` kt and a loaded ``170.0`` are one cell.

    **Quantized first, because a printed byte may not hang on the last ulp**
    (``CONVENTIONS.md`` §7 "platform-stable deliverable bytes", #147):
    ``units.canonical`` rounds to twelve significant figures before anything
    is formatted, so a platform's last-ulp disagreement in ``sin``/``cos``
    cannot move a rounding tie. Before note 65 the function had two far-apart
    spellings (an integral value in full, everything else ``%.4g``) and the
    quantization was what kept ``-687258.0`` and ``-687257.9999999999`` on the
    same side of that cliff; the cliff is gone and the quantization stays.

    **A NaN or an infinity is refused** with :class:`NonFiniteValue` naming the
    unit, rather than printed as ``nan``/``inf`` or failing inside the
    quantization (#303).

    ``signed`` writes ``+`` before a non-negative cell, for a sentence that
    states a direction by its sign (a closure increment, a residual); the
    digits are the row's either way (#312).
    """
    text = _unsigned_format(value, units)
    return "+" + text if signed and not text.startswith("-") else text


def _unsigned_format(value: float, units: str) -> str:
    decimals = delivered_precision(units)
    if isinstance(value, int) and not isinstance(value, bool) and decimals is None:
        return str(value)            # a count, a case number
    if not math.isfinite(value):
        raise NonFiniteValue(f"a delivered {units or 'dimensionless'} cell is {value!r}")
    value = canonical(float(value))
    if value == 0.0:
        return "0" if decimals is None else f"{0.0:.{decimals}f}"  # note 65 exempt: the owner
    if decimals is not None and abs(value) >= 10.0 ** (DELIVERED_FLOOR_SIG - 1 - decimals):
        return f"{value:.{decimals}f}"  # note 65 exempt: the owner
    return _significant(value)


def _significant(value: float) -> str:
    """``value`` at :data:`DELIVERED_SIG` significant figures, plain decimal
    with trailing zeros kept; exponent form only outside the delivered window."""
    magnitude = abs(value)
    if magnitude < 1e-4 or magnitude >= 1e9:
        return f"{value:.{DELIVERED_SIG - 1}e}"  # note 65 exempt: the owner
    exponent = math.floor(math.log10(magnitude))
    decimals = max(DELIVERED_SIG - 1 - exponent, 0)
    text = f"{value:.{decimals}f}"  # note 65 exempt: the owner
    # rounding can carry into a new digit (9.9995 -> "10.000"): re-derive once
    if abs(float(text)) >= 10.0 ** (exponent + 1) and decimals > 0:
        text = f"{value:.{decimals - 1}f}"  # note 65 exempt: the owner
    return text


# --------------------------------------------------------------------------- #
# Text that carries a number (#338)
# --------------------------------------------------------------------------- #
class Quantity(NamedTuple):
    """One number inside a :class:`UnitText`: the canonical Imperial value, the
    Imperial unit string a ``LoadValue`` would carry (``"in"``, ``"lb"``,
    ``"lb-in"``, ...), and the ``quantity`` hint that tells a weight (``"mass"``,
    lb -> kg) from a force (lb -> N), exactly as :func:`convert_results` reads it."""

    value: float
    units: str
    quantity: str = ""
    #: A group name: every quantity of one sentence sharing it prints through
    #: :func:`shown_apart` in the system rendered, so two values whose
    #: contract is equality never print as one number in kg where they differ
    #: in lb (#243, #339). Empty prints at the unit's row.
    apart: str = ""


@dataclass(frozen=True)
class UnitText:
    """A sentence whose numbers are rendered in the channel it is written to (#338).

    **The one owner of a calc-side sentence that states a number.** A calc
    builder has no unit system -- a provenance note is resolved once and
    written into an Imperial deck, an SI deck and a document alike -- so a
    number formatted into a string at build time could never follow the
    channel: :func:`convert_results` converts values, never text, and before
    #338 an SI deck said "side of body ASSUMED at BL 23.00 in" beside GRIDs in
    mm. Here the number stays a :class:`Quantity` until :meth:`render`, which
    converts it through the same tables a ``LoadValue`` goes through and prints
    it through :func:`format_value` at its unit's precision (design note 65).

    Build one with :func:`unit_text`. **There is no implicit ``str()``**: a
    consumer says which system it is writing (``render(system)``), so a note
    cannot reach an SI artifact in Imperial by being formatted into an f-string.
    ``+`` joins two (or a ``UnitText`` and a plain string) without rendering.
    """

    template: str = ""
    quantities: Tuple[Quantity, ...] = ()

    def render(self, system: "UnitSystem") -> str:
        """The sentence with every quantity in ``system`` (airspeed and altitude
        stay aviation-standard, as everywhere)."""
        shown = [_convert(q, system) for q in self.quantities]
        texts = [format_value(v, label) for v, label in shown]
        for group in {q.apart for q in self.quantities if q.apart}:
            idx = [i for i, q in enumerate(self.quantities) if q.apart == group]
            for i, text in zip(idx, shown_apart([shown[i][0] for i in idx], shown[idx[0]][1])):
                texts[i] = text
        return self.template.format(*(f"{t} {label}" if label else t
                                      for t, (_, label) in zip(texts, shown)))

    def __bool__(self) -> bool:
        return bool(self.template)

    def __str__(self) -> str:
        raise TypeError(
            "a UnitText has no implicit text: render it in the system being "
            "written (UnitText.render(system), #338)")

    def __add__(self, other: "UnitText | str") -> "UnitText":
        if isinstance(other, str):
            other = unit_text(other)
        if not isinstance(other, UnitText):
            return NotImplemented
        return UnitText(self.template + other.template, self.quantities + other.quantities)

    def __radd__(self, other: str) -> "UnitText":
        if isinstance(other, str):
            return unit_text(other) + self
        return NotImplemented

    @classmethod
    def join(cls, sep: str, parts: "Sequence[UnitText]") -> "UnitText":
        """``sep.join`` for sentences, keeping every quantity live."""
        out = cls()
        for i, part in enumerate(parts):
            out = out + (sep if i else "") + part
        return out


def unit_text(*parts: "str | Quantity") -> UnitText:
    """A :class:`UnitText` from prose and quantities in reading order::

        unit_text("side of body ASSUMED at BL ", Quantity(y, "in"), ".")
    """
    template, quantities = [], []
    for part in parts:
        if isinstance(part, Quantity):
            template.append("{}")
            quantities.append(part)
        else:
            template.append(part.replace("{", "{{").replace("}", "}}"))
    return UnitText("".join(template), tuple(quantities))


def _convert(q: Quantity, system: "UnitSystem") -> Tuple[float, str]:
    """One quantity's value and label in ``system``."""
    if system == UnitSystem.SI:
        conv = (_SI_BY_QUANTITY.get(q.quantity) if q.quantity else None) or _RESULT_TO_SI.get(q.units)
        if conv is not None:
            return q.value * conv[0], conv[1]
    return q.value, q.units


def shown_apart(values: Sequence[float], units: str = "") -> List[str]:
    """``values`` printed at their row (:func:`format_value`), widened to the
    first common decimal count at which every two values that differ print
    differently (#243).

    For a check whose contract is exact equality -- a derived read of a single
    owner -- any difference is the defect, and a 0.4 lb drift printed at the
    pound row reads ``5000 lb ... 5000 lb``. Values that agree print at the
    row; one decimal count serves the whole sentence, so its numbers stay
    comparable. A :class:`UnitText` applies it per :attr:`Quantity.apart`
    group in the system it renders (#339).
    """
    exact = [canonical(float(v)) for v in values]

    def apart(texts: List[str]) -> bool:
        return all(texts[i] != texts[j]
                   for i in range(len(exact)) for j in range(i + 1, len(exact))
                   if exact[i] != exact[j])

    texts = [format_value(v, units) for v in values]
    if apart(texts):
        return texts
    first = (delivered_precision(units) or 0) + 1
    for decimals in range(first, first + 12):
        widened = [f"{v:.{decimals}f}" for v in exact]  # note 65 exempt: the owner
        if apart(widened):
            return widened
    return texts


#: The empty sentence: the default ``note`` of every provenance record.
NO_TEXT = UnitText()

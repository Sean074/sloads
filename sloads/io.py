"""Project JSON load/save and CSV writing.

The on-disk format is one ``project.json`` per airplane. This module is the only
place that knows how the dataclasses map to JSON, so calc modules stay pure.

A project file looks like::

    {"schema_version": N, "name": "...", "engines": [ ...EngineInput fields... ]}

Only a file at a version :mod:`sloads.migrations` admits reaches the readers
here, so they read the current schema and nothing older (#310).
"""

from __future__ import annotations

import json
import math
import os
import re
import warnings
from dataclasses import MISSING, asdict
from functools import lru_cache
from typing import (
    Any,
    Dict,
    FrozenSet,
    List,
    Optional,
    Sequence,
    Tuple,
    Union,
    get_args,
    get_origin,
    get_type_hints,
)

from . import csv_text
from .constants import ULTIMATE_FACTOR
from .derived import DERIVED_SLICES, refresh_derived
from .migrations import SchemaVersionError, migrate
from .models import (
    SCHEMA_VERSION,
    AeroCoefficientsInput,
    AeroCoeffSet,
    AeroInput,
    AeroSurfaceInput,
    AileronLoadsInput,
    AnalysisKind,
    BodyLoadResult,
    BodyStationLoad,
    CaseRef,
    CertificationBasis,
    CgCase,
    ConcentratedLoad,
    ConditionResult,
    ControlSurfaceLoadResult,
    ControlSurfaceStation,
    CriticalCondition,
    CriticalLoadSet,
    EmpennageInput,
    EngineInput,
    EngineLayout,
    EngineType,
    EngineWeightType,
    EnvelopeResult,
    FlapLoadsInput,
    FlapsDownSectionInput,
    FlightLoadsInput,
    FuelTank,
    FuselageMassInput,
    FuselageMomentInput,
    FuselageOutline,
    FuselageSection,
    FuselageStation,
    GearCarrier,
    GearLeg,
    GeometryInput,
    GroundCaseRole,
    LandingGearGeometry,
    LandingGearInput,
    LandingInput,
    LateralBodyAeroInput,
    LayoutInput,
    LoadingDefinition,
    LoadsResult,
    LoadValue,
    LraMeshInput,
    MachLimitInput,
    MassCase,
    MassComponent,
    MassItem,
    MassItemKind,
    MassResult,
    ModuleResult,
    OneEngineOutInput,
    Project,
    Rotor,
    RotorDirection,
    RotorType,
    SafetyFactorOverride,
    SafetyFactorPolicyInput,
    SelectInput,
    StructuralSpeedsInput,
    SurfaceInput,
    TabLoadsInput,
    TabSpec,
    TailBalanceLoad,
    TailChordResult,
    TailChordStation,
    TailLoadsInput,
    TailMassInput,
    TailSpanResult,
    TailType,
    VdBasis,
    VnPoint,
    VTailLoadsInput,
    WeightEnvelopeInput,
    WeightEstimationInput,
    WeightInput,
    WingCarriage,
    WingCaseEntry,
    WingLoadResult,
    WingMassInput,
    WingStationLoad,
)
from .models.report import (
    REPORT_SCHEMA_VERSION,
    ProjectIdentity,
    ReportSpec,
    RevisionRow,
    SignatureRow,
    default_spec,
)
from .project_schema import dropped_keys
from .report import summary_rows
from .units import UnitSystem, convert_results, unit_system_from
from .validation import safety_factor_valid

# --------------------------------------------------------------------------- #
# Tolerant reader (M2R-7): the one place every ``*_from_dict`` filters a raw dict
# down to its dataclass's fields before the ``cls(**d)`` splat. A file carrying an
# unknown key -- hand-edited, or written by a build whose schema had a field this
# one does not -- must LOAD, dropping the unrecognized field, not crash with
# ``TypeError: __init__() got an unexpected keyword argument``. Since #93 a file
# of another *version* never gets this far (``migrations.migrate`` refuses it), so
# what this guard covers is an unknown key inside an otherwise current file.
# --------------------------------------------------------------------------- #
# --------------------------------------------------------------------------- #
# Numbers in, numbers stored (#76, C210-7 residual). A grid cell rendered from an
# object-typed column comes back as text, so a project saved mid-entry can hold
# ``["45", "0"]`` where a wing corner belongs. Nothing on the read side looked:
# ``_points`` coerced the *shape* (list -> tuple) and passed the members through,
# and every ``_filtered`` splat passed its list straight to the dataclass. The
# file then loaded cleanly and died later, twice over -- ``TypeError: unsupported
# operand type(s) for -: 'str' and 'str'`` in WINGGEOM, and the same in
# ``to_display`` on the retired front-end's layout page, which was the page
# that would otherwise have repaired the corners.
#
# The rule is stated once, for the whole class rather than for the corner that
# found it: a field annotated as a container **of numbers** is loaded as numbers.
# The shapes are read off the dataclass annotations (never a hand-kept list, so a
# new numeric field is covered the day it is added), text that parses is repaired
# with a ``warnings.warn`` the GUI shows as a toast (``project_state.safe_load``,
# the #66/PB-7 channel), and text that does not parse raises ``ValueError`` naming
# the field and the member -- one of the types the load path already catches and
# shows as ``st.error``. Scalars are deliberately NOT *coerced* here: this is the
# grid-writable container class, and a blanket coercion of every numeric field
# would have to reason about ``Optional``, enums and bools as well.
# --------------------------------------------------------------------------- #
# A JSON ``null`` is refused where ``None`` is not a value (#121). The scalar
# half of the same boundary, and the one thing about a scalar this module *can*
# decide without reasoning about coercion: whether the field's own annotation
# admits ``None``. It did not look, so ``"full_down_aileron_deg": null`` loaded
# into a field declared ``float = 0.0`` and the GUI died three modules away
# on ``float(None)`` -- a raw ``TypeError`` out of a widget, on a file this
# module had already accepted. ``None`` is not repairable the way text is (the
# author's intent -- the default, or a value they meant to type -- is not
# recoverable from the file), so it is refused by name rather than defaulted:
# defaulting is the silent zeroing the LIMNZ derive refuses for the same reason
# (#122). The nullable set is read off the annotations, so an ``Optional`` field
# keeps its meaningful ``None`` and a new field is covered the day it is added;
# an unresolvable annotation stays permissive. No project this app writes can
# trip it -- every model field whose default is ``None`` is annotated
# ``Optional`` (guarded in ``tests/test_io_nulls.py``).
# --------------------------------------------------------------------------- #
_NUMBER_TYPES = (float, int)

#: Container shapes this module coerces, as returned by :func:`_numeric_shape`.
_NUMERIC_SHAPES = ("tuple", "list", "points")


def _numeric_shape(hint: Any) -> Optional[str]:
    """The numeric-container shape ``hint`` describes, or ``None``.

    ``"tuple"`` = a fixed numeric tuple (``Vec3``, ``XYPoint``, the 5-coefficient
    sets); ``"list"`` = a list of numbers (``hinges_span_in``); ``"points"`` = a
    list of numeric tuples (the WINGGEOM polylines, the aero curves). A list of
    dataclasses, of strings, or of anything else is not this module's business.
    """
    origin, args = get_origin(hint), get_args(hint)
    if origin is Union:  # Optional[X] -- the container is still a container
        inner = [a for a in args if a is not type(None)]
        return _numeric_shape(inner[0]) if len(inner) == 1 else None
    if origin is tuple:
        members = [a for a in args if a is not Ellipsis]
        return "tuple" if members and all(a in _NUMBER_TYPES for a in members) else None
    if origin is list and args:
        if _numeric_shape(args[0]) == "tuple":
            return "points"
        return "list" if args[0] in _NUMBER_TYPES else None
    return None


@lru_cache(maxsize=None)
def _numeric_containers(cls: Any) -> Dict[str, str]:
    """``{field name: shape}`` for every numeric container ``cls`` declares."""
    try:
        hints = get_type_hints(cls)
    except Exception:  # pragma: no cover  # broad-except: unresolvable forward ref, no calc runs
        return {}
    fields = cls.__dataclass_fields__
    shapes = ((name, _numeric_shape(hint)) for name, hint in hints.items())
    return {name: shape for name, shape in shapes
            if name in fields and shape in _NUMERIC_SHAPES}


def _coerced(value: Any, shape: str, where: str) -> Any:
    """``value`` with every member a number -- parsing text, refusing nonsense.

    ``where`` is the field's name in the message, so the user is told which value
    to fix rather than being handed a bare ``TypeError`` from three modules away.
    One warning per field, not per member: a 20-point polyline read from text is
    one thing that happened, not forty.
    """
    if value is None:
        return None
    repaired: List[str] = []

    def number(raw: Any, at: str) -> float:
        if isinstance(raw, _NUMBER_TYPES) and not isinstance(raw, bool):
            return raw
        try:
            out = float(raw)
        except (TypeError, ValueError):
            raise ValueError(
                f"{at} is {raw!r}, which is not a number. Fix the value in the "
                "project file, or delete the field and re-enter it in the app."
            ) from None
        repaired.append(at)
        return out

    if shape == "tuple":
        out: Any = tuple(number(v, f"{where}[{i}]") for i, v in enumerate(value))
    elif shape == "list":
        out = [number(v, f"{where}[{i}]") for i, v in enumerate(value)]
    else:
        out = [tuple(number(v, f"{where}[{i}][{j}]") for j, v in enumerate(point))
               for i, point in enumerate(value)]
    if repaired:
        warnings.warn(
            f"{where}: {len(repaired)} value(s) were stored as text and were read "
            "as numbers -- check the page they came from and save the project "
            "again (#76)", stacklevel=3)
    return out


@lru_cache(maxsize=None)
def _nullable_fields(cls: Any) -> FrozenSet[str]:
    """The fields of ``cls`` whose annotation admits ``None``.

    ``Optional[X]`` (where ``None`` is a meaningful state -- "not entered", "not
    stated"), plus ``Any``/``object``, which say nothing and so are not this
    module's to refuse. An unresolvable annotation set makes every field
    nullable: the guard stays permissive rather than refusing a file it cannot
    reason about.
    """
    try:
        hints = get_type_hints(cls)
    except Exception:  # pragma: no cover  # broad-except: unresolvable forward ref, no calc runs
        return frozenset(cls.__dataclass_fields__)
    out = set()
    for name in cls.__dataclass_fields__:
        hint = hints.get(name, Any)
        if hint is Any or hint is object or (
                get_origin(hint) is Union and type(None) in get_args(hint)):
            out.add(name)
    return frozenset(out)


def _reject_nulls(cls: Any, d: Dict[str, Any], where: str = "") -> Dict[str, Any]:
    """``d`` unchanged, or ``ValueError`` naming a ``null`` that is not a value.

    The scalar half of this module's read boundary (#121; see the block comment
    above). Called by :func:`_filtered` for the splat path and by hand at the
    head of the ``*_from_dict`` builders that name their fields explicitly, so
    the rule has one owner and one message wherever a raw dict becomes a
    dataclass. ``where`` overrides the class name in the message for a nested
    record whose class name is not what the user sees in the file.
    """
    nullable = _nullable_fields(cls)
    fields = cls.__dataclass_fields__
    for key, value in d.items():
        if value is None and key in fields and key not in nullable:
            raise ValueError(
                f"{where or cls.__name__}.{key} is null, and that field has no "
                "'not entered' state -- null is not one of its values. Give it a "
                "number in the project file, or delete the key to take the "
                "field's default."
            )
    return d


def _need(d: Dict[str, Any], key: str, where: str) -> Any:
    """``d[key]``, refused by name when the file lacks it (#515, P1 rule 9): a
    field with no default cannot be read as one."""
    if key not in d:
        raise ValueError(f"{where}.{key} is not in the project file, and it has no "
                         "default: enter it")
    return d[key]


def _fixed_length(hint: Any) -> Optional[int]:
    """How many numbers a fixed numeric tuple holds (``Vec3`` 3, ``XYPoint`` 2),
    or ``None`` for anything else, a ``Tuple[float, ...]`` included."""
    origin, args = get_origin(hint), get_args(hint)
    if origin is Union:
        inner = [a for a in args if a is not type(None)]
        return _fixed_length(inner[0]) if len(inner) == 1 else None
    if origin is tuple and args and Ellipsis not in args and all(a in _NUMBER_TYPES for a in args):
        return len(args)
    return None


@lru_cache(maxsize=None)
def _fixed_lengths(cls: Any) -> Dict[str, int]:
    """``{field name: length}`` for the fixed numeric tuples ``cls`` declares,
    and for the points of a list of them (keyed ``name[]``)."""
    try:
        hints = get_type_hints(cls)
    except Exception:  # pragma: no cover  # broad-except: unresolvable forward ref, no calc runs
        return {}
    out: Dict[str, int] = {}
    for name, hint in hints.items():
        n = _fixed_length(hint)
        if n is not None:
            out[name] = n
        elif get_origin(hint) is list and get_args(hint):
            n = _fixed_length(get_args(hint)[0])
            if n is not None:
                out[f"{name}[]"] = n
    return out


def _check_lengths(cls: Any, key: str, value: Any) -> None:
    """Refuse, by field, a coordinate that is not the numbers its field holds
    (#477): an empty ``attach`` was an ``IndexError`` in the gear loads and an
    empty ``axle_static`` a bare unpacking error, three modules from the file."""
    lengths = _fixed_lengths(cls)
    n = lengths.get(key)
    if n is not None and value is not None and len(value) != n:
        raise ValueError(f"{cls.__name__}.{key} holds {len(value)} value(s); it is "
                         f"{n} numbers. Fix the value in the project file.")
    n = lengths.get(f"{key}[]")
    if n is not None and value is not None:
        for i, point in enumerate(value):
            if len(point) != n:
                raise ValueError(f"{cls.__name__}.{key}[{i}] holds {len(point)} "
                                 f"value(s); each point is {n} numbers. Fix the "
                                 "value in the project file.")


def _filtered(cls: Any, d: Dict[str, Any], given: Sequence[str] = ()) -> Dict[str, Any]:
    """Keep only the keys of ``d`` that are fields of dataclass ``cls``, with
    every numeric container coerced to numbers and every non-``Optional``
    ``null`` refused (see the block comment above). ``given`` names the fields
    the caller passes to the constructor itself."""
    fields = cls.__dataclass_fields__
    shapes = _numeric_containers(cls)
    _reject_nulls(cls, d)
    # A field with no default has no value to fall back on: refused by name,
    # not as the constructor's bare TypeError (#515).
    for name, spec in fields.items():
        if (name not in d and name not in given and spec.default is MISSING
                and spec.default_factory is MISSING):
            _need(d, name, cls.__name__)
    out: Dict[str, Any] = {}
    for k, v in d.items():
        if k not in fields:
            continue
        shape = shapes.get(k)
        out[k] = _coerced(v, shape, f"{cls.__name__}.{k}") if shape else v
        if shape:
            _check_lengths(cls, k, out[k])
    return out


# --------------------------------------------------------------------------- #
# CaseRef <-> dict (Step D1) -- shared by every result type that carries one:
# VnPoint, CriticalCondition, WingLoadResult, BodyLoadResult, TailChordResult,
# ControlSurfaceLoadResult. ``asdict`` already nests CaseRef correctly on the
# to_dict side (no helper needed there); from_dict needs one since a plain
# ``**dict(d)`` splat would otherwise pass the nested dict straight through as
# ``case_ref`` instead of a CaseRef instance.
# --------------------------------------------------------------------------- #
def _case_ref_from_dict(raw) -> Any:
    return CaseRef(**_filtered(CaseRef, raw)) if raw else None


def _rotor_from_dict(d: Dict[str, Any]) -> Rotor:
    _reject_nulls(Rotor, d)
    return Rotor(
        diameter_in=_need(d, "diameter_in", "Rotor"),
        weight_lb=_need(d, "weight_lb", "Rotor"),
        max_rpm=_need(d, "max_rpm", "Rotor"),
        rotor_type=RotorType(d.get("rotor_type", "T")),
        inertia=d.get("inertia"),
    )


def engine_from_dict(d: Dict[str, Any]) -> EngineInput:
    """Build an :class:`EngineInput` from a plain dict (enum + tuple coercion)."""
    d = dict(d)
    rotors = [_rotor_from_dict(r) for r in d.pop("rotors", []) or []]

    def vec(key):
        v = d.pop(key, (0.0, 0.0, 0.0))
        # Popped before ``_filtered`` sees them, so they take the same coercion
        # by hand (#76): an engine CG is as numeric as a wing corner.
        if v is None:
            return (0.0, 0.0, 0.0)
        out = _coerced(v, "tuple", f"EngineInput.{key}")
        _check_lengths(EngineInput, key, out)   # #477: an empty one was an IndexError
        return out

    engine_cg = vec("engine_cg")
    prop_cg = vec("prop_cg")
    # ``(0, 0, 0)`` is "no thrust line stated" (design note 53, D-53.1), the
    # same sentinel ``LandingGearInput.attach`` uses, so these take ``vec``'s
    # ordinary zero default rather than a nullable of their own.
    thrust_line_aft = vec("thrust_line_aft")
    thrust_line_fwd = vec("thrust_line_fwd")
    engine_type = EngineType(d.pop("engine_type", "R"))
    prop_direction = RotorDirection(d.pop("prop_direction", "CW"))

    return EngineInput(
        engine_type=engine_type,
        engine_cg=engine_cg,
        prop_cg=prop_cg,
        thrust_line_aft=thrust_line_aft,
        thrust_line_fwd=thrust_line_fwd,
        prop_direction=prop_direction,
        rotors=rotors,
        **_filtered(EngineInput, d),
    )


def engine_to_dict(inp: EngineInput) -> Dict[str, Any]:
    """Serialize an :class:`EngineInput` to JSON-friendly primitives."""
    d = asdict(inp)
    d["engine_type"] = inp.engine_type.value
    d["engine_cg"] = list(inp.engine_cg)
    d["prop_cg"] = list(inp.prop_cg)
    d["prop_direction"] = inp.prop_direction.value
    d["thrust_line_aft"] = list(inp.thrust_line_aft)
    d["thrust_line_fwd"] = list(inp.thrust_line_fwd)
    d["rotors"] = [
        {
            **asdict(r),
            "rotor_type": r.rotor_type.value,
        }
        for r in inp.rotors
    ]
    return d


# --------------------------------------------------------------------------- #
# Weight slice <-> dict
# --------------------------------------------------------------------------- #
def _cg_case_from_dict(d: Dict[str, Any]) -> CgCase:
    """Build a :class:`CgCase`, coercing the G-3 ``analyses`` set and ``role``.

    ``analyses`` is a *set* in memory and a sorted list on disk -- JSON has no set,
    and sorting keeps a re-save byte-stable. An absent key means ``{FLIGHT}``,
    so a hand-written case that omits it is a flight case.
    """
    d = dict(d)
    raw = d.pop("analyses", None)
    analyses = ({AnalysisKind(a) for a in raw} if raw
                else {AnalysisKind.FLIGHT})
    role_raw = d.pop("role", None)
    role = GroundCaseRole(role_raw) if role_raw else None
    loading_raw = d.pop("loading", None)
    # ``is not None``, not truthiness: an **empty** loading is a real and distinct
    # statement -- "no discretionary item is aboard", i.e. the minimum flight
    # weight, which is what ``cessna_210``'s CG4 is. It serializes to ``{}``
    # (``_loading_to_dict`` omits empty members), and reading that back as
    # ``None`` would silently return the case to the derived route (D-25c) with
    # no error anywhere. Absence of the key is the only "derive it" state.
    loading = _loading_from_dict(loading_raw) if loading_raw is not None else None
    return CgCase(analyses=analyses, role=role, loading=loading,
                  **_filtered(CgCase, d))


def _loading_from_dict(d: Dict[str, Any]) -> LoadingDefinition:
    """Build a :class:`LoadingDefinition` (D-25); its ballast is a full item row."""
    d = dict(d)
    ballast_raw = d.pop("ballast", None)
    ballast = _mass_item_from_dict(ballast_raw) if ballast_raw else None
    return LoadingDefinition(ballast=ballast, **_filtered(LoadingDefinition, d))


def _cg_case_to_dict(c: CgCase) -> Dict[str, Any]:
    """Serialize a :class:`CgCase`; ``role``/``loading`` are omitted when unset.

    Absent ``loading`` is the pre-v50 shape *and* the live "derive it" state
    (D-25c), so writing it only when set keeps a re-save of an older file
    byte-identical.
    """
    out: Dict[str, Any] = {
        "name": c.name, "weight_lb": c.weight_lb, "xcg": c.xcg, "zcg": c.zcg,
        "analyses": sorted(a.value for a in c.analyses),
    }
    if c.role is not None:
        out["role"] = c.role.value
    if c.loading is not None:
        out["loading"] = _loading_to_dict(c.loading)
    return out


def _loading_to_dict(ld: LoadingDefinition) -> Dict[str, Any]:
    """Serialize a :class:`LoadingDefinition`; empty members are omitted."""
    out: Dict[str, Any] = {}
    if ld.aboard:
        out["aboard"] = list(ld.aboard)
    if ld.fractions:
        out["fractions"] = dict(ld.fractions)
    if ld.ballast is not None:
        out["ballast"] = _mass_item_to_dict(ld.ballast)
    return out


def _mass_item_to_dict(it: MassItem) -> Dict[str, Any]:
    """Serialize one :class:`MassItem` row (the item list and D-25 ballast share it)."""
    return {**asdict(it), "kind": it.kind.value,
            "component": it.component.value if it.component else None,
            "carriage": it.carriage.value if it.carriage else None,
            "gear": it.gear.value if it.gear else None}


def _mass_item_from_dict(d: Dict[str, Any]) -> MassItem:
    d = dict(d)
    kind = MassItemKind(d.pop("kind", "empty"))
    raw = d.pop("component", None)
    # ``None``/absent stays ``None`` -- "not tagged" is a distinct state from any
    # component, and it is what routes the item through
    # ``mass_distribution.infer_component`` rather than silently taking a default.
    component = MassComponent(raw) if raw else None
    # ``None``/absent is "by component" (design note 86 D-86.6), a state of its own.
    raw_carriage = d.pop("carriage", None)
    carriage = WingCarriage(raw_carriage) if raw_carriage else None
    # ``None``/absent is "not a gear row" (#384), like ``component``.
    raw_gear = d.pop("gear", None)
    gear = GearLeg(raw_gear) if raw_gear else None
    return MassItem(kind=kind, component=component, carriage=carriage, gear=gear,
                    **_filtered(MassItem, d))


def weight_from_dict(d: Dict[str, Any]) -> WeightInput:
    """Build a :class:`WeightInput` from a plain dict (enum coercion)."""
    d = dict(d)
    est = d.get("estimation")
    estimation = None
    if est:
        est = dict(est)
        estimation = WeightEstimationInput(
            engine_weight_type=EngineWeightType(est.pop("engine_weight_type", "RF")),
            **_filtered(WeightEstimationInput, est),
        )
    items = [_mass_item_from_dict(it) for it in d.get("items", []) or []]
    env = d.get("envelope")
    envelope = WeightEnvelopeInput(**_filtered(WeightEnvelopeInput, env)) if env else None
    cg_cases = [_cg_case_from_dict(c) for c in d.get("cg_cases", []) or []]
    _reject_nulls(WeightInput, {k: d[k] for k in ("inertia_basis",) if k in d}, "weight")
    return WeightInput(
        estimation=estimation, items=items, envelope=envelope, cg_cases=cg_cases,
        max_landing_weight_lb=float(d.get("max_landing_weight_lb", 0.0) or 0.0),
        max_takeoff_weight_lb=float(d.get("max_takeoff_weight_lb", 0.0) or 0.0),
        max_zero_fuel_weight_lb=float(d.get("max_zero_fuel_weight_lb", 0.0) or 0.0),
        inertia_basis=str(d.get("inertia_basis", "distributed")),
    )


def weight_to_dict(inp: WeightInput) -> Dict[str, Any]:
    """Serialize a :class:`WeightInput` to JSON-friendly primitives."""
    out: Dict[str, Any] = {}
    if inp.estimation is not None:
        est = asdict(inp.estimation)
        est["engine_weight_type"] = inp.estimation.engine_weight_type.value
        out["estimation"] = est
    out["items"] = [_mass_item_to_dict(it) for it in inp.items]
    if inp.envelope is not None:
        out["envelope"] = asdict(inp.envelope)
    if inp.cg_cases:
        out["cg_cases"] = [_cg_case_to_dict(c) for c in inp.cg_cases]
    # The two design-weight SSOTs (G-4 / G-14). Written only when set, so a
    # project that predates them -- or a concept sketch that has not stated them
    # -- keeps the same bytes it had.
    if inp.max_landing_weight_lb:
        out["max_landing_weight_lb"] = inp.max_landing_weight_lb
    if inp.max_takeoff_weight_lb:
        out["max_takeoff_weight_lb"] = inp.max_takeoff_weight_lb
    if inp.max_zero_fuel_weight_lb:
        out["max_zero_fuel_weight_lb"] = inp.max_zero_fuel_weight_lb
    out["inertia_basis"] = inp.inertia_basis
    return out



def _points(raw, where: str = "points") -> List:
    """Coerce a list of JSON [x, y] arrays to (x, y) tuples **of numbers**.

    The polyline path does not go through :func:`_filtered` (the surfaces name
    their fields explicitly), so it calls the same coercer directly rather than
    growing a second, driftable copy of the rule (#76).
    """
    out = _coerced(list(raw or []), "points", where)
    for i, point in enumerate(out):
        if len(point) != 2:   # the same refusal ``_check_lengths`` makes (#477)
            raise ValueError(f"{where}[{i}] holds {len(point)} value(s); each point "
                             "is 2 numbers. Fix the value in the project file.")
    return out


def _opt_float(raw) -> Optional[float]:
    """``float(raw)``, keeping ``None``/absent distinct from a numeric value."""
    return None if raw is None else float(raw)


def _surface_from_dict(d: Dict[str, Any]) -> SurfaceInput:
    _reject_nulls(SurfaceInput, d)
    return SurfaceInput(
        name=_need(d, "name", "SurfaceInput"),
        leading_edge=_points(d.get("leading_edge"), "SurfaceInput.leading_edge"),
        trailing_edge=_points(d.get("trailing_edge"), "SurfaceInput.trailing_edge"),
        symmetric=d.get("symmetric", True),
        elements=d.get("elements", 20),
        tip_cap_width_in=d.get("tip_cap_width_in", 0.0),
        # None = "not entered" (R-7c); an entered 0.25 is kept as entered.
        ref_axis_pct=_opt_float(d.get("ref_axis_pct")),
        # None is meaningful (= "not entered" -> derived default, M4-1 / note 50
        # OR-121), so an absent/null key stays None rather than taking a numeric
        # default here.
        front_spar_x_in=_opt_float(d.get("front_spar_x_in")),
        rear_spar_x_in=_opt_float(d.get("rear_spar_x_in")),
        sob_y_in=_opt_float(d.get("sob_y_in")),
        # v65 (D-54.1): the control's hinge axis; empty = not entered.
        hinge_line=_points(d.get("hinge_line"), "SurfaceInput.hinge_line"),
        # v80 (design note 71 D-71.9): the control-load geometry, from tail_mass.
        control_load_mode=d.get("control_load_mode", "smeared") or "smeared",
        hinges_span_in=[float(v) for v in d.get("hinges_span_in", []) or []],
        actuator_span_in=float(d.get("actuator_span_in", 0.0) or 0.0),
    )


def _fuselage_outline_from_dict(d: Dict[str, Any]) -> FuselageOutline:
    _reject_nulls(FuselageOutline, d)
    return FuselageOutline(
        sections=[
            FuselageSection(x=_need(s, "x", "FuselageSection"),
                            width=_need(s, "width", "FuselageSection"),
                            height=_need(s, "height", "FuselageSection"),
                            z_centre=_opt_float(s.get("z_centre")))
            for s in (_reject_nulls(FuselageSection, sec, "FuselageOutline.sections[]")
                      for sec in d.get("sections", []) or [])
        ],
        # v77 (design note 69 D-69.4): the two body scalars live with the outline.
        body_drag_waterline_z=float(d.get("body_drag_waterline_z", 0.0) or 0.0),
        airplane_length_in=float(d.get("airplane_length_in", 0.0) or 0.0),
        # v80 (design note 71 D-71.7): the body beam's waterline, from fuselage_mass.
        beam_waterline_z=float(d.get("beam_waterline_z", 0.0) or 0.0),
    )


def _landing_gear_from_dict(d: Dict[str, Any]) -> LandingGearGeometry:
    _reject_nulls(LandingGearGeometry, d)
    return LandingGearGeometry(
        main_gear=_gear_from_dict(d.get("main_gear") or {}),
        nose_gear=_gear_from_dict(d.get("nose_gear") or {}),
        tread_in=float(d.get("tread_in", 0.0) or 0.0),
    )


def geometry_from_dict(d: Dict[str, Any]) -> GeometryInput:
    """Build the unified :class:`GeometryInput` from a plain dict (Step G1/G6).

    Reads the current schema only.

    ``surfaces`` is the WINGGEOM planform list; ``parametric`` the embedded
    :class:`LayoutInput`; ``fuselage`` the body outline (``None`` when not
    entered); ``empennage`` (Step G6) the single-source tail + elevator/rudder
    geometry; ``landing_gear`` (Step G6b) the gear geometry.
    """
    _reject_nulls(GeometryInput, d)
    parametric_raw = d.get("parametric")
    parametric = configuration_from_dict(parametric_raw) if parametric_raw else None

    fuselage_raw = d.get("fuselage")
    fuselage = _fuselage_outline_from_dict(fuselage_raw) if fuselage_raw else None

    emp_raw = d.get("empennage") or {}
    htail_raw, vtail_raw = emp_raw.get("htail"), emp_raw.get("vtail")
    empennage = None
    if htail_raw is not None or vtail_raw is not None:
        _reject_nulls(EmpennageInput, emp_raw)
        empennage = EmpennageInput(
            htail=tail_loads_from_dict(htail_raw) if htail_raw else None,
            vtail=vtail_loads_from_dict(vtail_raw) if vtail_raw else None,
        )

    lg_raw = d.get("landing_gear")
    landing_gear = _landing_gear_from_dict(lg_raw) if lg_raw is not None else None

    return GeometryInput(
        surfaces=[_surface_from_dict(s) for s in d.get("surfaces", []) or []],
        parametric=parametric,
        fuselage=fuselage,
        empennage=empennage,
        landing_gear=landing_gear,
        tanks=[_tank_from_dict(t) for t in d.get("tanks", []) or []],
    )


def _tank_from_dict(d: Dict[str, Any]) -> FuelTank:
    d = dict(_reject_nulls(FuelTank, d, "GeometryInput.tanks[]"))
    if not d.get("name"):
        raise ValueError("geometry.tanks[]: a fuel tank has no 'name'")
    if "carrier" in d:
        try:
            d["carrier"] = MassComponent(d["carrier"])
        except ValueError as exc:
            raise ValueError(f"geometry.tanks[] '{d['name']}': carrier: {exc}") from exc
    return FuelTank(**_filtered(FuelTank, d))


def geometry_to_dict(inp: GeometryInput) -> Dict[str, Any]:
    """Serialize the unified :class:`GeometryInput` to JSON-friendly primitives."""
    out: Dict[str, Any] = {
        "surfaces": [
            {
                "name": s.name,
                "leading_edge": [list(p) for p in s.leading_edge],
                "trailing_edge": [list(p) for p in s.trailing_edge],
                "symmetric": s.symmetric,
                "elements": s.elements,
                "tip_cap_width_in": s.tip_cap_width_in,
                "ref_axis_pct": s.ref_axis_pct,
                # Written even when None so "not entered" round-trips explicitly
                # (the assumed-default provenance, M4-1 / note 50 OR-126).
                "front_spar_x_in": s.front_spar_x_in,
                "rear_spar_x_in": s.rear_spar_x_in,
                "sob_y_in": s.sob_y_in,
                # v65 (D-54.1): written even when empty, like the edges -- an
                # empty control trailing_edge is a meaningful state (derive
                # from the parent), so the polyline trio round-trips whole.
                "hinge_line": [list(p) for p in s.hinge_line],
                "control_load_mode": s.control_load_mode,
                "hinges_span_in": list(s.hinges_span_in),
                "actuator_span_in": s.actuator_span_in,
            }
            for s in inp.surfaces
        ]
    }
    if inp.parametric is not None:
        out["parametric"] = configuration_to_dict(inp.parametric)
    if inp.fuselage is not None:
        out["fuselage"] = {
            "sections": [
                {"x": s.x, "width": s.width, "height": s.height,
                 "z_centre": s.z_centre}
                for s in inp.fuselage.sections
            ],
            # v77 (D-69.4): written even at 0 so "derive" round-trips explicitly.
            "body_drag_waterline_z": inp.fuselage.body_drag_waterline_z,
            "airplane_length_in": inp.fuselage.airplane_length_in,
            "beam_waterline_z": inp.fuselage.beam_waterline_z,
        }
    if inp.empennage is not None:
        emp: Dict[str, Any] = {}
        if inp.empennage.htail is not None:
            emp["htail"] = tail_loads_to_dict(inp.empennage.htail)
        if inp.empennage.vtail is not None:
            emp["vtail"] = vtail_loads_to_dict(inp.empennage.vtail)
        if emp:
            out["empennage"] = emp
    if inp.landing_gear is not None:
        lg = inp.landing_gear
        out["landing_gear"] = {
            "main_gear": _gear_to_dict(lg.main_gear),
            "nose_gear": _gear_to_dict(lg.nose_gear),
            "tread_in": lg.tread_in,
        }
    out["tanks"] = [{**asdict(t), "carrier": t.carrier.value} for t in inp.tanks]
    return out


# --------------------------------------------------------------------------- #
# Aero slice <-> dict
# --------------------------------------------------------------------------- #
_SECTION_TABLES = ("twist", "profile_drag", "section_cm")


def _flaps_down_section_from_dict(d: Optional[Dict[str, Any]]) -> Optional[FlapsDownSectionInput]:
    if d is None:
        return None
    _reject_nulls(FlapsDownSectionInput, d)
    return FlapsDownSectionInput(**{
        k: _points(d.get(k), f"FlapsDownSectionInput.{k}") for k in _SECTION_TABLES})


def _aero_surface_from_dict(d: Dict[str, Any]) -> AeroSurfaceInput:
    _reject_nulls(AeroSurfaceInput, d)
    return AeroSurfaceInput(
        name=d.get("name", "wing"),
        section_slope=d.get("section_slope", 0.1075),
        taper_ratio=d.get("taper_ratio", 0.0),
        tip_ratio=d.get("tip_ratio", 0.0),
        tau=d.get("tau"),
        twist=_points(d.get("twist"), "AeroSurfaceInput.twist"),
        target_cl=d.get("target_cl", 1.0),
        profile_drag=_points(d.get("profile_drag"), "AeroSurfaceInput.profile_drag"),
        section_cm=_points(d.get("section_cm"), "AeroSurfaceInput.section_cm"),
        sweep_deg=d.get("sweep_deg", 0.0),
        design_mach=d.get("design_mach", 0.0),
        flaps_down=_flaps_down_section_from_dict(d.get("flaps_down")),
    )


def aero_from_dict(d: Dict[str, Any]) -> AeroInput:
    """Build an :class:`AeroInput` from a plain dict (tuple coercion for twist)."""
    return AeroInput(surfaces=[_aero_surface_from_dict(s) for s in d.get("surfaces", []) or []])


def aero_to_dict(inp: AeroInput) -> Dict[str, Any]:
    """Serialize an :class:`AeroInput` to JSON-friendly primitives."""
    return {
        "surfaces": [
            {
                "name": s.name,
                "section_slope": s.section_slope,
                "taper_ratio": s.taper_ratio,
                "tip_ratio": s.tip_ratio,
                "tau": s.tau,
                "twist": [list(p) for p in s.twist],
                "target_cl": s.target_cl,
                "profile_drag": [list(p) for p in s.profile_drag],
                "section_cm": [list(p) for p in s.section_cm],
                "sweep_deg": s.sweep_deg,
                "design_mach": s.design_mach,
                # Written only when entered, like ``aero_coeffs.flaps_down``.
                **({} if s.flaps_down is None else {"flaps_down": {
                    k: [list(p) for p in getattr(s.flaps_down, k)] for k in _SECTION_TABLES}}),
            }
            for s in inp.surfaces
        ]
    }


# --------------------------------------------------------------------------- #
# Speeds slice <-> dict
# --------------------------------------------------------------------------- #
def speeds_from_dict(d: Dict[str, Any]) -> StructuralSpeedsInput:
    """Build a :class:`StructuralSpeedsInput` from a plain dict (nested MACHLIM)."""
    d = dict(d)
    ml = d.pop("mach_limit", None)
    mach_limit = MachLimitInput(**_filtered(MachLimitInput, ml)) if ml else None
    # F25-2: an unrecognised dive-speed basis is an error, not a silent fallback --
    # quietly reading it as "speed_ratio" would apply the 1.25*VC floor to a project
    # whose author asked for the Mach-margin route, which is the very defect F25-2
    # fixes. VdBasis(...) raises ValueError naming the bad value.
    if d.get("vd_basis") is not None:
        d["vd_basis"] = VdBasis(d["vd_basis"])
    return StructuralSpeedsInput(mach_limit=mach_limit, **_filtered(StructuralSpeedsInput, d))


def speeds_to_dict(inp: StructuralSpeedsInput) -> Dict[str, Any]:
    """Serialize a :class:`StructuralSpeedsInput` to JSON-friendly primitives."""
    return asdict(inp)


# --------------------------------------------------------------------------- #
# Flight-loads slice <-> dict (FLTLOADS input)
# --------------------------------------------------------------------------- #
def _coeff5(raw, where: str = "AeroCoeffSet") -> tuple:
    """Coerce a 5-element coefficient list to a numeric tuple, padding short
    lists with 0. The members go through the shared coercer (#76) so a
    text coefficient is named, not reported as a bare ``float()`` failure."""
    vals = list(raw or [])
    vals = (vals + [0.0] * 5)[:5]
    return _coerced(vals, "tuple", where)


def _aero_coeff_set_from_dict(d: Dict[str, Any]) -> AeroCoeffSet:
    # stall_cl/neg_stall_cl are derived from the parent's clmax_* (M1-1b); accept
    # a legacy per-config value if present, else default and let __post_init__ sync.
    _reject_nulls(AeroCoeffSet, d)
    return AeroCoeffSet(
        name=d.get("name", "CRUISE"),
        stall_cl=d.get("stall_cl", 0.0),
        neg_stall_cl=d.get("neg_stall_cl", 0.0),
        lift=_coeff5(d.get("lift"), "AeroCoeffSet.lift"),
        drag=_coeff5(d.get("drag"), "AeroCoeffSet.drag"),
        moment=_coeff5(d.get("moment"), "AeroCoeffSet.moment"),
        flaps_down=d.get("flaps_down", False),
    )


def _aero_coeff_set_to_dict(c: AeroCoeffSet) -> Dict[str, Any]:
    # stall_cl/neg_stall_cl are the FLTLOADS balance clamp -- authored per config and
    # round-tripped (they can differ slightly from the parent's stall-speed clmax_*;
    # see AeroCoefficientsInput.__post_init__). M1-1b: the *stall-speed* source moved
    # to the parent clmax_*; the FLTLOADS clamp stays here.
    return {
        "name": c.name,
        "stall_cl": c.stall_cl,
        "neg_stall_cl": c.neg_stall_cl,
        "lift": list(c.lift),
        "drag": list(c.drag),
        "moment": list(c.moment),
        "flaps_down": c.flaps_down,
    }


def flight_loads_from_dict(d: Dict[str, Any]) -> FlightLoadsInput:
    """Build a :class:`FlightLoadsInput` from a plain dict."""
    _reject_nulls(FlightLoadsInput, d)
    return FlightLoadsInput(
        xtc=d.get("xtc", 0.0),
        xtf=d.get("xtf", 0.0),
        mn=d.get("mn", 0.1),
        # The one field that already coerced, before #76 made it the rule for
        # every numeric container; it reads through the shared coercer now, so a
        # bad altitude is named rather than raising a bare ``ValueError``.
        altitudes_ft=_coerced(list(d.get("altitudes_ft", [0.0]) or [0.0]),
                              "list", "FlightLoadsInput.altitudes_ft"),
    )


def flight_loads_to_dict(inp: FlightLoadsInput) -> Dict[str, Any]:
    """Serialize a :class:`FlightLoadsInput` to JSON-friendly primitives.

    Note 33 (DS-1): ``mac``/``wing_area_sqft``/``xw``/``zw`` are no longer fields —
    they are read from the planform at their point of use. They were never written,
    so a legacy file's stored copies are ignored exactly as they already were, and
    save->reload stays a no-op.
    """
    return {
        "xtc": inp.xtc,
        "xtf": inp.xtf,
        "mn": inp.mn,
        "altitudes_ft": list(inp.altitudes_ft),
    }


# --------------------------------------------------------------------------- #
# Aero coefficients slice <-> dict (Project.aero_coeffs, Step D4.1)
# --------------------------------------------------------------------------- #
def aero_coefficients_from_dict(d: Dict[str, Any]) -> AeroCoefficientsInput:
    """Build an :class:`AeroCoefficientsInput` from a plain dict."""
    fm = _reject_nulls(FuselageMomentInput, d.get("fuselage_moment") or {},
                       "AeroCoefficientsInput.fuselage_moment") if d.get("fuselage_moment") else None
    lb = _reject_nulls(LateralBodyAeroInput, d.get("lateral_body_aero") or {},
                       "AeroCoefficientsInput.lateral_body_aero") if d.get("lateral_body_aero") else None
    _reject_nulls(AeroCoefficientsInput, d)
    return AeroCoefficientsInput(
        cruise=_aero_coeff_set_from_dict(d["cruise"]) if d.get("cruise") else None,
        flaps_down=_aero_coeff_set_from_dict(d["flaps_down"]) if d.get("flaps_down") else None,
        clmax_clean=float(d.get("clmax_clean", 0.0)),
        clmax_clean_neg=float(d.get("clmax_clean_neg", 0.0)),
        clmax_flap=float(d.get("clmax_flap", 0.0)),
        power_cases=str(d.get("power_cases", "off")),
        fuselage_moment=(
            FuselageMomentInput(
                enabled=bool(fm.get("enabled", False)),
                d_cm_dalpha=float(fm.get("d_cm_dalpha", 0.0)),
            )
            if fm else None
        ),
        lateral_body_aero=(
            LateralBodyAeroInput(
                enabled=bool(lb.get("enabled", False)),
                cy_beta=None if lb.get("cy_beta") is None else float(lb["cy_beta"]),
                cn_beta=None if lb.get("cn_beta") is None else float(lb["cn_beta"]),
            )
            if lb else None
        ),
    )


def aero_coefficients_to_dict(inp: AeroCoefficientsInput) -> Dict[str, Any]:
    """Serialize an :class:`AeroCoefficientsInput` to JSON-friendly primitives."""
    out: Dict[str, Any] = {}
    if inp.clmax_clean:
        out["clmax_clean"] = inp.clmax_clean
    if inp.clmax_clean_neg:
        out["clmax_clean_neg"] = inp.clmax_clean_neg
    if inp.clmax_flap:
        out["clmax_flap"] = inp.clmax_flap
    if inp.power_cases != "off":
        out["power_cases"] = inp.power_cases
    if inp.cruise is not None:
        out["cruise"] = _aero_coeff_set_to_dict(inp.cruise)
    if inp.flaps_down is not None:
        out["flaps_down"] = _aero_coeff_set_to_dict(inp.flaps_down)
    if inp.fuselage_moment is not None:
        out["fuselage_moment"] = {
            "enabled": inp.fuselage_moment.enabled,
            "d_cm_dalpha": inp.fuselage_moment.d_cm_dalpha,
        }
    if inp.lateral_body_aero is not None:
        out["lateral_body_aero"] = {
            "enabled": inp.lateral_body_aero.enabled,
            "cy_beta": inp.lateral_body_aero.cy_beta,
            "cn_beta": inp.lateral_body_aero.cn_beta,
        }
    return out


def _safety_factor(d: Dict[str, Any]) -> float:
    """The persisted per-case safety factor, coerced to a usable value
    (defect M4-14).

    The field is hand-editable (Project JSON Editor / the file itself), so a
    corrupt value must never pass through: anything that is not a positive
    finite number (null, string, bool, NaN/inf, zero, negative) falls back to
    ``ULTIMATE_FACTOR``. The producing module's next run re-stamps the load
    type's own factor either way. ``validation._check_safety_factors`` is the
    advisory companion for in-session values, and the Project JSON Editor
    warns on the raw dict at Apply (both via the shared
    ``validation.safety_factor_valid``)."""
    v = d.get("safety_factor", ULTIMATE_FACTOR)
    return float(v) if safety_factor_valid(v) else ULTIMATE_FACTOR


# --------------------------------------------------------------------------- #
# Envelope slice <-> dict (FLTLOADS result)
# --------------------------------------------------------------------------- #
def _critical_condition_from_dict(d: Dict[str, Any]) -> CriticalCondition:
    return CriticalCondition(
        component=d.get("component", ""),
        label=d.get("label", ""),
        far_reference=d.get("far_reference", ""),
        case=d.get("case"),
        loads=[LoadValue(**_filtered(LoadValue, v)) for v in d.get("loads", []) or []],
        lt25=d.get("lt25"),
        lt50=d.get("lt50"),
        case_ref=_case_ref_from_dict(d.get("case_ref")),
        note=d.get("note", ""),
        safety_factor=_safety_factor(d),
        beta_deg=d.get("beta_deg"),
        cy_beta_fin=d.get("cy_beta_fin"),
        cn_beta_fin=d.get("cn_beta_fin"),
        alpha_tail_deg=d.get("alpha_tail_deg"),
        delta_deg=d.get("delta_deg"),
        q_psf=d.get("q_psf"),
    )


def _vn_point_from_dict(d: Dict[str, Any]) -> VnPoint:
    """One persisted V-n point and the case refs it is the source of."""
    d = dict(d)
    refs = d.pop("case_refs", None) or []
    return VnPoint(case_refs=[r for r in (_case_ref_from_dict(x) for x in refs) if r],
                   **_filtered(VnPoint, d))


def _critical_from_dict(d: Dict[str, Any]) -> CriticalLoadSet:
    """The persisted critical-load set, with stale ``selected_case_ids`` dropped
    **loudly** (schema v39, M4-2 decision 6).

    ``selected_case_ids`` is the one persisted field that references case-id
    *strings*, so the M4-2 renumbering (SELECT's retired W-40.. band, ONENGOUT's
    move to VT-30..) can leave a saved project pointing at ids that no longer
    exist. An id that matches no condition never filtered anything --
    ``CriticalLoadSet.selected()`` and ``filter_by_selected_case_ids`` simply do
    not match it -- so the stale entry silently *widened* the governing-set
    export. Dropping it changes nothing about the result and saying so is the
    only part that is new.

    Filtering is skipped entirely when no condition carries a ``case_ref`` (a
    pre-D1 file, or a set persisted before the ids were minted): there is nothing
    to validate against, and dropping every id there would be the same silent
    widening in the other direction.
    """
    conditions = [_critical_condition_from_dict(c) for c in d.get("conditions", []) or []]
    ids = [str(i) for i in d.get("selected_case_ids", []) or []]
    known = {c.case_ref.case_id for c in conditions if c.case_ref is not None}
    if ids and known:
        stale = [i for i in ids if i not in known]
        if stale:
            warnings.warn(
                "dropping selected_case_ids that match no critical condition: "
                + ", ".join(stale)
                + " (case ids were renumbered by schema v39 / M4-2; re-pick the "
                  "governing set on the Critical Loads page)",
                stacklevel=2,
            )
            ids = [i for i in ids if i in known]
    return CriticalLoadSet(conditions=conditions, selected_case_ids=ids)


def envelope_from_dict(d: Dict[str, Any]) -> EnvelopeResult:
    """Build an :class:`EnvelopeResult` from a plain dict (the persisted V-n data)."""
    critical = d.get("critical")
    return EnvelopeResult(
        vn=[_vn_point_from_dict(p) for p in d.get("vn", []) or []],
        tail_balance=[TailBalanceLoad(**_filtered(TailBalanceLoad, t))
                      for t in d.get("tail_balance", []) or []],
        critical=_critical_from_dict(critical) if critical else None,
    )


def envelope_to_dict(inp: EnvelopeResult) -> Dict[str, Any]:
    """Serialize an :class:`EnvelopeResult` to JSON-friendly primitives."""
    out: Dict[str, Any] = {
        "vn": [asdict(p) for p in inp.vn],
        "tail_balance": [asdict(t) for t in inp.tail_balance],
    }
    if inp.critical is not None:
        out["critical"] = asdict(inp.critical)
    return out


# --------------------------------------------------------------------------- #
# Mass slice <-> dict (WTONECG result)
# --------------------------------------------------------------------------- #
def mass_from_dict(d: Dict[str, Any]) -> MassResult:
    """Build a :class:`MassResult` from a plain dict (the persisted mass props)."""
    return MassResult(cases=[MassCase(**_filtered(MassCase, c)) for c in d.get("cases", []) or []])


def mass_to_dict(inp: MassResult) -> Dict[str, Any]:
    """Serialize a :class:`MassResult` to JSON-friendly primitives."""
    return {"cases": [asdict(c) for c in inp.cases]}


# --------------------------------------------------------------------------- #
# Fuselage-mass slice <-> dict (fuselage net-load input)
# --------------------------------------------------------------------------- #
def fuselage_mass_from_dict(d: Dict[str, Any]) -> FuselageMassInput:
    """Build a :class:`FuselageMassInput` from a plain dict."""
    _reject_nulls(FuselageMassInput, d)
    return FuselageMassInput(
        stations=[FuselageStation(**_filtered(FuselageStation, s))
                  for s in d.get("stations", []) or []],
        stations_are_override=bool(d.get("stations_are_override", False)),
    )


def fuselage_mass_to_dict(inp: FuselageMassInput) -> Dict[str, Any]:
    """Serialize a :class:`FuselageMassInput` to JSON-friendly primitives."""
    return asdict(inp)


# --------------------------------------------------------------------------- #
# SELECT search-input slice <-> dict
# --------------------------------------------------------------------------- #
def select_input_from_dict(d: Dict[str, Any]) -> SelectInput:
    """Build a :class:`SelectInput` from a plain dict."""
    return SelectInput(**_filtered(SelectInput, d))


def select_input_to_dict(inp: SelectInput) -> Dict[str, Any]:
    """Serialize a :class:`SelectInput` to JSON-friendly primitives."""
    return asdict(inp)


# --------------------------------------------------------------------------- #
# Rational tail-loads input slice <-> dict (SELECT)
# --------------------------------------------------------------------------- #
def tail_loads_from_dict(d: Dict[str, Any]) -> TailLoadsInput:
    """Build a :class:`TailLoadsInput` from a plain dict."""
    return TailLoadsInput(**_filtered(TailLoadsInput, d))


def tail_loads_to_dict(inp: TailLoadsInput) -> Dict[str, Any]:
    """Serialize a :class:`TailLoadsInput` to JSON-friendly primitives."""
    return asdict(inp)


# --------------------------------------------------------------------------- #
# Rational vertical-tail-loads input slice <-> dict (SELECT)
# --------------------------------------------------------------------------- #
def vtail_loads_from_dict(d: Dict[str, Any]) -> VTailLoadsInput:
    """Build a :class:`VTailLoadsInput` from a plain dict."""
    return VTailLoadsInput(**_filtered(VTailLoadsInput, d))


def vtail_loads_to_dict(inp: VTailLoadsInput) -> Dict[str, Any]:
    """Serialize a :class:`VTailLoadsInput` to JSON-friendly primitives."""
    return asdict(inp)


# --------------------------------------------------------------------------- #
# One-engine-out input slice <-> dict (ONENGOUT)
# --------------------------------------------------------------------------- #
def one_engine_out_from_dict(d: Dict[str, Any]) -> OneEngineOutInput:
    """Build a :class:`OneEngineOutInput` from a plain dict."""
    return OneEngineOutInput(**_filtered(OneEngineOutInput, d))


def one_engine_out_to_dict(inp: OneEngineOutInput) -> Dict[str, Any]:
    """Serialize a :class:`OneEngineOutInput` to JSON-friendly primitives."""
    return asdict(inp)


# --------------------------------------------------------------------------- #
# Landing / ground-load input slice <-> dict (LGFACTOR + LANDLOAD)
# --------------------------------------------------------------------------- #
def _gear_from_dict(d: Dict[str, Any]) -> LandingGearInput:
    # The three axle points and ``attach`` are ``Vec3``/``XYPoint`` fields, so
    # ``_filtered`` now tuples *and* numbers them (#76); the hand-written
    # ``tuple(...)`` passes that used to live here said less and are gone.
    kw = _filtered(LandingGearInput, d)
    # G-2: absent stays ``None`` -- "carrier not stated" is a distinct state that
    # the ground export refuses on, not a value to default.
    carrier = d.get("carrier")
    kw["carrier"] = GearCarrier(carrier) if carrier else None
    return LandingGearInput(**kw)


def _gear_to_dict(g: LandingGearInput) -> Dict[str, Any]:
    """Serialize one leg; ``carrier`` is written only when stated (G-2)."""
    out = asdict(g)
    out["carrier"] = g.carrier.value if g.carrier is not None else None
    if out["carrier"] is None:
        out.pop("carrier")
    if tuple(out.get("attach") or ()) == (0.0, 0.0, 0.0):
        out.pop("attach", None)
    # G-12a: the same "written only when stated" rule. ``0.0`` is *not stated*,
    # and a project that never entered a leg weight should not gain a field
    # claiming it weighs nothing.
    if not out.get("weight_lb"):
        out.pop("weight_lb", None)
    return out


def landing_from_dict(d: Dict[str, Any]) -> LandingInput:
    """Build a :class:`LandingInput` from a plain dict (the non-geometry LANDLOAD
    params; the weight/CG cases and both design weights left this slice at
    G-3b/G-4/G-14). Step G6b: the gear geometry (``main_gear``/``nose_gear``/
    ``tread_in``) lives in ``geometry.landing_gear``; note 33 (DS-1) removed the
    slice copies it used to be synced onto."""
    return LandingInput(**_filtered(LandingInput, d))


def landing_to_dict(inp: LandingInput) -> Dict[str, Any]:
    """Serialize a :class:`LandingInput` (Step G6b: the gear geometry
    ``main_gear``/``nose_gear``/``tread_in`` is written under
    ``geometry.landing_gear``, not here -- the single stored home). Step M2-6:
    Note 33 (DS-1): the gear geometry and ``wing_area_sqft`` are not fields on this
    slice any more — the gear lives in ``geometry.landing_gear`` and the area is read
    off the wing planform — so there is nothing left to pop."""
    return asdict(inp)


def safety_factors_from_dict(d: Dict[str, Any]) -> SafetyFactorPolicyInput:
    """Build a :class:`SafetyFactorPolicyInput` (design note 90 D-90.4) from a plain dict.

    Only *overrides* are persisted -- the table's derived rows are code
    (:mod:`sloads.load_types`), so a project file records deviations, never the
    regulation. An override that names no registered load type, states no
    basis, or a factor that is not a positive number is refused by name (P1
    rule 9): ignoring it would deliver a factor the user did not intend."""
    from . import load_types

    entered = d.get("overrides", []) or []
    if not isinstance(entered, list):
        raise ValueError("safety_factors.overrides must be a list")
    overrides: List[SafetyFactorOverride] = []
    for i, o in enumerate(entered):
        where = f"safety_factors.overrides[{i}]"
        if not isinstance(o, dict) or "factor" not in o:
            raise ValueError(f"{where} states no factor; an edited load type "
                             "must state its safety factor")
        ov = SafetyFactorOverride(**_filtered(SafetyFactorOverride, o))
        if not ov.load_type:
            raise ValueError(f"{where}.load_type is empty; name a row of the load "
                             "type table (sloads/load_types.py)")
        if ov.load_type not in load_types.KEYS:
            raise ValueError(f"{where}.load_type {ov.load_type!r} is not in the "
                             "register (sloads/load_types.py); name a row of the "
                             "load type table")
        if not safety_factor_valid(ov.factor):
            raise ValueError(f"{where}.factor = {ov.factor!r} for {ov.load_type!r} "
                             "is not a positive number")
        if not str(ov.basis).strip():
            raise ValueError(f"{where}.basis is empty for {ov.load_type!r}; an "
                             "edited safety factor must state why")
        if any(prior.load_type == ov.load_type for prior in overrides):
            raise ValueError(f"{where} edits {ov.load_type!r} a second time; a "
                             "load type has one factor")
        overrides.append(ov)
    return SafetyFactorPolicyInput(overrides=overrides)


def safety_factors_to_dict(inp: SafetyFactorPolicyInput) -> Dict[str, Any]:
    """Serialize the safety-factor override layer."""
    return asdict(inp)


def lra_mesh_from_dict(d: Dict[str, Any]) -> LraMeshInput:
    """Build an :class:`LraMeshInput` (note 56 D-56.4, v66) from a plain dict."""
    return LraMeshInput(**_filtered(LraMeshInput, d))


def lra_mesh_to_dict(inp: LraMeshInput) -> Dict[str, Any]:
    """Serialize the entered LRA node counts, dropping the unstated ones.

    ``None`` means "the default for that member", and an absent key means the
    same thing, so writing the nulls would put four rows of no information into
    every project that touched the page once.
    """
    return {k: v for k, v in asdict(inp).items() if v is not None}


# --------------------------------------------------------------------------- #
# Control-surface load input slices <-> dict (AILERON / FLAPLOAD / TABLOADS)
# --------------------------------------------------------------------------- #
def aileron_loads_from_dict(d: Dict[str, Any]) -> AileronLoadsInput:
    """Build an :class:`AileronLoadsInput` from a plain dict."""
    return AileronLoadsInput(**_filtered(AileronLoadsInput, d))


def aileron_loads_to_dict(inp: AileronLoadsInput) -> Dict[str, Any]:
    """Serialize an :class:`AileronLoadsInput` to JSON-friendly primitives."""
    return asdict(inp)


def flap_loads_from_dict(d: Dict[str, Any]) -> FlapLoadsInput:
    """Build a :class:`FlapLoadsInput` from a plain dict."""
    return FlapLoadsInput(**_filtered(FlapLoadsInput, d))


def flap_loads_to_dict(inp: FlapLoadsInput) -> Dict[str, Any]:
    """Serialize a :class:`FlapLoadsInput` to JSON-friendly primitives."""
    return asdict(inp)


def tab_loads_from_dict(d: Dict[str, Any]) -> TabLoadsInput:
    """Build a :class:`TabLoadsInput` from a plain dict (nested ``tabs``)."""
    tabs = [TabSpec(**_filtered(TabSpec, t)) for t in d.get("tabs", []) or []]
    return TabLoadsInput(tabs=tabs)


def tab_loads_to_dict(inp: TabLoadsInput) -> Dict[str, Any]:
    """Serialize a :class:`TabLoadsInput` to JSON-friendly primitives."""
    return {"tabs": [asdict(t) for t in inp.tabs]}


# --------------------------------------------------------------------------- #
# Wing-mass slice <-> dict (WINGINER input)
# --------------------------------------------------------------------------- #
def wing_mass_from_dict(d: Dict[str, Any]) -> WingMassInput:
    """Build a :class:`WingMassInput` from a plain dict.

    ``panel_weight_lb`` and ``concentrated`` are not fields since v67 (note 63
    D-63.2): the mass lives in the item database, and the reader, which reads
    the current schema only, ignores them.
    """
    d = _reject_nulls(WingMassInput, d)
    raw = d.get("panel_weight_override_lb")
    return WingMassInput(
        tip_root_density_ratio=d.get("tip_root_density_ratio", 1.0),
        inboard_rib_y=d.get("inboard_rib_y", 0.0),
        surface=d.get("surface", "wing"),
        panel_weight_override_lb=_opt_float(raw),
        cases=[WingCaseEntry(**_filtered(WingCaseEntry, c)) for c in d.get("cases", []) or []],
    )


def wing_mass_to_dict(inp: WingMassInput) -> Dict[str, Any]:
    """Serialize a :class:`WingMassInput` to JSON-friendly primitives.

    Note 33 (DS-1): ``dihedral_deg``/``wrp_waterline`` are no longer fields at all
    — the wing plane is resolved at its point of use from the parametric wing
    (:func:`sloads.derived_geometry.wing_plane`). They were never written, so a
    legacy file carrying them still loads unchanged: the keys are simply ignored,
    as they already were. ``panel_weight_override_lb`` is written only when set
    (``None`` = derive, the OV-1 shape), so a project that never overrode keeps
    its bytes."""
    out = asdict(inp)
    if inp.panel_weight_override_lb is None:
        out.pop("panel_weight_override_lb", None)
    return out


# --------------------------------------------------------------------------- #
# Loads slice <-> dict (WINGINER / NETLOADS result)
# --------------------------------------------------------------------------- #
def _wing_load_result_from_dict(d: Dict[str, Any]) -> WingLoadResult:
    return WingLoadResult(
        case=d.get("case", ""),
        nz=d.get("nz", 0.0),
        nx=d.get("nx", 0.0),
        stations=[WingStationLoad(**_filtered(WingStationLoad, s))
                  for s in d.get("stations", []) or []],
        case_ref=_case_ref_from_dict(d.get("case_ref")),
        safety_factor=_safety_factor(d),
        torsion_axis=d.get("torsion_axis", "25% chord"),
        # The concentrated wing masses as applied point loads. Absent from any
        # file written before they were published, and absent is right there:
        # a project that enters no concentrated mass has none.
        point_loads=[ConcentratedLoad(**_filtered(ConcentratedLoad, c))
                     for c in d.get("point_loads", []) or []],
        # The mass state the distribution was built from (note 63 D-63.6);
        # "" on a result written before v67, which is what the field means.
        mass_state=str(d.get("mass_state", "") or ""),
    )


def _body_load_result_from_dict(d: Dict[str, Any]) -> BodyLoadResult:
    return BodyLoadResult(
        case=d.get("case", ""),
        stations=[BodyStationLoad(**_filtered(BodyStationLoad, s))
                  for s in d.get("stations", []) or []],
        case_ref=_case_ref_from_dict(d.get("case_ref")),
        safety_factor=_safety_factor(d),
        mass_state=str(d.get("mass_state", "") or ""),
        # Moment-closure fields (M4-1). An older file lacks them: m_unbalanced
        # defaults to 0.0 and the fitting loads to None. The one-station wing
        # reaction (note 64 D-64.5) is absent from any file written before it
        # and is None there; a pre-note-64 ``closure_artifact`` key is ignored
        # -- the path it marked no longer exists.
        m_unbalanced=float(d.get("m_unbalanced", 0.0) or 0.0),
        r_front=_opt_float(d.get("r_front")),
        r_rear=_opt_float(d.get("r_rear")),
        x_front=_opt_float(d.get("x_front")),
        x_rear=_opt_float(d.get("x_rear")),
        spars_assumed=bool(d.get("spars_assumed", False)),
        x_wing=_opt_float(d.get("x_wing")),
        r_wing=_opt_float(d.get("r_wing")),
        m_wing=_opt_float(d.get("m_wing")),
        wing_station_note=str(d.get("wing_station_note", "") or ""),
    )


def _tail_chord_result_from_dict(d: Dict[str, Any]) -> TailChordResult:
    return TailChordResult(
        case=d.get("case", ""),
        component=d.get("component", ""),
        lt25=d.get("lt25", 0.0),
        lt50=d.get("lt50", 0.0),
        stations=[TailChordStation(**_filtered(TailChordStation, s))
                  for s in d.get("stations", []) or []],
        case_ref=_case_ref_from_dict(d.get("case_ref")),
        far_reference=d.get("far_reference", ""),
        safety_factor=_safety_factor(d),
        alpha_tail_deg=d.get("alpha_tail_deg"),
        beta_deg=d.get("beta_deg"),
        delta_deg=d.get("delta_deg"),
        q_psf=d.get("q_psf"),
    )


def _control_surface_result_from_dict(d: Dict[str, Any]) -> ControlSurfaceLoadResult:
    return ControlSurfaceLoadResult(
        surface=d.get("surface", ""),
        case=d.get("case", ""),
        load_lb=d.get("load_lb", 0.0),
        v_kt=d.get("v_kt", 0.0),
        stations=[ControlSurfaceStation(**_filtered(ControlSurfaceStation, s))
                  for s in d.get("stations", []) or []],
        case_ref=_case_ref_from_dict(d.get("case_ref")),
        safety_factor=_safety_factor(d),
    )


def _tail_span_result_from_dict(d: Dict[str, Any]) -> TailSpanResult:
    """Read one spanwise empennage result (plan 09 T1).

    Tolerant like its siblings: a file written before the tail path existed has
    no such entry at all, and one written by a later build carrying extra keys is
    filtered rather than rejected.
    """
    return TailSpanResult(
        case=d.get("case", ""),
        component=d.get("component", "htail"),
        stations=[WingStationLoad(**_filtered(WingStationLoad, s))
                  for s in d.get("stations", []) or []],
        lt25=d.get("lt25", 0.0) or 0.0,
        lt50=d.get("lt50", 0.0) or 0.0,
        n_case=d.get("n_case", 0.0) or 0.0,
        surface_weight_lb=d.get("surface_weight_lb", 0.0) or 0.0,
        attachment_y=[float(v) for v in d.get("attachment_y", []) or []],
        attachment_assumed=bool(d.get("attachment_assumed", False)),
        attachment_basis=d.get("attachment_basis", ""),
        rh_scale=d.get("rh_scale", 1.0),
        lh_scale=d.get("lh_scale", 1.0),
        planform_assumed=bool(d.get("planform_assumed", False)),
        control_load_mode=d.get("control_load_mode", "smeared"),
        inertia_modelled=bool(d.get("inertia_modelled", True)),
        case_ref=_case_ref_from_dict(d.get("case_ref")),
        safety_factor=_safety_factor(d),
        torsion_axis=d.get("torsion_axis", "25% chord"),
        notes=list(d.get("notes", []) or []),
    )


def loads_from_dict(d: Dict[str, Any]) -> LoadsResult:
    """Build a :class:`LoadsResult` from a plain dict (the persisted loads)."""
    return LoadsResult(
        wing_air=[_wing_load_result_from_dict(r) for r in d.get("wing_air", []) or []],
        wing_inertia=[_wing_load_result_from_dict(r) for r in d.get("wing_inertia", []) or []],
        wing_net=[_wing_load_result_from_dict(r) for r in d.get("wing_net", []) or []],
        body_net=[_body_load_result_from_dict(r) for r in d.get("body_net", []) or []],
        tail_chordwise=[_tail_chord_result_from_dict(r) for r in d.get("tail_chordwise", []) or []],
        control_surface=[_control_surface_result_from_dict(r)
                         for r in d.get("control_surface", []) or []],
        htail_span=[_tail_span_result_from_dict(r) for r in d.get("htail_span", []) or []],
        vtail_span=[_tail_span_result_from_dict(r) for r in d.get("vtail_span", []) or []],
    )


def loads_to_dict(inp: LoadsResult) -> Dict[str, Any]:
    """Serialize a :class:`LoadsResult` to JSON-friendly primitives."""
    return {
        "wing_air": [asdict(r) for r in inp.wing_air],
        "wing_inertia": [asdict(r) for r in inp.wing_inertia],
        "wing_net": [asdict(r) for r in inp.wing_net],
        "body_net": [asdict(r) for r in inp.body_net],
        "tail_chordwise": [asdict(r) for r in inp.tail_chordwise],
        "control_surface": [asdict(r) for r in inp.control_surface],
        "htail_span": [asdict(r) for r in inp.htail_span],
        "vtail_span": [asdict(r) for r in inp.vtail_span],
    }


# --------------------------------------------------------------------------- #
# Configuration & layout slice <-> dict (LayoutInput)
# --------------------------------------------------------------------------- #
def configuration_from_dict(d: Dict[str, Any]) -> LayoutInput:
    """Build a :class:`LayoutInput` from a plain dict.

    Every field is an optional scalar with a default, so unknown keys are ignored
    and missing keys fall back to the dataclass default (additive forward-compat);
    a file with no ``tail_type`` defaults to ``TailType.CONVENTIONAL``. The
    fuselage summaries and the parametric wing scalars the slice used to carry
    left it at v77 (design note 69 D-69.2/D-69.3); ``_hop_76`` moves or drops
    their keys before this reader sees the dict.
    """
    kwargs = dict(_filtered(LayoutInput, d))
    if "tail_type" in kwargs:
        kwargs["tail_type"] = TailType(kwargs["tail_type"])
    return LayoutInput(**kwargs)


def configuration_to_dict(inp: LayoutInput) -> Dict[str, Any]:
    """Serialize a :class:`LayoutInput` to JSON-friendly primitives."""
    return {**asdict(inp), "tail_type": inp.tail_type.value}


# --------------------------------------------------------------------------- #
# Project <-> JSON
# --------------------------------------------------------------------------- #
#: Keys whose non-finite value has a standing rule of its own (see below).
_NON_FINITE_EXEMPT = frozenset({"safety_factor"})


def non_finite_paths(value: Any, where: str = "") -> List[str]:
    """One sentence per non-finite number in a parsed project dict (#529 item 30).

    Python's JSON reader accepts ``NaN``, ``Infinity`` and ``-Infinity``, which
    JSON itself does not, so a file can carry a number no field can hold: a NaN
    in ``flight_loads.xtc`` became an unnamed solver non-convergence three
    modules on. Each sentence starts with the value's JSON path (P1 rule 9).

    A persisted ``safety_factor`` is exempt: its own standing rule (M4-14,
    design note 90 Q3) reads any value that is not a positive finite number as
    the default, and the producing module's next run restores the load type's.
    """
    out: List[str] = []
    if isinstance(value, float) and not math.isfinite(value):
        token = "NaN" if math.isnan(value) else ("Infinity" if value > 0 else "-Infinity")
        out.append(f"{where or '(top level)'}: {token} is not a value")
    elif isinstance(value, dict):
        for key, item in value.items():
            if key in _NON_FINITE_EXEMPT:
                continue
            out += non_finite_paths(item, f"{where}.{key}" if where else str(key))
    elif isinstance(value, (list, tuple)):
        for i, item in enumerate(value):
            out += non_finite_paths(item, f"{where}[{i}]")
    return out


def refuse_non_finite(d: Dict[str, Any]) -> Dict[str, Any]:
    """``d`` unchanged, or ``ValueError`` naming every non-finite number in it."""
    bad = non_finite_paths(d)
    if bad:
        raise ValueError("; ".join(bad) + ". Enter a number in the project file.")
    return d


def project_from_dict(d: Dict[str, Any]) -> Project:
    """Build a :class:`Project` from a **current-schema** dict.

    The dict passes :func:`sloads.migrations.migrate` first, which pre-production
    is a gate rather than a chain (#93): it admits the current
    :data:`SCHEMA_VERSION` and refuses everything else. Everything below
    therefore reads exactly one schema; there are no ``legacy_*`` parameters and
    no key-presence sniffing left in the readers.

    A dict that is not a current-version project -- an older file, a newer one,
    or any JSON that never was a project -- raises
    :class:`sloads.migrations.SchemaVersionError` there. The bare
    :class:`EngineInput` file of the Phase-0 ``engloads`` era went out with the
    hops (#93): it carries no ``schema_version``, so the gate refuses it, which
    is the same discrimination the key-sniffing ``is_project_dict`` did and one
    the reader no longer has to make.

    A non-finite number anywhere in ``d`` (``NaN``, ``Infinity``, which Python's
    JSON reader accepts) is refused first, by its JSON path
    (:func:`refuse_non_finite`, #529 item 30): every load -- file, upload, the
    JSON editor -- reaches this function.
    """
    d = migrate(refuse_non_finite(d))
    dropped = dropped_keys(d)
    if dropped:
        # Tolerant, not silent (design note 82 D-82.8): the key is still dropped.
        warnings.warn(
            f"this project file has {len(dropped)} field(s) sloads does not know, and "
            f"they were not read: {', '.join(dropped)}. Check the spelling, or that the "
            "field has not moved", stacklevel=2)
    if True:
        weight = d.get("weight")
        geometry = d.get("geometry")
        speeds = d.get("speeds")
        aero = d.get("aero")
        aero_coeffs = d.get("aero_coeffs")
        flight_loads = d.get("flight_loads")
        envelope = d.get("envelope")
        mass = d.get("mass")
        wing_mass = d.get("wing_mass")
        fuselage_mass = d.get("fuselage_mass")
        select_input = d.get("select_input")
        aileron_loads = d.get("aileron_loads")
        flap_loads = d.get("flap_loads")
        tab_loads = d.get("tab_loads")
        one_engine_out = d.get("one_engine_out")
        landing = d.get("landing")
        safety_factors = d.get("safety_factors")
        lra_mesh = d.get("lra_mesh")
        loads = d.get("loads")
        engines, layout = _engines_from_dict(d)
        weight_slice = weight_from_dict(weight) if weight else None
        project = Project(
            schema_version=d.get("schema_version", SCHEMA_VERSION),
            name=d.get("name", ""),
            engineer=d.get("engineer", ""),
            date=d.get("date", ""),
            revision=d.get("revision", ""),
            checked_by=d.get("checked_by", ""),
            approved_by=d.get("approved_by", ""),
            description=d.get("description", ""),
            # v38: absent (every pre-v38 file) reads as Imperial, so an older
            # project's deliverables render exactly as they do today.
            unit_system=unit_system_from(d.get("unit_system")).value,
            # Transient: what the hop chain had to say (never written back).
            migration_notes=[str(n) for n in d.get("migration_notes", []) or []],
            engines=engines,
            engine_layout=layout,
            weight=weight_slice,
            geometry=geometry_from_dict(geometry) if geometry else None,
            speeds=speeds_from_dict(speeds) if speeds else None,
            aero=aero_from_dict(aero) if aero else None,
            aero_coeffs=aero_coefficients_from_dict(aero_coeffs) if aero_coeffs else None,
            flight_loads=flight_loads_from_dict(flight_loads) if flight_loads else None,
            # ``envelope`` and ``loads`` are not read (#514): see below.
            mass=mass_from_dict(mass) if mass else None,
            wing_mass=wing_mass_from_dict(wing_mass) if wing_mass else None,
            tail_mass=[TailMassInput(**_filtered(TailMassInput, t))
                       for t in d.get("tail_mass", []) or []],
            fuselage_mass=fuselage_mass_from_dict(fuselage_mass) if fuselage_mass else None,
            select_input=select_input_from_dict(select_input) if select_input else None,
            # tail_loads / vtail_loads are not Project fields (Step G6): the tail
            # geometry is geometry.empennage.
            aileron_loads=aileron_loads_from_dict(aileron_loads) if aileron_loads else None,
            flap_loads=flap_loads_from_dict(flap_loads) if flap_loads else None,
            tab_loads=tab_loads_from_dict(tab_loads) if tab_loads else None,
            one_engine_out=one_engine_out_from_dict(one_engine_out) if one_engine_out else None,
            landing=landing_from_dict(landing) if landing else None,
            # v46: absent (every pre-v46 file, and every shipped fixture) means no
            # override -- the governing table is the regulation's own factors.
            safety_factors=(safety_factors_from_dict(safety_factors)
                            if safety_factors else None),
            lra_mesh=lra_mesh_from_dict(lra_mesh) if lra_mesh else None,
            certification_basis=_basis_from_dict(d),
        )
        # #514: a stored ``envelope`` or ``loads`` slice is a result of inputs
        # the file may no longer hold. It used to be taken as it stood: a CG
        # weight changed in the file left the V-n matrix, the selection, the
        # tail and fuselage files and the deck 11 to 12 % off, with no message.
        # Read-only means replaced (D-82.7): neither slice is read, each is
        # derived from the inputs where it is used, and the file's reader is
        # told once (D-82.8's channel).
        unread = [name for name, value in (("envelope", envelope), ("loads", loads))
                  if value]
        if unread:
            warnings.warn(
                f"the file's stored {' and '.join(unread)} result "
                f"slice{'s are' if len(unread) > 1 else ' is'} not read: sloads "
                "derives it from the file's inputs (design note 82 D-82.7)",
                stacklevel=2)
        # #515: a field the file lacks is read as the model's default, and the
        # default of a physical input is a number a load is then delivered from.
        # Named once, on the same two channels a migration note takes.
        absent = absent_inputs(project, d)
        if absent:
            note = (f"this project file lacks {len(absent)} input field(s), and each "
                    "was read as the program's default, not as an entry: "
                    f"{', '.join(absent)}. Enter each one, or check its spelling "
                    "and place")
            project.migration_notes.append(note)
            warnings.warn(note, stacklevel=2)
        # A result slice in a file is a copy of what the inputs derive, and the
        # inputs may have been written by something else (design note 82 D-82.7).
        try:
            refresh_derived(project)
        # refusal: text where a weight belongs derives nothing; the file still opens
        except TypeError:
            for name in DERIVED_SLICES:
                setattr(project, name, None)
        # A layout/count disagreement is flagged, not refused: the file still
        # loads so the page it came from can fix it (#66, PB-7). The GUI's load
        # path shows the warning as a toast.
        problem = project.engine_layout_problem()
        if problem:
            warnings.warn(f"{problem}; fix the engine layout on the Engine Mount page",
                          stacklevel=2)
        # Part 25 with a Part 23 category: flagged once, the file still opens,
        # and every registered runner refuses by the same sentence (D-80.3).
        problem = project.basis_problem()
        if problem:
            warnings.warn(f"{problem}; results are withheld until the category is C",
                          stacklevel=2)
        return project


#: Top-level keys :func:`absent_inputs` does not compare: results the loader
#: derives or does not read, and what is not an input.
_NOT_INPUT_KEYS = frozenset({"schema_version", "migration_notes", "envelope", "loads",
                             *DERIVED_SLICES})


def absent_inputs(project: Project, given: Dict[str, Any]) -> List[str]:
    """The numeric input fields sloads writes for ``project`` that ``given``,
    the file it was read from, does not hold (#515, P1 rule 9).

    Each was read as its model default: a zero strut stroke, a zero rudder
    travel, a zero rpm. The comparison is against the writer, not against any
    one reader, so a field read by a hand-written ``d.get(key, 0.0)`` is found
    as surely as one read through ``_filtered``, and a field added tomorrow is
    covered the day the writer writes it. A list index prints as ``[]`` and a
    repeated field is named once. A whole section the file lacks and the writer
    fills is named as the section; a list shorter than the one written (a
    coefficient set padded with zeros, an empty altitude list read as sea
    level) is named with both lengths. A field written as ``null`` (blank:
    derived) is named when the file lacks the key, since a file sloads wrote
    holds the ``null``. A table the file lacks is named too, a coordinate pair
    as its section and a table the model starts empty as the table (#477): a
    deleted axle position was read as the datum and a deleted wing twist as
    none. Text and flags are not compared: only a number is a load's input here.
    """
    found: Dict[str, None] = {}

    def number(v: Any) -> bool:
        return isinstance(v, (int, float)) and not isinstance(v, bool)

    def walk(written: Any, got: Any, path: str) -> None:
        if isinstance(written, dict) and isinstance(got, dict):
            for key, value in written.items():
                here = f"{path}.{key}" if path else key
                if not path and key in _NOT_INPUT_KEYS:
                    continue
                if key in got and got[key] is not None:
                    walk(value, got[key], here)
                elif number(value) or (value is None and key not in got):
                    found[here] = None
                elif isinstance(value, (dict, list, tuple)) and value:
                    found[f"{here} (the whole section)"] = None
                elif isinstance(value, (list, tuple)) and key not in got:
                    # A table the file lacks and the model starts empty (a wing
                    # twist, a section moment): read as no twist, no moment (#477).
                    found[f"{here} (the whole table)"] = None
        elif isinstance(written, (list, tuple)) and isinstance(got, list):
            if len(got) < len(written) and all(number(v) for v in written):
                found[f"{path} ({len(got)} of {len(written)} values)"] = None
            for a, b in zip(written, got):
                walk(a, b, f"{path}[]")

    walk(project_to_dict(project), given, "")
    return list(found)


def _basis_from_dict(d: Dict[str, Any]) -> CertificationBasis:
    """The certification basis, absent meaning Part 23 (design note 80 D-80.2).

    A value that is not a basis is refused by name rather than read as Part 23:
    a misspelt ``"part25"`` would otherwise deliver a Part 23 set under a file
    that asked for Part 25 (rule 9).
    """
    raw = d.get("certification_basis")
    if raw is None:
        return CertificationBasis.PART23
    try:
        return CertificationBasis(raw)
    except ValueError:
        allowed = ", ".join(repr(b.value) for b in CertificationBasis)
        raise ValueError(f"certification_basis {raw!r} is not a basis; use one of "
                         f"{allowed}") from None


def _engines_from_dict(d: Dict[str, Any]):
    """Read the engine list + layout."""
    engines = [engine_from_dict(e) for e in d.get("engines") or []]
    layout = d.get("engine_layout")
    return engines, (EngineLayout(layout) if layout else None)


def project_to_dict(project: Project) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "schema_version": project.schema_version,
        "name": project.name,
    }
    if project.engineer:
        out["engineer"] = project.engineer
    if project.date:
        out["date"] = project.date
    # Document control (v36). Written only when set, so a project that never
    # filled them in round-trips byte-identically to a pre-v36 file.
    for _field in ("revision", "checked_by", "approved_by", "description"):
        _value = getattr(project, _field, "")
        if _value:
            out[_field] = _value
    # Deliverable unit preference (v38). Written only when it differs from the
    # default, on the same principle as the document-control fields above: a
    # project that never chose a system round-trips byte-identically to a pre-v38
    # file, and an absent key reads as Imperial.
    if getattr(project, "unit_system", "imperial") != "imperial":
        out["unit_system"] = project.unit_system
    if project.engines:
        out["engines"] = [engine_to_dict(e) for e in project.engines]
        if project.engine_layout is not None:
            out["engine_layout"] = project.engine_layout.value
    if project.weight is not None:
        out["weight"] = weight_to_dict(project.weight)
    if project.geometry is not None:
        out["geometry"] = geometry_to_dict(project.geometry)
    if project.speeds is not None:
        out["speeds"] = speeds_to_dict(project.speeds)
    if project.aero is not None:
        out["aero"] = aero_to_dict(project.aero)
    if project.aero_coeffs is not None:
        out["aero_coeffs"] = aero_coefficients_to_dict(project.aero_coeffs)
    if project.flight_loads is not None:
        out["flight_loads"] = flight_loads_to_dict(project.flight_loads)
    if project.envelope is not None:
        out["envelope"] = envelope_to_dict(project.envelope)
    if project.mass is not None:
        out["mass"] = mass_to_dict(project.mass)
    if project.wing_mass is not None:
        out["wing_mass"] = wing_mass_to_dict(project.wing_mass)
    # Written only when present, so a project with no empennage mass round-trips
    # byte-identically to a pre-v42 file.
    if project.tail_mass:
        out["tail_mass"] = [asdict(t) for t in project.tail_mass]
    if project.fuselage_mass is not None:
        out["fuselage_mass"] = fuselage_mass_to_dict(project.fuselage_mass)
    if project.select_input is not None:
        out["select_input"] = select_input_to_dict(project.select_input)
    # tail_loads / vtail_loads (Step G6) are serialized under geometry.empennage
    # (geometry_to_dict), not as top-level keys -- the single stored home.
    if project.aileron_loads is not None:
        out["aileron_loads"] = aileron_loads_to_dict(project.aileron_loads)
    if project.flap_loads is not None:
        out["flap_loads"] = flap_loads_to_dict(project.flap_loads)
    if project.tab_loads is not None:
        out["tab_loads"] = tab_loads_to_dict(project.tab_loads)
    if project.one_engine_out is not None:
        out["one_engine_out"] = one_engine_out_to_dict(project.one_engine_out)
    if project.landing is not None:
        out["landing"] = landing_to_dict(project.landing)
    # Written only when it carries something: an empty override layer and an
    # absent one are the same statement, and the fixtures must stay byte-for-byte.
    if project.safety_factors is not None and project.safety_factors.overrides:
        out["safety_factors"] = safety_factors_to_dict(project.safety_factors)
    # Same rule as the override layer above: an all-default mesh and an absent
    # one are the same statement, so the fixtures stay byte-for-byte.
    if project.lra_mesh is not None:
        mesh = lra_mesh_to_dict(project.lra_mesh)
        if mesh:
            out["lra_mesh"] = mesh
    if project.loads is not None:
        out["loads"] = loads_to_dict(project.loads)
    # Written only on Part 25 (D-80.2): an absent key is Part 23, so every GA
    # fixture stays byte-for-byte.
    if project.is_part25:
        out["certification_basis"] = project.certification_basis.value
    return out


def read_project_dict(path: str) -> Dict[str, Any]:
    """The raw project dict as written on disk, unmigrated.

    Split out of :func:`load_project` so a caller can hold the file's own dict --
    what :func:`sloads.migrations.source_schema_version` reads, and what the JSON
    editor hands back for editing -- rather than only the built ``Project``.
    """
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def load_project(path: str) -> Project:
    return project_from_dict(read_project_dict(path))


def save_project(project: Project, path: str) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(project_to_dict(project), fh, indent=2)
        fh.write("\n")


#: Longest filename stem :func:`project_filename` produces.
PROJECT_STEM_MAX = 64

#: Suffix every saved / downloaded project file carries (Open lists by it).
PROJECT_SUFFIX = ".project.json"


def project_filename(name: str) -> str:
    """``<stem>.project.json`` for a project called ``name`` -- the one sanitiser
    Save-to-disk and Download share (#65, PB-6).

    Anything outside ``[A-Za-z0-9._-]`` becomes ``_``, runs collapse, edges are
    trimmed, the stem is capped at :data:`PROJECT_STEM_MAX` characters, and a
    name with nothing left is ``project``. A raw name reached the filesystem
    before this: ``ATR 42-300 ("ATR 42-100" prototype … analog) — 2x PW120``
    was legal on macOS, an ``OSError`` on Windows, unreadable in Open either way.
    """
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip())
    stem = re.sub(r"_+", "_", stem).strip("._-")[:PROJECT_STEM_MAX].rstrip("._-")
    return f"{stem or 'project'}{PROJECT_SUFFIX}"


def default_projects_dir() -> str:
    """The default local-disk projects directory (Step D3, decision D-3).

    Resolved from this file's location (repo root / ``projects``) rather than
    the process's current working directory, so it is stable no matter where
    ``streamlit run oracle_app/Oracle.py`` is invoked from. Git-ignored; not
    created
    until the first save.
    """
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(repo_root, "projects")


def list_saved_projects(directory: str) -> List[Tuple[str, float]]:
    """``(filename, mtime)`` for every ``*.project.json`` in ``directory``,
    newest first. Returns ``[]`` if the directory does not exist yet.

    A directory that exists but **cannot be read** answers empty too: it holds no
    projects this process can open, which is the question the sidebar is asking.
    macOS keeps ``~/Desktop`` and friends behind TCC, so an unguarded ``listdir``
    there raises ``PermissionError`` into a page render -- the same defect the
    report page's folder browser hit, swept here in the same change.
    """
    if not os.path.isdir(directory):
        return []
    entries = []
    try:
        names = os.listdir(directory)
    except OSError:
        return []
    for fname in names:
        if fname.endswith(PROJECT_SUFFIX):
            try:
                mtime = os.path.getmtime(os.path.join(directory, fname))
            except OSError:
                continue
            entries.append((fname, mtime))
    entries.sort(key=lambda e: e[1], reverse=True)
    return entries


def project_to_json(project: Project) -> str:
    """Project as a JSON string (for the GUI download button)."""
    return json.dumps(project_to_dict(project), indent=2)


# --------------------------------------------------------------------------- #
# CSV output
# --------------------------------------------------------------------------- #
def _as_conditions(results) -> List[ConditionResult]:
    """Accept a ModuleResult or a bare list of ConditionResult."""
    if isinstance(results, ModuleResult):
        return results.conditions
    return list(results)


def load_cases_csv(
    results,
    header_comment: str = "",
    *,
    system: UnitSystem = UnitSystem.IMPERIAL,
) -> str:
    """Render module results to a CSV string.

    Load-producing modules emit one row per structural load case; modules that
    emit a property table instead (e.g. the mass-properties modules, whose
    ``ConditionResult``s carry no load-case labels) render their
    **data-shaped** summary table (#95, C210-8/27): a registered
    ``report.SUMMARY_SHAPES`` shape (SELECT one line per case, WTENV one row
    per weight/station point), else the generic quantity-per-row table with
    its all-empty columns dropped.

    ``header_comment`` (Step G8.3) is prepended verbatim -- pass
    ``report.csv_comment_block(project)`` so a CSV forwarded on its own still
    states that its loads are LIMIT and who applies the factor. The lines are
    ``#``-prefixed, so a reader needs ``comment="#"``; every in-repo reader was
    audited when this landed.

    One basis (note 49 OR-116): the rows are the calc's own values with plain
    units and the factor stated in the ``SF`` column without being applied. The
    text report and this CSV are two renderings of one module's results; the
    ``channel`` switch note 48 built for them went at #29.

    ``system`` (M4-20 step 3) is the *deliverable* unit system: pass
    :attr:`~sloads.units.UnitSystem.SI` and the whole table is converted once,
    here, before rendering. This is the **only** unit conversion in the human
    export channel -- ``report/render.py`` stays unit-agnostic (it reads each
    ``LoadValue.units`` string and puts it in the column header), so nothing
    downstream needs to learn about unit systems. Callers therefore pass
    *Imperial* results plus ``system=``; passing already-converted results and
    ``system=SI`` would be a double conversion (silently a no-op today, because
    ``N`` has no SI mapping, but not something to rely on).
    """
    conditions = convert_results(_as_conditions(results), system)
    # The one summary-shape dispatch (#95, C210-8/27): the same rows the
    # on-screen table shows -- re-shaping one channel alone would print the
    # same data two ways. A bare list carries no module name and gets the
    # generic shapes.
    rows = summary_rows(getattr(results, "module", ""), conditions)
    if not rows:
        return ""
    import io as _io

    buf = _io.StringIO()
    writer = csv_text.dict_writer(buf, list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return header_comment + buf.getvalue()


def write_load_cases_csv(
    results,
    path: str,
    header_comment: str = "",
    *,
    system: UnitSystem = UnitSystem.IMPERIAL,
) -> None:
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(load_cases_csv(results, header_comment=header_comment,
                                system=system))


# --------------------------------------------------------------------------- #
# The report spec and the issue package (design note 44, OR-17/OR-28 … OR-30)
#
# A report is a document instance, not a property of the airplane, so its
# metadata is its own artifact with its own schema version -- and this stays the
# only dataclass<->JSON mapping in the package, report spec included.
#
# Every *path* the issue package needs is owned here too, beside
# ``project_filename``, so that the report page computes none of them: the oracle
# GUI may not import ``os`` at all (gate G1, ``tests/test_oracle_gui.py``), which
# turns "the page owns no filesystem knowledge" from a convention into something
# the import gate enforces.
# --------------------------------------------------------------------------- #

#: The user's editable spec, inside the issue package directory (OR-28).
#: :data:`sloads.report.oracle_package.PACKAGE_SPEC` is this name, not a second
#: spelling of it (#273).
REPORT_SPEC_FILENAME = "report.json"

#: The builder's as-built stamp -- fingerprint, timestamp, generator (OR-30).
#: Separate from the spec so the build never writes the file the user edits, and
#: G-OR-16's byte-identical rebuild needs no field-exclusion carve-out.
#: :data:`sloads.report.oracle_package.PACKAGE_BUILD` is this name (#273).
BUILD_STAMP_FILENAME = "build.json"

#: Where issue packages live under a project's directory (OR-29).
REPORT_ROOT_DIRNAME = "reports"

#: Longest package directory name :func:`report_package_dirname` produces.
REPORT_DIR_MAX = 64


def report_spec_to_dict(spec: ReportSpec) -> Dict[str, Any]:
    """``ReportSpec`` -> JSON dict, omitting anything empty.

    Same omit-falsy rule as :func:`project_to_dict`: an absent key and an empty
    value are the same statement, so a spec round-trips byte-identically and a
    file gains keys only as its author fills them in. G-OR-11 and G-OR-16 both
    rest on that.
    """
    out: Dict[str, Any] = {"report_schema_version": REPORT_SCHEMA_VERSION}
    for key in ("title", "report_number", "revision", "issue_date",
                "organisation", "customer", "abstract", "introduction",
                "limitations", "distribution", "marking"):
        value = getattr(spec, key)
        if value:
            out[key] = value
    if spec.revisions:
        out["revisions"] = [asdict(r) for r in spec.revisions]
    for key in ("prepared", "checked", "approved"):
        row: SignatureRow = getattr(spec, key)
        if row.name or row.role or row.date:
            out[key] = asdict(row)
    # Written only when it is not the default, exactly as ``project_to_dict``
    # treats ``unit_system``.
    if spec.unit_system != UnitSystem.IMPERIAL:
        out["unit_system"] = spec.unit_system.value
    if spec.excluded_steps:
        out["excluded_steps"] = list(spec.excluded_steps)
    ident = spec.identity
    if any((ident.project_name, ident.designation, ident.fingerprint)):
        out["identity"] = {
            k: v for k, v in {
                "project_name": ident.project_name,
                "designation": ident.designation,
                "fingerprint": ident.fingerprint,
                "fingerprint_version": ident.fingerprint_version,
            }.items() if v
        }
    return out


def report_spec_from_dict(d: Dict[str, Any]) -> ReportSpec:
    """JSON dict -> ``ReportSpec``.

    Unknown keys are dropped rather than refused: a spec written by a later
    milestone that added a field must still open here as the report it is, minus
    what this build cannot show. That is the opposite of ``project_from_dict``'s
    posture, and deliberately so -- a project carries numbers that drive a
    structural result, where a report carries the prose around them.
    """
    version = int(d.get("report_schema_version", REPORT_SCHEMA_VERSION))
    if version > REPORT_SCHEMA_VERSION:
        raise SchemaVersionError(
            f"report.json is schema version {version}; this build reads up to "
            f"{REPORT_SCHEMA_VERSION}. Upgrade sloads to open it.")
    ident_d = d.get("identity") or {}
    identity = ProjectIdentity(
        project_name=str(ident_d.get("project_name", "")),
        designation=str(ident_d.get("designation", "")),
        fingerprint=str(ident_d.get("fingerprint", "")),
        fingerprint_version=int(ident_d.get("fingerprint_version", 0)),
    )

    def _row(key: str) -> SignatureRow:
        raw = d.get(key) or {}
        return SignatureRow(name=str(raw.get("name", "")),
                            role=str(raw.get("role", "")),
                            date=str(raw.get("date", "")))

    return ReportSpec(
        title=str(d.get("title", "")),
        report_number=str(d.get("report_number", "")),
        revision=str(d.get("revision", "")),
        issue_date=str(d.get("issue_date", "")),
        organisation=str(d.get("organisation", "")),
        customer=str(d.get("customer", "")),
        abstract=str(d.get("abstract", "")),
        introduction=str(d.get("introduction", "")),
        limitations=str(d.get("limitations", "")),
        distribution=str(d.get("distribution", "")),
        marking=str(d.get("marking", "")),
        revisions=[RevisionRow(**_filtered(RevisionRow, r))
                   for r in d.get("revisions", [])],
        prepared=_row("prepared"), checked=_row("checked"),
        approved=_row("approved"),
        unit_system=UnitSystem(d.get("unit_system", UnitSystem.IMPERIAL.value)),
        excluded_steps=tuple(str(k) for k in d.get("excluded_steps", [])),
        identity=identity,
    )


def report_spec_to_json(spec: ReportSpec) -> str:
    """The exact bytes :func:`save_report` writes.

    The package builder ships this string as the package's ``report.json``, so
    "the build never rewrites the user's spec" (OR-30) is literally true rather
    than merely intended -- there is one serialiser and both callers use it.
    """
    return json.dumps(report_spec_to_dict(spec), indent=2) + "\n"


def load_report(path: str) -> ReportSpec:
    """Read a ``report.json``.

    Raises like any other loader on a file that exists but cannot be read --
    the error contract (``00_program_overview.md``) is unchanged, and the GUI's
    ``safe_load`` reports it without a new branch. **A file that is simply not
    there is not an error**: G-OR-11 requires a project with no report yet to
    open a blank unsigned draft rather than a traceback, and that is every
    project the first time.
    """
    if not os.path.isfile(path):
        return default_spec()
    with open(path, "r", encoding="utf-8") as fh:
        return report_spec_from_dict(json.load(fh))


def save_report(spec: ReportSpec, path: str) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(report_spec_to_json(spec))


def report_package_dirname(report_number: str, revision: str) -> str:
    """``LR-0142_RevB`` -- the issue package's directory name (OR-22).

    Derived from the report number and revision and **never from the clock**: a
    rebuild of the same issue must land on the same directory (OR-25), which a
    timestamped name makes impossible. Sanitised on ``project_filename``'s rules,
    for its reasons -- a report number is at least as likely as a project name to
    carry a slash or a quote.
    """
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", (report_number or "").strip())
    stem = re.sub(r"_+", "_", stem).strip("._-")
    rev = re.sub(r"[^A-Za-z0-9._-]+", "_", (revision or "").strip()).strip("._-")
    name = f"{stem or 'report'}{('_Rev' + rev) if rev else ''}"
    return name[:REPORT_DIR_MAX].rstrip("._-") or "report"


def default_report_root(project_path: Optional[str] = None) -> str:
    """``<project dir>/reports`` -- where issue packages live (OR-29).

    Beside the airplane they document, so a report travels with its subject
    rather than accumulating in one global folder divorced from it. Falls back to
    :func:`default_projects_dir` for a project that has never been saved, so the
    page always has a root to offer and never has to compute one itself.
    """
    base = (os.path.dirname(os.path.abspath(project_path)) if project_path
            else default_projects_dir())
    return os.path.join(base, REPORT_ROOT_DIRNAME)

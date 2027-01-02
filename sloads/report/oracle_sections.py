"""The oracle report's analysis sections, built from ``ModuleResult`` values.

Design note 44, OR-8 iteration 2. :mod:`sloads.report.oracle_content` owns the
document's *structure* -- which sections exist, what state each is in, how they
are numbered. This module owns their *content*: one builder per step key,
turning the result the analysis already produced into
:class:`sloads.report.content.Section` tables and figures. Each future OR-8
iteration adds a builder here rather than growing the structure module without
limit.

**Nothing here computes.** OR-6 makes the report a view: every number it prints
is a value some module returned, reproduced without re-derivation. The only
arithmetic is unit conversion and the ULTIMATE boundary, and neither is done
here either -- :func:`sloads.units.convert_results` and
:func:`sloads.report.render.ultimate_units` is their owner, and it is asked
rather than re-implemented. That is what makes G-OR-4 hold by construction: this
module never decides what a load is, so it cannot mark a load factor as one.

**Section 2 states no load in force or moment units.** Its load factors *are*
loads -- n is a limit load factor, and calling it otherwise is the error this
paragraph used to make (owner, 2026-08-30) -- but they are dimensionless and
LIMIT, so the ultimate boundary passes them through unscaled, as it does the
geometry, mass and speeds beside them. The tables are still routed through that
boundary rather than formatted by hand, because a section that formats its own
numbers is one that will eventually format a load it should have marked.

**Where the factors in this module come from** (#180). Nothing here defaults
one. A dedicated load carrier's factor is read through
:func:`sloads.export.deck_format.case_sf`, the owner that states the rule --
every producer mints the field, so it is read directly and never through a
``getattr`` fallback that would mask a rename (M4-16). A ``ConditionResult``'s
is read off the condition and may be ``None``, which is not 1.5 and not 1.0: it
is the governing table saying the condition prescribes no factor at all (#154,
note 48 OR-83). Every SF cell this module prints goes through
:func:`sloads.report.render.sf_cell`, which renders that ``None`` as "N/A"
rather than inventing a number for it.
"""

from __future__ import annotations

import io as _io
import math
import re
from dataclasses import replace
from typing import (
    TYPE_CHECKING,
    Any,
    Callable,
    Dict,
    Iterable,
    List,
    Mapping,
    NamedTuple,
    Optional,
    Sequence,
    Tuple,
    Type,
)

from .. import csv_text, load_types
from ..aero_curves import inertia_drag_factor
from ..case_ids import EXTENDED_HTAIL_CONDITIONS, stated_paragraph
from ..cg_cases import flight_case_ids, flight_cases
from ..constants import CORRECTIVE_DELAY_S, IN2_PER_FT2, IN_PER_FT
from ..derived_geometry import (
    MacReference,
    mac_reference,
    planform_geometry_condition,
    station_to_pct_mac,
    wing_reference,
)
from ..export.deck_format import case_sf
from ..fuel_tanks import tank_faults, tank_of, tank_strips, weight_rows
from ..models import REFUSALS, MissingInputError, Project
from ..models.enums import AnalysisKind
from ..models.inputs import EngineInput, FuselageStation
from ..models.results import (
    BodyLoadResult,
    ConditionResult,
    ControlSurfaceLoadResult,
    ControlSurfaceStation,
    CriticalCondition,
    LoadValue,
    ModuleResult,
    TailChordResult,
    TailSpanResult,
    WingLoadResult,
)
from ..modules.rolling import entered_rolling_case
from ..modules.select import flaps_by_config_name
from ..picks import extreme
from ..power import family_label, is_substitute
from ..safety_factors import is_ultimate
from ..units import UnitSystem, convert_results
from .content import (
    _EXTRA_DIMENSIONS,
    Figure,
    PlotData,
    Section,
    Series,
    Table,
    Units,
    speed_altitude_plot_data,
    weight_cg_plot_data,
)
from .oracle_content import (
    BODY_LOAD_STATIONS,
    GEAR_LOAD_CASES,
    HTAIL_LOAD_STATIONS,
    LUMPING_COMPARISON,
    REFUSED_REASON,
    VN_CONDITIONS,
    VTAIL_LOAD_STATIONS,
    WING_LOAD_STATIONS,
    SectionPlan,
    appendix_ref,
    section_ref,
    subsection_ref,
)
from .render import format_value, sf_cell, ultimate_units

if TYPE_CHECKING:
    # pragma: no cover - typing only, and a cycle if imported at runtime
    from ..models.results import EnvelopeResult, GearReactionCase
    from ..modules.one_engine_out import VtailCase
    from .lumping import ComponentComparison


# --------------------------------------------------------------------------- #
# Reading a result
# --------------------------------------------------------------------------- #
def _conditions(result: Optional[ModuleResult],
                system: UnitSystem) -> List[ConditionResult]:
    """``result``'s conditions in the document's unit system.

    :func:`sloads.units.convert_results` is the single conversion owner and
    keys off the value's own unit string and quantity hint, so this module needs
    no unit table of its own. Imperial is the identity, which is why an Imperial
    report is byte-for-byte unaffected by the conversion path existing.
    """
    if result is None:
        return []
    return list(convert_results(list(result.conditions), system))


def _find(conditions: Sequence[ConditionResult], prefix: str,
          ) -> Optional[ConditionResult]:
    """The first condition whose title starts with ``prefix``."""
    for condition in conditions:
        if condition.title.startswith(prefix):
            return condition
    return None


def _cell(value: LoadValue) -> Tuple[str, str]:
    """``(formatted value, units)`` for one result value, through the boundary.

    Nothing is scaled anywhere since note 49 OR-116, so the value passes
    through and only the marking is decided here. Section 2 holds no loads, so
    ``ultimate_units`` returns the plain unit for everything it sees; if a load
    ever reaches here the marking will be wrong and visible, which is better
    than a silently plausible number.
    """
    units = ultimate_units(value.units, value.quantity)
    return format_value(value.value, value.units), units


def _rows(condition: Optional[ConditionResult], *, skip: Sequence[str] = (),
          ) -> List[List[str]]:
    """``[label, value, units]`` per value, minus the keys in ``skip``."""
    if condition is None:
        return []
    rows = []
    for value in condition.values:
        if value.key in skip:
            continue
        formatted, units = _cell(value)
        rows.append([value.label, formatted, units])
    return rows


def _value_table(title: str, condition: Optional[ConditionResult], *,
                 note: str = "", skip: Sequence[str] = ()) -> Optional[Table]:
    """A plain quantity/value/units table, or ``None`` when there is nothing."""
    rows = _rows(condition, skip=skip)
    if not rows:
        return None
    return Table(title=title, columns=["Quantity", "Value", "Units"], rows=rows,
                 note=note)


def _by_key(condition: Optional[ConditionResult]) -> Dict[str, LoadValue]:
    """``{value key: value}`` for one condition."""
    if condition is None:
        return {}
    return {value.key: value for value in condition.values}


def _feasibility_note(conditions: Sequence[Any]) -> str:
    """The balance-feasibility flags of SELECT's critical ``conditions``, for the
    note of the table that lists them (design note 73 D-73.9, #521).

    Empty when none is flagged. The flag text is the condition's own, from
    ``select.stamp_feasibility``: the report states it and judges nothing.
    """
    flagged = [(c.case_ref.case_id if c.case_ref else "", c.label, flag)
               for c in conditions for flag in c.feasibility]
    if not flagged:
        return ""
    return (" Balance feasibility (design note 73): the trimmed state of each "
            "condition named here cannot be reached, and its load is delivered "
            "as computed. "
            + " ".join(f"{case_id} {label}: {flag.rstrip('.')}."
                       for case_id, label, flag in flagged))


def _stated_factor_phrase(factors: Iterable[Optional[float]]) -> str:
    """How a note under a table with no ``SF`` column states its rows' factor
    (#528): read from the rows, which hold the governing table's value, so an
    edited load type is stated as edited and no sentence carries a number of
    its own."""
    values = sorted({f for f in factors if f is not None})
    if not values:
        return "no safety factor"
    if len(values) == 1:
        return f"the safety factor {format_value(values[0])} of its load type"
    return ("the safety factor of its load type, from "
            f"{format_value(values[0])} to {format_value(values[-1])} here")


def _far_note(condition: Optional[ConditionResult]) -> str:
    """The condition's own FAR reference and note, as a sentence for the prose.

    ``far_reference`` is not always a regulation. The configuration module sets
    it to ``"configuration"`` -- a category, not a clause -- and printing that
    verbatim produced "Certification basis: 14 CFR configuration" in the first
    build of this section. A reference is a regulation only if it begins with a
    part number, and anything else is dropped rather than dressed up as one.
    """
    if condition is None:
        return ""
    parts = []
    reference = (condition.far_reference or "").strip()
    if reference[:1].isdigit():
        parts.append(f"Certification basis: 14 CFR {reference}.")
    if condition.note:
        parts.append(condition.note)
    return " ".join(parts)


# --------------------------------------------------------------------------- #
# 2.1 Geometry
# --------------------------------------------------------------------------- #
#: The condition of ``configuration`` the report carries.
#:
#: The module also returns *Longitudinal stability (estimate)* and *Landing-gear
#: geometry (estimate)*, both of which note themselves as first-order with no
#: oracle. Neither is loads configuration, and a first-order estimate printed
#: beside oracle-locked geometry in a certification document reads as though it
#: carried the same standing. Excluded by the owner, GUI review 2026-08-30.
_GEOMETRY_CONDITION = "Wing planform"

#: ``(attribute, printed label, units)`` per surface, read from the project.
#:
#: **These are inputs, not results.** Everything else in section 2 reproduces a
#: ``ModuleResult``; no module echoes a control-surface area or a throw, so the
#: only honest source is the definition the analysis was given. Echoing an input
#: is not recomputation (OR-6 forbids re-deriving, not reporting), but the tables
#: say so in their own note, because a reader must not take an entered number for
#: a computed one.
#:
#: Declared as data so a renamed or dropped input field fails
#: ``test_oracle_report.py`` rather than silently emptying a row -- the same
#: reason ``_FACTOR_PAIRS`` and ``_SPEED_PAIRS`` are tables.
_HTAIL_ROWS: Tuple[Tuple[str, str, str], ...] = (
    ("htail_area_sqft", "Horizontal tail area", "ft^2"),
    ("aspect_ratio_htail", "Aspect ratio", ""),
    ("htail_semispan_in", "Semispan", "in"),
    ("tail_incidence_deg", "Tail incidence", "deg"),
    ("xt25", "Quarter-chord station XT25", "in"),
    ("xt50", "Half-chord station XT50", "in"),
    ("elevator_area_sqft", "Elevator area", "ft^2"),
    ("elevator_fwd_hinge_sqft", "Elevator area forward of hinge", "ft^2"),
    ("elevator_aft_hinge_sqft", "Elevator area aft of hinge", "ft^2"),
    ("elevator_te_up_deg", "Elevator deflection, trailing edge up", "deg"),
    ("elevator_te_down_deg", "Elevator deflection, trailing edge down", "deg"),
)

_VTAIL_ROWS: Tuple[Tuple[str, str, str], ...] = (
    ("vtail_area_sqft", "Vertical tail area", "ft^2"),
    ("aspect_ratio_vtail", "Aspect ratio", ""),
    ("vtail_span_in", "Span", "in"),
    ("vtail_mac_in", "MAC", "in"),
    ("xv25", "Quarter-chord station XV25", "in"),
    ("rudder_area_sqft", "Rudder area", "ft^2"),
    ("rudder_fwd_hinge_sqft", "Rudder area forward of hinge", "ft^2"),
    ("rudder_aft_hinge_sqft", "Rudder area aft of hinge", "ft^2"),
    ("rudder_deflection_deg", "Rudder deflection", "deg"),
)

_AILERON_ROWS: Tuple[Tuple[str, str, str], ...] = (
    ("area_fwd_hinge_sqft", "Aileron area forward of hinge", "ft^2"),
    ("area_aft_hinge_sqft", "Aileron area aft of hinge", "ft^2"),
    ("down_deflection_deg", "Aileron deflection, trailing edge down", "deg"),
    ("up_deflection_deg", "Aileron deflection, trailing edge up", "deg"),
)

_FLAP_ROWS: Tuple[Tuple[str, str, str], ...] = (
    ("flap_area_one_side_sqft", "Flap area, one side", "ft^2"),
    ("flap_chord_ratio", "Flap chord ratio", ""),
    ("flap_deflection_deg", "Flap deflection", "deg"),
)

_TAB_ROWS: Tuple[Tuple[str, str, str], ...] = (
    ("area_sqft", "Tab area", "ft^2"),
    ("mac_in", "Tab MAC", "in"),
    ("station_in", "Tab station", "in"),
    ("airfoil_chord_in", "Airfoil chord at the tab", "in"),
    ("deflection_deg", "Tab deflection", "deg"),
)

#: Said once, in section 2.1's prose, and never under a table.
#:
#: Six surface tables each carrying it read as boilerplate, which is how a
#: reader learns to skip the notes that matter -- the same finding that moved
#: the units note out of the tables earlier in this review.
_AS_ENTERED_SENTENCE = (
    "The empennage and control-surface values below are the configuration as "
    "entered for this analysis: they are input values, reproduced so the loads "
    "that follow can be read against the surfaces they were computed for, and "
    "they are not analysis output."
)

#: Surface key -> what the document calls it.
#:
#: ``TabInput.surface`` carries the analysis's own key ("htail"), which is our
#: machinery again -- the same reason ``DOCUMENT_TITLES`` exists one level up.
_SURFACE_NAMES = {
    "htail": "horizontal tail",
    "vtail": "vertical tail",
    "wing": "wing",
}


def _input_table(title: str, source: object,
                 rows: Sequence[Tuple[str, str, str]],
                 system: UnitSystem) -> Optional[Table]:
    """One surface's definition, echoed from the project.

    Routed through :class:`LoadValue` and
    :func:`sloads.units.convert_results` rather than formatted here, so an
    echoed input converts and marks by exactly the path a computed value takes.
    A value that is absent or ``None`` is dropped rather than printed as zero --
    an unset station is not a station at the datum.
    """
    if source is None:
        return None
    values = []
    for attr, label, units in rows:
        value = getattr(source, attr, None)
        if value is None:
            continue
        values.append(LoadValue(label=label, value=value, units=units, key=attr))
    if not values:
        return None
    condition = ConditionResult(title=title, far_reference="", values=values)
    converted = convert_results([condition], system)[0]
    return _value_table(title, converted)


#: How a tail table reports where its planform came from.
#:
#: The suite carries the empennage as **scalars** -- area and span -- because
#: that is all SELECT, TAILDIST and BALLOADS ever needed, and those scalars are
#: oracle-authoritative. A spanwise distribution needs a chord at every station,
#: which comes from an ``"htail"``/``"vtail"`` entry in ``geometry.surfaces``
#: with the same leading- and trailing-edge polylines as the wing (plan 09, T-1).
#: Where that entry is absent the planform is derived as a rectangle and marked
#: assumed.
#:
#: The report **asks** :func:`sloads.tail_geometry.resolve_tail_planform` rather
#: than asserting either state. A first draft of this section told every reader
#: that both tails were rectangles, which would have been false for a project
#: that had entered its polylines -- the document stating an assumption the
#: analysis did not make.
#: The one provenance word per supplied-state (#235).
#:
#: The fact owner is the surface's supplied-flag -- whether its leading- and
#: trailing-edge polylines are in ``geometry.surfaces`` -- read through
#: :func:`_planform_assumed`. Every provenance word a caption, table row or
#: prose sentence prints is built from this map rather than typed in place:
#: the reviewed Baron report derived both tails and still said "entered"
#: throughout its captions, because each surface's wording was a fixed string
#: that only coincided with the flag while every fixture happened to enter its
#: polylines.
_PROVENANCE_WORD = {True: "DERIVED", False: "entered"}

_PLANFORM_BASIS = {
    True: f"{_PROVENANCE_WORD[True]} rectangle from area and span",
    False: f"{_PROVENANCE_WORD[False]} leading- and trailing-edge polylines",
}


def _planform_assumed(project: Project, component: str) -> bool:
    """Whether ``component``'s planform was derived rather than entered."""
    from ..tail_geometry import resolve_tail_planform

    try:
        planform = resolve_tail_planform(project, component)
    except (ValueError, AttributeError):
        return False
    return bool(planform is not None and planform.assumed)


def _tail_table(title: str, project: Project, component: str, source: object,
                rows: Sequence[Tuple[str, str, str]],
                system: UnitSystem) -> Optional[Table]:
    """A tail's definition, with the basis of its planform stated on it."""
    table = _input_table(title, source, rows, system)
    if table is None:
        return None
    from ..tail_geometry import resolve_tail_planform

    try:
        planform = resolve_tail_planform(project, component)
    # refusal: an unresolvable tail planform has no basis row to state
    except (ValueError, AttributeError):
        planform = None
    if planform is not None:
        table.rows.append(["Planform basis", _PLANFORM_BASIS[planform.assumed], ""])
    return table


#: ``(figure key, parent surface, printed title, control surfaces, frame)``.
#:
#: The three main surfaces a reader sizes to, each with the control surfaces
#: that live on it. Declared as data for the same reason ``_HTAIL_ROWS`` is: a
#: renamed surface fails ``test_oracle_report.py`` rather than silently drawing
#: a parent with nothing on it.
#:
#: The frame is not decoration. A wing or horizontal tail is entered as
#: ``(station, butt line)`` and is symmetric about the centre plane, so it is
#: drawn with its mirror; a **vertical tail's second coordinate is a waterline**
#: -- the GA6 fin root is ``(240.912, 117.0)``, station 240.912 at waterline
#: 117.0 -- and mirroring it about ``y = 0`` would draw a second fin hanging
#: below the airplane. The frame decides that, never ``SurfaceInput.symmetric``,
#: which ``examples/baron_58.project.json`` sets ``true`` on its fin.
_PLANFORM_FIGURES: Tuple[Tuple[str, str, str, Tuple[str, ...], str], ...] = (
    ("planform_wing", "wing", "Wing planform", ("aileron", "flap"), "butt"),
    ("planform_htail", "htail", "Horizontal tail planform", ("elevator",), "butt"),
    ("planform_vtail", "vtail", "Vertical tail planform", ("rudder",), "water"),
)

#: The axis labels of each frame, without units -- those are appended from the
#: converted length channel, so an SI report says mm on both axes.
#:
#: A butt-line surface is drawn **span across, station down**: a wing is 402 in
#: of span against a 101 in root chord, and on the equal axes the figure exists
#: to hold, station-across is four times taller than it is wide. The emitter
#: reverses that vertical axis (``planform_tex.NOSE_UP_KEYS``) so the stations
#: still read in the airplane's own numbers with the nose at the top.
_PLANFORM_AXES = {
    "butt": ("Butt line Y", "Fuselage station X"),
    "water": ("Fuselage station X", "Waterline Z"),
    # Section 10's front view (note 44 §20, OR-168). Added here rather than
    # beside the figure that wanted it, because the axis labels of a view are
    # exactly the kind of thing two figures would otherwise word two ways.
    "front": ("Butt line Y", "Waterline Z"),
}


def _oriented(frame: str, x_in: float, y_in: float) -> Tuple[float, float]:
    """An entered ``(station, span)`` point on the frame's plotted axes."""
    return (y_in, x_in) if frame == "butt" else (x_in, y_in)

#: Surface key -> what the figure legend calls it.
#:
#: §3.3's "a surface key SHALL NOT reach a heading" for the same reason one
#: level down: a legend a reviewer reads is not a place for the analysis's own
#: identifiers.
_REGION_NAMES = {
    "wing": "Wing",
    "aileron": "Aileron",
    "flap": "Flap",
    "htail": "Horizontal tail",
    "elevator": "Elevator",
    "vtail": "Vertical tail",
    "rudder": "Rudder",
}

#: ``(surface key, project slice, attribute, printed label)`` for the area a
#: region is labelled with.
#:
#: Every one is a value 2.1 **already prints in a table**, read from the same
#: attribute, so a figure cannot label a surface with a second number for the
#: same quantity ("a number is printed once", §3.3). The wing is not here: its
#: area is produced by the speeds module and is passed in already converted.
#: Neither is the aileron -- ``AileronInput`` carries its areas forward and aft
#: of the hinge and no total, and summing them here would be the report deriving
#: a quantity no module returned (OR-6). It is drawn and named without an area.
_REGION_AREAS: Tuple[Tuple[str, str, str, str], ...] = (
    ("htail", "htail", "htail_area_sqft", "Horizontal tail"),
    ("elevator", "htail", "elevator_area_sqft", "Elevator"),
    ("vtail", "vtail", "vtail_area_sqft", "Vertical tail"),
    ("rudder", "vtail", "rudder_area_sqft", "Rudder"),
    ("flap", "flap_loads", "flap_area_one_side_sqft", "Flap, one side"),
)


def _length_channel(system: UnitSystem) -> Tuple[float, str]:
    """``(scale, units)`` taking an entered inch coordinate into ``system``.

    Asked of :func:`sloads.units.convert_results` through a probe value rather
    than multiplied by a constant here. The conversion has one owner and this
    module is not it; a hard-coded 25.4 is exactly the drift the units history
    is the cautionary precedent for.
    """
    probe = ConditionResult(title="", far_reference="",
                            values=[LoadValue("probe", 1.0, "in", key="probe")])
    converted = convert_results([probe], system)[0].values[0]
    return float(converted.value), converted.units


def _region_areas(project: Project, wing_area: Optional[LoadValue],
                  system: UnitSystem) -> Dict[str, LoadValue]:
    """The area each drawn region is labelled with, converted once."""
    empennage = getattr(project.geometry, "empennage", None) if project.geometry else None
    slices = {
        "htail": getattr(empennage, "htail", None),
        "vtail": getattr(empennage, "vtail", None),
        "flap_loads": project.flap_loads,
    }
    values = []
    for key, slice_name, attr, label in _REGION_AREAS:
        source = slices.get(slice_name)
        value = getattr(source, attr, None) if source is not None else None
        if value is None:
            continue
        values.append(LoadValue(label=label, value=value, units="ft^2", key=key))
    areas: Dict[str, LoadValue] = {}
    if values:
        condition = ConditionResult(title="", far_reference="", values=values)
        areas = {v.key: v for v in convert_results([condition], system)[0].values}
    if wing_area is not None:
        areas["wing"] = wing_area
    return areas


def _region_label(name: str, area: Optional[LoadValue]) -> str:
    """A legend entry: the surface's name, and its area where one is tabulated."""
    printed = _REGION_NAMES.get(name, name)
    if area is None:
        return printed
    formatted, units = _cell(area)
    return f"{printed}: {formatted} {units}".strip()


def _region_series(project: Project, name: str, style: str, label: str,
                   mirror: bool, frame: str, scale: float) -> List[Series]:
    """One surface as closed outlines: the entered side, and its mirror.

    The outline itself comes from :func:`sloads.modules.wing_geometry.surface_top_outline`,
    which is already the shared "edge polylines -> closed outline" owner for the
    two GUI pages that draw a planform. The report asks it rather than walking
    the polylines again, so the document and the pages cannot disagree about
    where a surface ends.

    The mirror carries no name, so it is drawn ``forget plot`` and takes no
    legend entry of its own -- it is the same surface, not a second one.
    """
    from ..derived_geometry import require_integrable_planform
    from ..modules.wing_geometry import surface_top_outline
    from ..tail_geometry import resolved_control_surface

    # Through the D-54.1 resolver, so a control entered without its own TE
    # (it derives from the parent's -- physically one line, #25 step 2) still
    # draws as the closed shape the integrator uses.
    surface = (resolved_control_surface(project.geometry, name)
               if project.geometry else None)
    if surface is None:
        return []
    # The same precondition every other consumer of an edge polyline asks
    # (#71/PB-21, ``derived_geometry`` is its one owner). A half-entered
    # planform -- one point on an edge, or a repeated butt line -- is the state
    # the curve editor persists mid-row, and a figure drawn from it is a shape
    # nobody entered rather than an obviously broken one. The ``ValueError`` is
    # caught by the caller into a stated absence: G-OR-7 says a half-filled
    # project still builds a complete document.
    require_integrable_planform(surface)
    outlines = surface_top_outline(surface.leading_edge, surface.trailing_edge,
                                   mirror)
    series = []
    for index, (xs, ys) in enumerate(outlines):
        oriented = [_oriented(frame, x * scale, y * scale)
                    for x, y in zip(xs, ys)]
        series.append(Series(label if index == 0 else "",
                             [x for x, _y in oriented],
                             [y for _x, y in oriented], style, closed=True))
    return series


def _joined(names: Sequence[str]) -> str:
    """``a``, ``a and b``, ``a, b and c`` -- one spelling of a list in prose."""
    if len(names) <= 1:
        return names[0] if names else ""
    return ", ".join(names[:-1]) + " and " + names[-1]


def _hinge_series(project: Project, name: str, mirror: bool, frame: str,
                  scale: float) -> List[Series]:
    """The control's entered hinge line as drawn, or ``[]`` (note 69 D-69.16).

    ``SurfaceInput.hinge_line`` is the aerodynamic hinge axis as an
    ``(X, span)`` polyline (D-54.1), the same line ``control_hinge_areas``
    splits the control's area at -- so what is drawn is what the fwd/aft
    areas derive from, never a chord station inferred from them. Empty means
    not entered, and the caller says so rather than drawing nothing silently.
    The mirror carries no name, as the region's mirror does not.
    """
    from .planform_tex import HINGE_STYLE

    surface = project.geometry.by_name(name) if project.geometry else None
    points = _edge_points(surface.hinge_line) if surface is not None else []
    if len(points) < 2:
        return []
    label = f"{_REGION_NAMES.get(name, name)} hinge line"
    sides = ((1.0, label), (-1.0, "")) if mirror else ((1.0, label),)
    out: List[Series] = []
    for sign, series_label in sides:
        oriented = [_oriented(frame, x * scale, sign * y * scale)
                    for x, y in points]
        out.append(Series(series_label, [x for x, _y in oriented],
                          [y for _x, y in oriented], HINGE_STYLE))
    return out


def _planform_figure(project: Project, key: str, parent: str, title: str,
                     children: Sequence[str], frame: str,
                     areas: Mapping[str, LoadValue],
                     system: UnitSystem) -> Figure:
    """One surface's to-scale planform, with its control surfaces on it."""
    from .planform_tex import OUTLINE_STYLE, REGION_STYLES

    printed = _REGION_NAMES.get(parent, parent)
    surface = project.geometry.by_name(parent) if project.geometry else None
    if surface is None:
        # Stated, never an empty axis (§3.4). For a tail this is the same state
        # the table above reports as a DERIVED planform: the rectangle the
        # analysis assumes is not a shape worth drawing, and drawing it would
        # give the assumption the standing of entered geometry.
        derived = (f" The table above reports its planform "
                   f"{_PROVENANCE_WORD[True]} for the same reason."
                   if _planform_assumed(project, parent) else "")
        return Figure(
            key=key, title=title,
            absent_reason=(
                f"the project defines no {printed.lower()} leading- and "
                "trailing-edge polylines, so there is no planform to draw."
                + derived))

    scale, length_units = _length_channel(system)
    mirror = bool(surface.symmetric) and frame == "butt"
    # The provenance word from the owner (#235): this branch draws a stored
    # surface, so the flag resolves supplied -- but the word is read, never
    # assumed, so a caption cannot claim a provenance the flag does not.
    word = _PROVENANCE_WORD[_planform_assumed(project, parent)]
    try:
        series = _region_series(project, parent, OUTLINE_STYLE,
                                _region_label(parent, areas.get(parent)),
                                mirror, frame, scale)
    except ValueError as problem:
        # The precondition owner's refusal, in the document's own voice. Not a
        # traceback and not a drawing: G-OR-7 keeps the report buildable over a
        # half-filled project, and §3.4 makes it say what is missing.
        return Figure(key=key, title=title,
                      absent_reason=(f"the {printed.lower()} planform cannot be "
                                     f"drawn as {word} -- {problem}"))
    drawn = []
    # ``zip`` stops at the shorter: a parent grown a third control surface would
    # lose it silently, so ``test_oracle_report.py`` holds every spec's child
    # count against the number of fills there are to tell them apart with.
    for child, style in zip(children, REGION_STYLES):
        try:
            child_series = _region_series(project, child, style,
                                          _region_label(child, areas.get(child)),
                                          mirror, frame, scale)
        # refusal: a half-entered control surface is not shaded; the caption names what is
        except ValueError:
            # A control surface mid-entry costs the reader the shading, not the
            # parent's planform, which is the figure they came for.
            continue
        if child_series:
            drawn.append(child)
            series += child_series
    # The hinge line where one is entered (D-69.16): drawn on the control it
    # belongs to, and only for a control that is itself drawn -- a hinge on a
    # control whose outline was refused would be a line through nothing.
    hinged = []
    for child in drawn:
        hinge = _hinge_series(project, child, mirror, frame, scale)
        if hinge:
            hinged.append(child)
            series += hinge

    x_label, y_label = _PLANFORM_AXES[frame]
    entered = list(surface.leading_edge) + list(surface.trailing_edge)
    if mirror:
        entered += [(x, -y) for x, y in entered]
    points = [("",) + _oriented(frame, x * scale, y * scale)
              for x, y in entered]

    caption = [
        f"The {printed.lower()} as {word}, drawn to scale on equal axes: the "
        "outline is the leading- and trailing-edge polylines the analysis "
        f"integrated, and the marked points are the {word} vertices.",
    ]
    if drawn:
        named = _joined([_REGION_NAMES.get(c, c).lower() for c in drawn])
        caption.append(f"The {named} is shaded on it." if len(drawn) == 1
                       else f"The {named} are shaded on it.")
    caption.append(
        "Areas are the values tabulated above, not measured off the drawing. "
        "Nothing here is a load: no value is scaled to ultimate and none "
        "carries a safety factor.")
    if mirror:
        caption.append("The surface is symmetric about the airplane centre "
                       "plane and both sides are drawn.")
    # The hinge line is entered geometry since D-54.1 (``hinge_line``, the
    # line the fwd/aft areas derive from), so the caption states per control
    # whether it is drawn, and never that the analysis has no hinge (D-69.16).
    def _names(keys: Sequence[str]) -> str:
        return _joined([_REGION_NAMES.get(c, c).lower() for c in keys])

    if hinged:
        caption.append(
            f"The hinge line of the {_names(hinged)} is entered and drawn "
            "dashed: it is the line the areas forward and aft of the hinge "
            "are integrated either side of.")
    unhinged = [c for c in drawn if c not in hinged]
    if unhinged:
        caption.append(
            f"The hinge line of the {_names(unhinged)} is not entered, so "
            "none is drawn: a line placed from the area split would be an "
            "inference rather than the configuration.")

    return Figure(
        key=key, title=title,
        data=PlotData(f"{x_label} ({length_units})",
                      f"{y_label} ({length_units})", series, points,
                      to_scale=True),
        caption=" ".join(caption))


def _stored_planform_condition(project: Project,
                               system: UnitSystem) -> Optional[ConditionResult]:
    """The wing planform the analyses integrate, or ``None`` (#234).

    Table 1 printed WINGGEOM's integration of the configuration module's
    *parametric cross-check* -- two-point polylines regenerated from the layout
    scalars -- while every spanwise distribution and every %MAC in the document
    integrates the stored surface polylines. On a cranked wing the two are
    inches of XLEMAC apart (GA-6: 56.73 vs 63.62), and 2.2's %MAC note
    attributed its pair to this table, so a reader converting %MAC with Table
    1's numbers landed on different stations than the document's with no
    warning. The section now prints the stored planform's own condition, read
    from the one resolver (``derived_geometry.planform_geometry_condition``,
    which resolves the same surface the %MAC reference reads); the parametric
    condition remains only as the fallback when there is no integrable stored
    wing -- the case where 2.2 has no planform pair to attribute either. The
    typed wing area S and the ``envelope.xlemac``/``mac`` pair stay legitimate
    overrides of the integration; they are named as such where they are
    printed, not reconciled away.
    """
    condition = planform_geometry_condition(project)
    if condition is None:
        return None
    surface_name = condition.title.rpartition(": ")[2] or "wing"
    condition = replace(
        condition,
        note=(f"MAC, XLEMAC and aspect ratio are WINGGEOM's closed-form "
              f"integration of the stored {surface_name} leading- and "
              "trailing-edge polylines -- the planform the figures draw and "
              "the spanwise distributions of the following sections "
              "integrate."))
    return next(iter(convert_results([condition], system)))


def _geometry(project: Project,
              results: Mapping[str, Optional[ModuleResult]], *,
              system: UnitSystem,
              plan: Sequence[SectionPlan]) -> Section:  # noqa: ARG001
    conditions = _conditions(results.get("configuration_layout"), system)
    planform = (_stored_planform_condition(project, system)
                or _find(conditions, _GEOMETRY_CONDITION))

    # Wing area is produced by structural_speeds, not by the geometry module,
    # but it is geometry and this is where a reader looks for it. Taken from the
    # producing result rather than recomputed, and omitted from the section 2.3
    # table so the document states it once.
    speeds = _conditions(results.get("structural_speeds"), system)
    area = _by_key(_find(speeds, "Structural design speeds")).get("wing_area_s")

    table = _value_table("Wing planform geometry", planform)
    if table is not None and area is not None:
        formatted, units = _cell(area)
        table.rows.append([area.label, formatted, units])

    body = [
        "The wing planform the spanwise loads of the following sections are "
        "distributed over. The mean aerodynamic chord and its leading-edge "
        "station are the strip integrations of the planform itself, not "
        "closed-form approximations to it.",
    ]
    far = _far_note(planform)
    if far:
        body.append(far)
    body.append(
        "The empennage and control surfaces follow, with the areas and control "
        "deflections the analysis was given. " + _AS_ENTERED_SENTENCE)
    if any(_planform_assumed(project, component)
           for component in ("htail", "vtail")):
        body.append(
            f"Where a tail table below states a {_PROVENANCE_WORD[True]} "
            f"planform, that surface has no {_PROVENANCE_WORD[False]} leading- "
            "and trailing-edge polylines and is treated "
            "as a rectangle of its stated area and span. A tapered surface "
            "carries its load further inboard, so the root bending reported "
            "later is conservative, while the station-by-station distribution "
            "is not the surface's own. Entering the polylines removes the "
            "assumption.")

    # The **resolved** tail records (note 36 OV-1; design note 69 D-69.17): a
    # blank SELECT scalar derives from the boundary lines, and the table states
    # the data the load cases were run from, not the blank it was typed as.
    from ..modules.select import effective_tail_inputs, effective_vtail_inputs
    empennage = getattr(project.geometry, "empennage", None) if project.geometry else None
    try:
        htail = effective_tail_inputs(project)
    except ValueError:
        htail = getattr(empennage, "htail", None)   # the ARW refusal is SELECT's
    tables = [table]
    tables.append(_tail_table("Horizontal tail and elevator", project, "htail",
                              htail, _HTAIL_ROWS, system))
    tables.append(_tail_table("Vertical tail and rudder", project, "vtail",
                              effective_vtail_inputs(project),
                              _VTAIL_ROWS, system))
    tables.append(_input_table("Aileron", project.aileron_loads,
                               _AILERON_ROWS, system))
    tables.append(_input_table("Flap", project.flap_loads, _FLAP_ROWS, system))
    for tab in getattr(project.tab_loads, "tabs", ()) or ():
        key = (getattr(tab, "surface", "") or "").strip()
        surface = _SURFACE_NAMES.get(key, key)
        tables.append(_input_table(
            f"Trim tab, {surface}" if surface else "Trim tab",
            tab, _TAB_ROWS, system))

    # One planform per main surface (OR-45), then the airplane three-view
    # (note 69 D-69.15). The renderer puts a section's figures ahead of its
    # tables, so the drawings open 2.1 and the tables that state their numbers
    # follow -- the reader sees the airplane before the arithmetic, which is
    # the order the section was asked for in.
    figures = (geometry_figures(project, system=system, results=results)
               + airplane_view_figures(project, system=system, results=results))
    return Section("", body=body, figures=figures,
                   tables=[t for t in tables if t is not None])


# --------------------------------------------------------------------------- #
# 2.2 Weight and mass properties
# --------------------------------------------------------------------------- #
#: The order analyses are listed in, so a set never reaches the page unsorted.
#:
#: ``CgCase.analyses`` is a ``set`` by design (G-3), and set iteration order is
#: not a document property. Printing it directly would put the determinism gates
#: G-OR-5 and G-OR-16 at the mercy of hash ordering.
_ANALYSIS_ORDER = (AnalysisKind.FLIGHT, AnalysisKind.GROUND)

#: What the role and analysis columns of the CG-case table mean.
_CG_CASE_NOTE = (
    "ANALYSIS is which load families a case is carried into. A flight case "
    "feeds the V-n envelope, the balancing tail loads and the selected design "
    "cases; a ground case feeds the landing and ground-handling families "
    "(14 CFR 23.471-23.511). The two are separate governing families and are "
    "never compared for a maximum. A case may carry both tags. "
    "ROLE applies to ground cases only: the landing-load analysis takes exactly "
    "three loadings and indexes them by position, so the role states which of "
    "the three a case supplies -- aft max landing, forward max landing or "
    "forward light -- rather than leaving it to be recovered from the case "
    "name. A further ground case carrying no role is assembled and distributed "
    "but is not one of the three fed to the landing analysis. "
    "Weight and centre of gravity are the case as entered. "
    "CG is the positional id the balanced flight conditions are indexed by, "
    "over the flight cases in entry order; a ground-only case has none, and "
    "the Case name is the identity used everywhere else in this report, in "
    "the exported decks and in the project file."
)


def _pct_mac_note(ref: MacReference, u: Units) -> str:
    """The relation the %MAC column applies, and the reference it applies it to.

    Stated rather than assumed: a %MAC is meaningless without the XLEMAC and MAC
    it is measured from, and this suite resolves that pair two ways (a typed
    ``envelope.xlemac``/``mac`` override, else the wing planform of 2.1). A
    reader checking a station against the entered CG limits -- which are given
    in %MAC -- needs to know which pair produced the column and be able to
    invert it, so both forms of the relation are printed.
    """
    length = u.label("length")
    where = ("the entered XLEMAC and MAC, which override the planform"
             if ref.source == "override"
             else f"the {ref.surface_name} planform stated in 2.1")
    return (
        "Xcg (% MAC) is that same station expressed in percent of the mean "
        "aerodynamic chord -- a change of reference, not a second analysis: "
        "%MAC = 100 (X - XLEMAC) / MAC, and inverted, "
        "X = XLEMAC + (%MAC / 100) MAC. Here XLEMAC = "
        f"{u.plain(ref.xlemac, 'length')} {length} and MAC = "
        f"{u.plain(ref.mac, 'length')} {length}, from {where}. The CG limits "
        "drawn in the figure below are entered in %MAC and are converted to "
        "stations through the same relation and the same pair, so a case and a "
        "limit on this page are always measured from one reference."
    )


def _case_loading_statement(project: Project, u: Units) -> str:
    """Whether each case's loading reproduces the case as entered (#300).

    ``case_loading_checks`` compares the loading the analysis flies -- entered,
    or searched from the weight data base -- against the weight and CG the
    table prints. The table states the case, so the document states whether
    the mass model under it is that case, naming each case that is not. A
    case the data base cannot produce has no loading and is not checked.
    """
    from ..mass_distribution import (
        case_loading_checks,
        cg_match_tolerance,
        echo_weight_rel,
        echo_weight_tolerance,
    )

    try:
        checks = case_loading_checks(project)
    # refusal: no weight data base, no loading checks to state; the case table
    # stands as entered
    except MissingInputError:
        return ""
    except ValueError as exc:
        # Present and refused: the statement says so rather than vanishing (#361).
        return ("Whether each case is a loading of the weight data base is not "
                f"stated: the check refused its inputs ({str(exc).rstrip('.')}).")
    if not checks:
        return ""
    # Three checks per case, grouped by the case each one names.
    cases: Dict[str, List[str]] = {}
    for check in checks:
        label = check.code.rsplit("_", 1)[1]
        gaps = cases.setdefault(check.case or "", [])
        if not check.ok:
            dim = "mass" if label == "weight" else "length"
            quantity = "weight" if label == "weight" else label.capitalize()
            gaps.append(f"{quantity} {u.plain(check.got, dim)} {u.label(dim)} "
                        f"against {u.plain(check.want, dim)}")
    failed = {name: gaps for name, gaps in cases.items() if gaps}
    band = (f"{u.plain(cg_match_tolerance(), 'length')} {u.label('length')}")
    rule = (
        "Each case is analysed as a loading of the weight data base -- "
        "the one it enters, or else the one found for it -- and that loading "
        "is checked against the weight and centre of gravity in this table: a "
        "solved ballast row closes them exactly; a loading carrying no ballast "
        f"weighs the case and sits within {band} of it on Xcg and Zcg; an "
        "entered loading is held to the greater of "
        f"{u.plain(echo_weight_tolerance(0.0), 'mass')} {u.label('mass')} and "
        f"{100 * echo_weight_rel():g} % on weight and {band} on each "  # note 65 exempt: a stated tolerance, prose
        "coordinate. ")
    if not failed:
        return rule + ("The one checked case holds." if len(cases) == 1
                       else f"All {len(cases)} checked cases hold.")
    return rule + (
        f"{len(cases) - len(failed)} of {len(cases)} checked cases hold; "
        + "; ".join(f"'{name}' does not ({', '.join(gaps)})"
                    for name, gaps in failed.items())
        + ". The loading is what the analysis flies, so the loads of those "
        "cases are the loading's, not the table's.")


def _envelope_reach_statement(project: Project, u: Units) -> str:
    """Whether every entered limit and case is a loading of the data base (#309).

    Read from ``mass_distribution.envelope_point_reach``, the owner the
    ``envelope_point_unreachable`` warning reads, so the document states
    exactly what the page warns. A point no loading can produce makes the
    envelope not valid (owner ruling 2026-09-27); the table keeps the case as
    entered and this names it.
    """
    from ..mass_distribution import BALLAST_CREDIBLE_FRACTION, envelope_point_reach

    try:
        reach = envelope_point_reach(project)
    # refusal: no weight data base, no reach to state
    except MissingInputError:
        return ""
    except ValueError as exc:
        # Present and refused: the statement says so rather than vanishing (#361).
        return ("Whether each entered CG limit and case is a loading of the weight "
                f"data base is not stated: the reach test refused its inputs "
                f"({str(exc).rstrip('.')}).")
    if not reach:
        return ""
    gate = f"{100 * BALLAST_CREDIBLE_FRACTION:g} %"  # note 65 exempt: a stated gate, prose
    rule = (
        "Each entered CG limit and each case is tested against the loadings "
        "the weight data base can hold -- every discretionary row carried at "
        "any fraction up to its own weight, and ballast only inside the "
        f"fuselage and within {gate} of the weight. ")
    bad = [r for r in reach if not r.reachable]
    if not bad:
        return rule + "Every one is such a loading."
    mass, length = u.label("mass"), u.label("length")
    named = "; ".join(
        f"the {'limit' if r.kind == 'limit' else 'case'} '{r.name}' "
        f"({u.plain(r.weight_lb, 'mass')} {mass} at "
        f"{u.plain(r.xcg, 'length')} {length}"
        + (f", against loadings spanning {u.plain(r.fwd_x, 'length')} to "
           f"{u.plain(r.aft_x, 'length')} {length} at that weight"
           if r.fwd_x is not None and r.aft_x is not None else "")
        + ")"
        for r in bad)
    return rule + (
        f"Not every point is: {named}. An envelope point no loading can "
        "produce makes the envelope not valid. Such a case is analysed by "
        "the flight envelope on its entered weight and CG alone; no loading, "
        "and so no assembled case, stands behind it.")


def _cg_case_table(project: Project, system: UnitSystem) -> Optional[Table]:
    """The weight and CG cases analysed, one row each."""
    weight = project.weight
    cases = list(getattr(weight, "cg_cases", ()) or ()) if weight else []
    if not cases:
        return None
    u = Units(system)
    # The one resolver (C210-13) -- never a second reading of the planform
    # here. A degenerate MAC is treated as unresolved rather than divided by:
    # ``station_to_pct_mac`` answers 0.0 on it, which would print a column of
    # zeroes that looks like an answer.
    ref = mac_reference(project)
    if ref is not None and not ref.mac:
        ref = None
    # The CG ordinal Appendix A's conditions are indexed by (note 44 OR-199),
    # read from its owner so the two tables cannot disagree. Only FLIGHT cases
    # have one: a ground loading is never balanced over the V-n envelope, so it
    # has no id there to be found under.
    ids = flight_case_ids(project)
    rows = []
    for case in cases:
        analyses = [kind.value for kind in _ANALYSIS_ORDER
                    if kind in (case.analyses or ())]
        role = getattr(case, "role", None)
        rows.append([
            ids.get(case.name, "--"),
            case.name or "unnamed",
            role.value.replace("_", " ") if role is not None else "--",
            u.plain(case.weight_lb, "mass"),
            u.plain(case.xcg, "length"),
            # ``case.xcg`` is internal inches and a percentage is dimensionless,
            # so this converts once, through the relation's owner, and not again.
            format_value(station_to_pct_mac(case.xcg, ref), "%MAC") if ref else "--",
            u.plain(case.zcg, "length"),
            ", ".join(analyses) or "--",
        ])
    length = u.label("length")
    note = _CG_CASE_NOTE
    note += (" " + _pct_mac_note(ref, u) if ref is not None else
             " Xcg is not stated in %MAC: neither an entered XLEMAC and MAC nor "
             "a wing planform to read them from is present, so there is no "
             "reference to measure a percentage against.")
    loadings = _case_loading_statement(project, u)
    if loadings:
        note += " " + loadings
    reach = _envelope_reach_statement(project, u)
    if reach:
        note += " " + reach
    return Table(
        title="Weight and centre-of-gravity cases",
        columns=["CG", "Case", "Role", f"Weight ({u.label('mass')})",
                 f"Xcg ({length})", "Xcg (% MAC)", f"Zcg ({length})",
                 "Analysis"],
        rows=rows, note=note)


#: What the weight/CG figure states about itself, beyond the caption.
#:
#: G-OR-4: section 2 marks nothing ultimate and states no safety factor. A
#: weight and a station are not load quantities, so the sentence is a statement
#: of fact rather than a disclaimer -- but it is stated, because this is the one
#: figure in section 2 whose axes carry pounds.
_ENVELOPE_NOTE = (
    "The two loading envelopes are the discretionary items of the weight data "
    "base added cumulatively, most-forward first and most-aft first, from the "
    "minimum flight weight. Both begin at that weight and end at the same "
    "full loading, so together they close the envelope of every loading the "
    "airplane can physically hold. The structural limit envelope is the "
    "entered CG limits: constant at the forward-regardless station below the "
    "reduced weight, linear in weight to the forward-gross station at gross "
    "weight, and constant at the aft-gross station. A loading vertex outside "
    "that envelope is expected and is not a defect -- the limits bound the "
    "loadings that may be flown, not those that can be loaded. Weights, "
    "stations and waterlines are not load quantities: nothing here is scaled "
    "to ultimate and no safety factor applies."
)


#: ``(printed edge name, condition-title prefix, LoadValue key prefix)``.
#:
#: WTENV publishes the forward edge under the keys it has carried since the
#: module was written and the aft edge -- added by design note 45 -- under an
#: ``aft_`` prefix, so the two stay distinguishable wherever conditions are
#: flattened together. Declared as data and guarded against the module's own
#: keys, so a renamed key fails the suite instead of silently emptying the table.
_ENVELOPE_EDGES = (("Forward", "Forward loading envelope", "point"),
                   ("Aft", "Aft loading envelope", "aft_point"))


def _envelope_vertex_table(result: Optional[ModuleResult],
                           system: UnitSystem) -> Optional[Table]:
    """The plotted vertices, numbered as the figure numbers them.

    The figure marks vertices and the table names their coordinates; a reader
    checking a corner against a number should not have to measure it off an
    axis. Read from WTENV's own ``ModuleResult`` (G-OR-3) rather than swept
    here. Which *item* each vertex adds is not stated because the analysis does
    not carry it -- see the note below the table.
    """
    conditions = _conditions(result, system)
    u = Units(system)
    rows = []
    for edge, title, prefix in _ENVELOPE_EDGES:
        condition = _find(conditions, title)
        if condition is None:
            continue
        by_index: Dict[int, Dict[str, float]] = {}
        for value in condition.values:
            parts = (value.key or "").rsplit("_", 1)
            stem, field = (parts + [""])[:2]
            if not stem.startswith(f"{prefix}_"):
                continue
            try:
                index = int(stem[len(prefix) + 1:])
            # refusal: a key without an integer suffix is not a vertex
            except ValueError:
                continue
            by_index.setdefault(index, {})[field] = value.value
        for index in sorted(by_index):
            cell = by_index[index]
            if not {"weight", "station"} <= set(cell):
                continue
            waterline = cell.get("waterline")
            # ``_conditions`` has already converted to the document's system,
            # so these format only -- ``u.plain`` would convert a second time.
            # The vertex names itself ("Forward 4") rather than carrying a bare
            # ordinal in its own column: an ordinal is not a quantity, and a
            # column of naked integers beside three of measurements invites the
            # reader to read one as the other.
            rows.append([f"{edge} {index}", format_value(cell["weight"], "lb"),
                         format_value(cell["station"], "in"),
                         format_value(waterline, "in") if waterline is not None
                         else "--"])
    if not rows:
        return None
    length = u.label("length")
    return Table(
        title="Loading envelope vertices",
        columns=["Vertex", f"Weight ({u.label('mass')})",
                 f"Station ({length})", f"Waterline ({length})"],
        rows=rows,
        note="Vertex 1 is the minimum flight weight on both edges; each "
             "subsequent vertex adds one discretionary item, in fuselage-station "
             "order. The item added at a vertex is not stated: the analysis "
             "reports the cumulative weight and centre of gravity, not the "
             "loading behind them. The items and their stations are listed in "
             "the weight data base above, in the order the vertices follow.",
    )


def _weight_cg_figure(project: Project, system: UnitSystem) -> Figure:
    """Section 2.2's weight/CG envelope -- both edges, limits, entered cases."""
    data = weight_cg_plot_data(project, Units(system))
    if data is None:
        return Figure(
            "weight_cg", "Weight and centre-of-gravity envelope",
            absent_reason="this airplane has no itemized weight data base, so "
                          "there are no loadings to sweep and no envelope to draw",
        )
    marked = (" Each entered weight and centre-of-gravity case is marked; two "
              "cases at the same weight and station share one marker and both "
              "names." if data.points else "")
    limits = ("" if any(s.name == "Structural limits" for s in data.series)
              else " No structural limit envelope is drawn: the CG limits are "
                   "not entered for this airplane.")
    return Figure(
        "weight_cg", "Weight and centre-of-gravity envelope",
        data=data,
        caption="Weight against centre-of-gravity station for every loading of "
                "the weight data base, with the structural limit envelope."
                + marked + limits,
    )


#: The per-case mass-properties columns (design note 70 D-70.6): result key ->
#: printed heading. Guarded against the module's own keys by the report tests.
_MASS_COLUMNS: Tuple[Tuple[str, str], ...] = (
    ("weight", "Weight"), ("xbar_fus_station", "Xcg"), ("zbar_waterline", "Zcg"),
    ("ixx", "Ixx"), ("iyy", "Iyy"), ("izz", "Izz"), ("ixz", "Ixz"),
    ("principal_axis_angle_theta", "theta"),
)


def _mass_properties_table(conditions: Sequence[ConditionResult]) -> Optional[Table]:
    """Section 2.2's mass table: one row per WTONECG condition -- each CG case's
    loading of record, then the data-base ceiling, flagged (design note 70
    D-70.6). The conditions arrive already in the document's units, so the
    column headings take their unit from the first row's values."""
    if not conditions:
        return None
    first = _by_key(conditions[0])
    columns = ["Case"] + [
        f"{head} ({first[key].units})" if key in first else head
        for key, head in _MASS_COLUMNS]
    rows = []
    for condition in conditions:
        by_key = _by_key(condition)
        name = condition.title
        if name.startswith("Mass properties -- "):
            name = name[len("Mass properties -- "):]
        rows.append([name] + [
            _cell(by_key[key])[0] if key in by_key else "--"
            for key, _ in _MASS_COLUMNS])
    from ..modules.weight_onecg import DISTRIBUTED_BASIS

    note = ("The last row is the data-base ceiling, every row aboard at once; "
            "it is a loading only when the data base sums to one. Each other "
            "row is computed over the items aboard in that case's loading of "
            "record.")
    if any(DISTRIBUTED_BASIS in c.note for c in conditions):
        # #512: one report states one inertia for one loading.
        note += (" The inertias of each loading are the distributed mass model's, "
                 "the structure spread along its members, which is what the "
                 "tail-load tables and the LRA mass deck carry. The ceiling row "
                 "is the original program's sum over the weight items as points, "
                 "the figure the reference prints, and is lower for that reason.")
    return Table(title="Mass properties by weight and centre-of-gravity case",
                 columns=columns, rows=rows, note=note)


def _weights(project: Project,
             results: Mapping[str, Optional[ModuleResult]], *,
             system: UnitSystem,
             plan: Sequence[SectionPlan]) -> Section:  # noqa: ARG001
    conditions = _conditions(results.get("weight_mass"), system)
    tables = []
    table = _mass_properties_table(conditions)
    if table is not None:
        tables.append(table)
    cases = _cg_case_table(project, system)
    if cases is not None:
        tables.append(cases)
    vertices = _envelope_vertex_table(results.get("weight_envelope"), system)
    if vertices is not None:
        tables.append(vertices)

    inertia_sentence = (
        "The inertias are stated in kg*m^2. " if system is UnitSystem.SI else
        "The inertias are stated in slug-ft^2; the lb-in^2 convention the "
        "data base carries is 144 g times these and is printed in the module's "
        "own output. ")
    body = [
        "The weight, centre of gravity and mass moments of inertia of every "
        "loading of record -- one row per weight and centre-of-gravity case, "
        "computed over the items aboard in that case -- and, last, the data "
        "base ceiling: every row aboard at once, which is a loading only when "
        "the data base sums to one (design note 70). " + inertia_sentence +
        "The inclination of the principal axes is measured up from the "
        "waterline and aft from the centre of gravity.",
        _ENVELOPE_NOTE,
    ]
    far = _far_note(conditions[0] if conditions else None)
    if far:
        body.append(far)
    return Section("", body=body, tables=tables,
                   figures=(weight_cg_figures(project, system=system)
                            + mass_view_figures(project, system=system)))


# --------------------------------------------------------------------------- #
# 2.3 Structural design speeds
# --------------------------------------------------------------------------- #
#: ``(printed name, as-computed key, FAR-minimum key)`` for the paired tables.
#:
#: The pairing is the section's whole point: a design speed or a limit load
#: factor means nothing to a reviewer without the regulation's floor beside it.
#: Declared as data and guarded against the module's own value keys, so a
#: renamed or dropped result key fails the suite instead of silently emptying a
#: compliance column.
_FACTOR_PAIRS: Tuple[Tuple[str, str, str], ...] = (
    ("Positive limit manoeuvre load factor", "limit_positive_load_factor",
     "minimum_required_positive_factor"),
    ("Negative limit manoeuvre load factor", "limit_negative_load_factor",
     "minimum_required_negative_factor"),
)

_SPEED_PAIRS: Tuple[Tuple[str, str, str], ...] = (
    ("Design manoeuvring speed VA", "maneuver_speed_va", "minimum_maneuver_va_min"),
    ("Design cruising speed VC", "cruise_speed_vc", "minimum_cruise_vc_min"),
    ("Design dive speed VD", "dive_speed_vd", "minimum_dive_vd_min"),
    ("Design flap speed VF", "flap_speed_vf", "minimum_flap_vf_min"),
)


def _paired_table(title: str, condition: Optional[ConditionResult],
                  pairs: Sequence[Tuple[str, str, str]]) -> Optional[Table]:
    """As-computed beside the regulation's minimum, one row per pair.

    No verdict column: whether a value complies is the reviewer's finding, and a
    generator that printed "complies" would be asserting a conclusion it is not
    the authority for. The two numbers side by side are the evidence.
    """
    values = _by_key(condition)
    rows = []
    for name, computed_key, minimum_key in pairs:
        computed = values.get(computed_key)
        minimum = values.get(minimum_key)
        if computed is None:
            continue
        formatted, units = _cell(computed)
        floor = _cell(minimum)[0] if minimum is not None else ""
        rows.append([name, formatted, floor, units])
    if not rows:
        return None
    # A units column every row leaves blank is dropped rather than printed
    # empty. The limit manoeuvre load factors are the case that found this: n
    # is dimensionless -- the section body says so, and "g" would name an
    # acceleration this table does not state -- so the column carried nothing
    # but the suggestion that a unit had gone missing. Done here rather than at
    # the one table, so any dimensionless pairing added later behaves the same.
    if not any(row[3] for row in rows):
        return Table(title=title,
                     columns=["Quantity", "As computed", "FAR 23 minimum"],
                     rows=[row[:3] for row in rows])
    return Table(title=title,
                 columns=["Quantity", "As computed", "FAR 23 minimum", "Units"],
                 rows=rows)


def _speeds(project: Project,  # noqa: ARG001
            results: Mapping[str, Optional[ModuleResult]], *,
            system: UnitSystem,
            plan: Sequence[SectionPlan]) -> Section:  # noqa: ARG001
    conditions = _conditions(results.get("structural_speeds"), system)
    factors = _find(conditions, "Limit maneuver load factors")
    speeds = _find(conditions, "Structural design speeds")
    mach = _find(conditions, "Cruise/dive Mach")

    # Everything the paired table already states, plus the wing area printed in
    # section 2.1 -- so no number appears in two tables.
    paired_keys = [key for _n, a, b in _SPEED_PAIRS for key in (a, b)]
    tables = [
        _paired_table("Limit manoeuvre load factors", factors, _FACTOR_PAIRS),
        _value_table("Wing loading", factors,
                     skip=[key for _n, a, b in _FACTOR_PAIRS for key in (a, b)]),
        _paired_table("Structural design speeds", speeds, _SPEED_PAIRS),
        _value_table("Cruise and dive Mach numbers", mach),
    ]
    if speeds is not None:
        leftover = _value_table("Design speed reference values", speeds,
                                skip=paired_keys + ["wing_area_s"])
        if leftover is not None:
            tables.append(leftover)

    body = [
        "The limit manoeuvre load factors and structural design speeds the "
        "flight envelope is built on, each stated beside the minimum 14 CFR "
        "Part 23 Subpart C requires of it. Speeds are equivalent airspeeds; "
        "load factors are dimensionless and are LIMIT values.",
    ]
    far = _far_note(speeds)
    if far:
        body.append(far)
    return Section("", body=body, tables=[t for t in tables if t is not None])


# --------------------------------------------------------------------------- #
# 2.4 Flight envelope
# --------------------------------------------------------------------------- #
#: The envelope boundary, in traversal order, by the case names FLTLOADS emits.
#:
#: These nine cases are the boundary itself; the balance, rolling and asymmetric
#: cases the same module produces sit inside it and belong to the load-case
#: section. The order is a closed traversal from the 1 g stall up the positive
#: boundary, across the dive line and back along the negative one -- guarded
#: against the module's own emission order, so this declaration cannot come to
#: disagree with the analysis about which way the envelope goes.
_BOUNDARY_CASES: Tuple[str, ...] = (
    "STALL 1G", "STALL +N", "MAN A", "MAN C", "MAN D",
    "MAN -D", "MAN -C", "STALL -N", "STALL -1G",
)

#: The gust cases, drawn as marked points rather than joined into the boundary.
#:
#: They are separate design points, not vertices of the manoeuvre envelope, and
#: joining them would draw a boundary the analysis never computed.
_GUST_CASES: Tuple[str, ...] = ("GUST +C", "GUST +D", "GUST -D", "GUST -C")

#: The flaps-down envelope's own cases (14 CFR 23.345(a)): the stall line up to 2 g,
#: then VF down to 0 g. Drawn open: no computed condition closes it at low speed.
_FLAPS_DOWN_BOUNDARY_CASES: Tuple[str, ...] = (
    "STAL 2/3G", "STALL 1GL", "STALL 2G", "MAN 2G VF", "MAN 0G VF",
)
_FLAPS_DOWN_GUST_CASES: Tuple[str, ...] = ("GUST VF", "GUST -VF")

#: ``(printed name, case name, value key)`` of the corner table's columns.
_CORNERS: Tuple[Tuple[str, str], ...] = (
    ("n+ at VA", "MAN A"),
    ("n+ at VD", "MAN D"),
    ("n- at VC", "MAN -C"),
    ("n- at VD", "MAN -D"),
)

#: The reference speeds drawn as vertical lines, by structural_speeds' keys.
_ENVELOPE_VLINES: Tuple[Tuple[str, str], ...] = (
    ("VA", "maneuver_speed_va"),
    ("VC", "cruise_speed_vc"),
    ("VD", "dive_speed_vd"),
)
_FLAPS_DOWN_VLINES: Tuple[Tuple[str, str], ...] = (("VF", "flap_speed_vf"),)


def _is_flaps_down_block(cases: Mapping[str, ConditionResult]) -> bool:
    """Whether a block is FLTLOADS' flaps-down corner set, by the cases it holds."""
    return any(name in cases for name in _FLAPS_DOWN_BOUNDARY_CASES)


#: How every V-n diagram in 2.4 is constructed -- stated once, above them.
#:
#: It was each figure's caption until 2026-08-31, which printed the same three
#: sentences under four figures that differ only in their loading. A caption
#: distinguishes a figure; this describes all of them, so it belongs to the
#: subsection and the caption line is left carrying the block name alone.
_VN_CONSTRUCTION = (
    "Each boundary is drawn through the design points the analysis computed and "
    "is curved between them: the stall boundary follows the section lift curve "
    "and the compressibility correction, not a constant-CLmax parabola. Gust "
    "points are design points in their own right and are not vertices of the "
    "manoeuvre boundary. Load factors are LIMIT and dimensionless."
)


def _split_case(title: str) -> Tuple[str, str]:
    """``"CRUISE CG1 @ 0 ft, case 3: MAN A"`` -> ``("CRUISE CG1 @ 0 ft", "MAN A")``.

    Returns ``("", "")`` for a title that is not a case, so a module that grows
    a summary condition does not become a phantom envelope block.
    """
    block, _, rest = title.partition(", case ")
    if not rest:
        return "", ""
    _number, _, name = rest.partition(": ")
    return (block, name) if name else ("", "")


def _blocks(conditions: Sequence[ConditionResult],
            ) -> List[Tuple[str, Dict[str, ConditionResult]]]:
    """The envelope's loading/altitude blocks, in order, each keyed by case name."""
    order: List[str] = []
    found: Dict[str, Dict[str, ConditionResult]] = {}
    for condition in conditions:
        block, case = _split_case(condition.title)
        if not block:
            continue
        if block not in found:
            order.append(block)
            found[block] = {}
        found[block][case] = condition
    return [(block, found[block]) for block in order]


def _point(condition: ConditionResult) -> Optional[Tuple[float, float]]:
    """``(V, n)`` for one case, or ``None`` when either is missing."""
    values = _by_key(condition)
    speed = values.get("v_eas")
    factor = values.get("load_factor_nz")
    if speed is None or factor is None:
        return None
    return float(speed.value), float(factor.value)


def _envelope_figure(block: str, cases: Mapping[str, ConditionResult],
                     vlines: Sequence[Tuple[str, float]], index: int) -> Figure:
    """One block's V-n diagram: boundary polyline, gust points, speed lines."""
    flaps_down = _is_flaps_down_block(cases)
    boundary = [_point(cases[name])
                for name in (_FLAPS_DOWN_BOUNDARY_CASES if flaps_down else _BOUNDARY_CASES)
                if name in cases]
    joined = [p for p in boundary if p is not None]
    series = []
    if joined:
        # Closed: back to the first vertex, so the envelope reads as a boundary
        # rather than an open path that happens to end near where it began. The
        # flaps-down set has no negative side to return along, and stays open.
        closed = joined if flaps_down else joined + [joined[0]]
        series.append(Series("Manoeuvre and stall boundary",
                             [v for v, _n in closed], [n for _v, n in closed],
                             "solid"))
    points = []
    for name in _FLAPS_DOWN_GUST_CASES if flaps_down else _GUST_CASES:
        condition = cases.get(name)
        if condition is None:
            continue
        point = _point(condition)
        if point is not None:
            points.append((name, point[0], point[1]))
    # No caption. What the four V-n figures would each say is the same sentence
    # about the same construction, and a caption repeated once per loading is
    # not a caption but a refrain -- it is stated once in the subsection body
    # (:data:`_VN_CONSTRUCTION`) instead. The block is in the title, which is
    # what distinguishes one figure from another and all the caption line needs
    # to carry (owner, 2026-08-31).
    return Figure(
        key=f"vn_{index}", family="vn",
        title=f"Flight envelope -- {block}",
        data=PlotData("V (KEAS)", "Load factor n", series, points, list(vlines),
                      points_label="Gust design points"),
    )


def _corner_table(blocks: Sequence[Tuple[str, Dict[str, ConditionResult]]],
                  ) -> Optional[Table]:
    """The manoeuvre corner load factors, one row per block."""
    rows = []
    for block, cases in blocks:
        if _is_flaps_down_block(cases):
            continue        # none of these corners; its own are 2 g and 0 g at VF
        row = [block]
        for _name, case in _CORNERS:
            condition = cases.get(case)
            point = _point(condition) if condition is not None else None
            # At the module's own unit for the factor (dimensionless on the
            # envelope), so the cell is the source value printed, not re-typed.
            row.append(format_value(point[1], _by_key(condition)["load_factor_nz"].units)
                       if point is not None else "")
        rows.append(row)
    if not rows:
        return None
    return Table(
        title="Manoeuvre envelope corner load factors",
        columns=["Loading and altitude"] + [name for name, _c in _CORNERS],
        rows=rows,
        note="Dimensionless LIMIT load factors, read from the design cases "
             "plotted above. The negative boundary closes to zero at the dive "
             "speed (14 CFR 23.333(d)), so the n- at VD column is that closure "
             "point and is zero to within the solution tolerance of the balance "
             "it was found by; it is reproduced as computed rather than "
             "rounded.")


#: ``(printed name, MACHLIM value key)`` of the speed/altitude table's columns.
#:
#: Guarded against the module's own keys, so a renamed key empties the table in
#: the suite rather than on the page.
_MACH_LIMIT_COLUMNS: Tuple[Tuple[str, str], ...] = (
    ("V(MC) cruise", "v_mc"),
    ("V(MNE) never-exceed", "v_mne"),
    ("V(MD) dive", "v_md"),
)


def _speed_altitude_figure(project: Project) -> Figure:
    """2.4's first figure: the operating envelope in speed and altitude.

    Placed ahead of the V-n diagrams because it is the envelope the V-n
    diagrams are cut from: each one is a slice at a stated altitude, and the
    speeds their boundaries run to are the speeds this figure draws.

    One builder, shared with the summary report (OR-7) --
    :func:`sloads.report.content.speed_altitude_plot_data`.
    """
    data = speed_altitude_plot_data(project)
    if data is None:
        return Figure(
            "speed_altitude", "Speed and altitude envelope",
            absent_reason="this airplane has no Mach-limited boundary -- no "
                          "MACHLIM inputs are entered, so the operating envelope "
                          "is bounded by the design speeds of 2.3 alone",
        )
    return Figure(
        "speed_altitude", "Speed and altitude envelope",
        data=data,
        caption="The operating envelope from sea level to the maximum operating "
                "altitude. Each boundary is constant in equivalent airspeed below "
                "the shoulder altitude and Mach-limited above it, so the kink in "
                "each line is the shoulder. Vh is marked at sea level, where it is "
                "entered: it is the maximum level-flight speed, not a limit, and "
                "the analysis carries no altitude variation of it. Speeds are "
                "equivalent airspeeds and are LIMIT design speeds; nothing here "
                "is scaled to ultimate.",
    )


def _mach_limit_table(result: Optional[ModuleResult],
                      system: UnitSystem) -> Optional[Table]:
    """The plotted speed/altitude boundaries, from MACHLIM's own result.

    The figure's numeric corners (SS 4.3), read rather than re-derived (G-OR-3).
    Only the Mach-limited rows are tabulated: below the shoulder each speed is
    its shoulder value held constant, which the note states rather than the
    table repeating it as though it were a further computed row.
    """
    rows = []
    units = ""
    for condition in _conditions(result, system):
        values = _by_key(condition)
        if "altitude" not in values:
            continue
        row = [format_value(values["altitude"].value, "ft")]
        for _name, key in _MACH_LIMIT_COLUMNS:
            value = values.get(key)
            row.append(format_value(value.value, value.units) if value is not None else "")
            if value is not None and not units:
                units = value.units
        rows.append(row)
    if not rows:
        return None
    speed = f" ({units})" if units else ""
    return Table(
        title="Mach-limited speeds by altitude",
        columns=["Altitude (ft)"] + [f"{name}{speed}"
                                     for name, _key in _MACH_LIMIT_COLUMNS],
        rows=rows,
        note="The Mach-limited half of the figure above, from the shoulder "
             "altitude to the maximum operating altitude. Below the shoulder "
             "each boundary is constant in equivalent airspeed at its value in "
             "the first row, which is what the shoulder altitude is: the "
             "altitude at which an EAS limit becomes a Mach limit. MNE = 0.9 MD "
             "(Ch 6). These are LIMIT design speeds.",
    )


def _envelope(project: Project,
              results: Mapping[str, Optional[ModuleResult]], *,
              system: UnitSystem,
              plan: Sequence[SectionPlan]) -> Section:  # noqa: ARG001
    conditions = _conditions(results.get("flight_envelope"), system)
    blocks = _blocks(conditions)

    # The speed/altitude envelope opens the subsection: the V-n diagrams that
    # follow are slices of it, and a reader meets the envelope before its cuts.
    figures = speed_altitude_figures(project, system=system)
    figures += vn_figures(project, system=system, results=results)
    # ...and the two trim figures note 60 §7 moved into the port list. They
    # close the subsection rather than open it: the envelope and its cuts are
    # what this section delivers loads from, and the balancing tail load
    # against CG is the explanation of the sign those loads carry.
    figures += trim_figures(project, system=system)
    table = _corner_table(blocks)
    mach = _mach_limit_table(results.get("mach_limit"), system)

    # The candidate set lives in Appendix A (note 44 §23), and each component
    # section's own case register states the set it carries; the plan has never
    # had a "flight_envelope_cases" row to point at (#230).
    cases_ref = appendix_ref(VN_CONDITIONS)
    body = [
        "The operating envelope in speed and altitude, and then the flight "
        "envelope itself, one diagram per loading and altitude analysed. "
        "Each diagram shows the manoeuvre and stall boundary of that "
        "condition together with the gust design points at the cruise and dive "
        "speeds, against the design speeds of the preceding section.",

        _VN_CONSTRUCTION,

        "The design cases selected on these envelopes -- the speed, load factor, "
        "attitude and balance of each condition carried into the component load "
        f"analyses -- are tabulated in full in {cases_ref}, and each component "
        "section's own case register states the set it carries.",
    ]
    far = _far_note(conditions[0] if conditions else None)
    if far:
        body.append(far)
    return Section("", body=body, figures=figures,
                   tables=[t for t in (mach, table) if t is not None])


# --------------------------------------------------------------------------- #
# Section 3 -- Wing Loads (OR-48 ... OR-56)
# --------------------------------------------------------------------------- #
#: The step whose result this section reports, named once.
_WING_STEP = "wing_loads"

#: Positions of the subsections other prose points at, so a cross-reference is
#: composed from the numbering owner rather than typed as "3.1" (F-R2).
_WING_INPUTS = 0
_WING_CASES = 1
_WING_ROLLING = 2
_WING_ASSESSED = 3
_WING_DISTRIBUTIONS = 4


def _load_cell(value: LoadValue, ultimate: bool) -> Tuple[str, str]:
    """``(formatted value, units)`` for one **load**, through the boundary.

    :func:`_cell`'s sibling, and deliberately a separate function rather than a
    parameter on it. Section 2 passes ``sf=1.0`` because it holds no loads and a
    factor there would encode a claim it does not make (OR-44).

    **The boundary no longer scales** (note 49 OR-89/OR-116): the value printed
    is the calc's own and the case's factor is stated in the table's ``SF``
    column. This is what lets the report be read against Appendix A, which is a
    **limit** oracle — the defect note 49 E-c found was §3 printing 1.5x the
    manual's figures with every oracle test still green, because the oracle
    tests compare below this line and never cross it.

    A load computed already ultimate keeps its ``-ULT`` marker (OR-118); section
    2's ``sf=1.0`` cannot trip that, because it passes no loads.
    """
    marked = ultimate_units(value.units, value.quantity) if ultimate else value.units
    return format_value(value.value, value.units), marked


def _required_sf(condition) -> float:
    """The case's factor, refusing a condition that prescribes none.

    These tables render load cases only, so ``None`` here is a defect upstream
    rather than a cell to render — the same loud failure the render boundary
    takes (OR-82). (Note 48 OR-78 made the report ULTIMATE; note 49 OR-116 made
    it LIMIT like everything else. Either way a load case has a factor and a
    non-load case is not in this table.)
    """
    sf = condition.safety_factor
    if sf is None:
        raise ValueError(
            f"{condition.title!r} (FAR {condition.far_reference}) prescribes no "
            "safety factor but is rendered in a load-case report table; see "
            "sloads.safety_factors.prescribes_factor (design note 48)")
    return sf


def _wing_net(project: Project) -> List[WingLoadResult]:
    """The net wing load distributions, transferred to the surface's LRA.

    Asked of ``net_loads``' own builders -- the same pair the Export page and the
    summary report call -- so the section, the appendix and the exported deck
    describe one set of numbers. Returns ``[]`` rather than raising: G-OR-7 keeps
    a half-filled project building a complete document, and the callers turn an
    empty list into a stated absence.
    """
    from ..modules.net_loads import build_net_loads, loads_ref_axis_results

    try:
        net = build_net_loads(project)
        return list(loads_ref_axis_results(project, net.wing_net))
    except REFUSALS:
        return []


def _torsion_axis(results: Sequence[object]) -> str:
    """What the distributions' torsion is stated about, from the results."""
    return str(getattr(results[0], "torsion_axis", "")) if results else ""


def _wing_surface_name(project: Project) -> str:
    """The surface the wing-load chain runs on, as WINGINER names it."""
    return getattr(project.wing_mass, "surface", "wing") or "wing"


_LRA_NOTE = (
    "The loads reference axis (LRA) is the chordwise line every distributed "
    "load in this section is stated about: the shears and bending moments are "
    "unaffected by the choice, and the torsion is not. The replicated "
    "programs accumulate torsion about the local 25 per cent chord, so for the "
    "oracle the LRA is the quarter chord; in this suite the axis is entered per "
    "surface, and the torsion is transferred to it at the delivery boundary by "
    "Myy(LRA) = Myy(25%) + Sz (X(LRA) - X(25%)). The table gives the axis "
    "point at each load station and the figure draws it on the planform, so the "
    "axis a torsion is measured about can be read off the airplane rather than "
    "assumed."
)


def _lra_station_table(net: Sequence[object],
                       system: UnitSystem) -> Optional[Table]:
    """The loads reference axis, station by station.

    The axis coordinates are the transferred results' own station points -- the
    transform's output, not a second reading of the planform (OR-6). Coordinates
    are geometry: nothing here is scaled to ultimate and nothing is marked.
    """
    if not net:
        return None
    stations = list(getattr(net[0], "stations", ()))
    if not stations:
        return None
    u = Units(system)
    length = u.label("length")
    rows = [[str(index), u.plain(s.y, "length"), u.plain(s.x, "length"),
             u.plain(s.z, "length")]
            for index, s in enumerate(stations, start=1)]
    axis = _torsion_axis(net)
    return Table(
        title=f"Loads reference axis by station ({axis})",
        columns=["Station", f"Butt line Y ({length})",
                 f"Station X on the axis ({length})", f"Waterline Z ({length})"],
        rows=rows,
        note=("The stations are the load stations the air-load and inertia "
              "distributions are evaluated at, root to tip. These are "
              "coordinates, not loads: nothing in this table is scaled to "
              "ultimate and nothing carries a safety factor."))


def _lra_planform_figure(project: Project, net: Sequence[object],
                         system: UnitSystem) -> Figure:
    """The wing planform with its loads reference axis drawn on it."""
    from .planform_tex import LRA_STYLE, OUTLINE_STYLE

    key, title = "planform_wing_lra", "Wing loads reference axis"
    name = _wing_surface_name(project)
    surface = project.geometry.by_name(name) if project.geometry else None
    if surface is None:
        return Figure(key=key, title=title,
                      absent_reason=("the project defines no wing planform, so "
                                     "there is no surface to draw an axis on."))
    if not net:
        return Figure(key=key, title=title,
                      absent_reason=("the wing load distributions were not "
                                     "produced, so the axis they are stated "
                                     "about cannot be drawn."))
    scale, length_units = _length_channel(system)
    mirror = bool(surface.symmetric)
    # The provenance word from the one owner (#235), never typed in place.
    word = _PROVENANCE_WORD[_planform_assumed(project, name)]
    try:
        series = _region_series(project, name, OUTLINE_STYLE, "Wing planform",
                                mirror, "butt", scale)
    except ValueError as problem:
        return Figure(key=key, title=title,
                      absent_reason=("the wing planform cannot be drawn as "
                                     f"{word} -- {problem}"))
    axis = _torsion_axis(net)
    stations = list(getattr(net[0], "stations", ()))
    points = [_oriented("butt", s.x * scale, s.y * scale) for s in stations]
    series.append(Series(f"Loads reference axis ({axis})" if axis
                         else "Loads reference axis",
                         [x for x, _y in points], [y for _x, y in points],
                         LRA_STYLE))
    if mirror:
        series.append(Series("", [-x for x, _y in points],
                             [y for _x, y in points], LRA_STYLE))
    x_label, y_label = _PLANFORM_AXES["butt"]
    return Figure(
        key=key, title=title,
        data=PlotData(f"{x_label} ({length_units})",
                      f"{y_label} ({length_units})", series,
                      [("", x, y) for x, y in points],
                      # Named, or the marker inherits the V-n figure's default
                      # and this figure's stations are legended "Design CG
                      # cases" -- a legend naming a different figure entirely,
                      # which is the defect ``points_label`` was added for.
                      points_label="Load stations", to_scale=True),
        caption=(f"The wing as {word}, with the loads reference axis of this "
                 f"analysis ({axis}) drawn through the load stations every "
                 "distributed load in this section is stated at. The marked "
                 "points are those stations. Nothing in this figure is a load."))


#: The wing lift coefficients the span load is drawn at, and how each is named.
#:
#: ``None`` means *the airplane's own CLmax*, taken from the aero set's
#: ``stall_cl`` rather than typed here: a span load drawn to a constant somebody
#: chose would be a plot of this module's opinion (OR-52).
_SPAN_LOAD_CASES: Tuple[Tuple[str, Optional[float]], ...] = (
    ("CL = 0 (basic distribution)", 0.0),
    ("CL = 1.0", 1.0),
    ("CL = CLmax", None),
)

_SPAN_LOAD_STYLES = ("dotted", "solid", "dashed")


def _wing_aero_row(project: Project):
    """The aero input row the wing's span load is built from, or ``None``."""
    from ..models import same_name
    from ..modules.airloads import resolve_aero_surfaces

    name = _wing_surface_name(project)
    try:
        rows = resolve_aero_surfaces(project)
    except REFUSALS:
        return None
    for row in rows:
        if same_name(row.name, name):
            return row
    return None


def _span_load_figure(project: Project, clmax: Optional[float],
                      system: UnitSystem, *, flaps_down: bool = False) -> Figure:
    """``c*cl`` along the span at the three reference lift coefficients, on the
    clean wing or on its landing section data (design note 89 D-89.1).

    Each curve is AIRLOADS' own distribution evaluated at a target ``CL`` -- the
    report calls the owner once per coefficient rather than combining the
    additive and basic parts itself, which is what keeps a three-curve figure
    inside OR-6.

    **These are LIMIT.** A span load at a target ``CL`` is an input to the load
    cases below, not a delivered load, so it is neither scaled nor marked -- and
    it says so, because a figure in a section whose every other number is
    LIMIT must not leave the reader to assume which kind this is (OR-49, OR-94a).
    """
    from dataclasses import replace as _replace

    from ..modules.airloads import flaps_down_aero, schrenk_distribution

    key, title = "wing_span_load", "Wing span loading (LIMIT)"
    name = _wing_surface_name(project)
    surface = project.geometry.by_name(name) if project.geometry else None
    aero = _wing_aero_row(project)
    if flaps_down:
        key, title = "wing_span_load_flaps", "Wing span loading, flaps down (LIMIT)"
        try:
            aero = flaps_down_aero(aero) if aero is not None else None
        except REFUSALS as exc:
            return Figure(key=key, title=title, absent_reason=str(exc))
    if surface is None or aero is None:
        return Figure(key=key, title=title,
                      absent_reason=("the project carries no wing planform and "
                                     "aerodynamic row to distribute a lift "
                                     "coefficient over."))
    u = Units(system)
    series: List[Series] = []
    for (label, target), style in zip(_SPAN_LOAD_CASES, _SPAN_LOAD_STYLES):
        cl = clmax if target is None else target
        if cl is None:
            continue
        try:
            table = schrenk_distribution(surface, _replace(aero, target_cl=cl))
        except REFUSALS:
            continue
        printed = (label if target is not None
                   else f"CL = CLmax = {format_value(cl)}")
        series.append(Series(
            printed,
            [u.plain_value(y, "length") for y in table.ye],
            [u.plain_value(v, "length") for v in table.ccl_total], style))
    if not series:
        return Figure(key=key, title=title,
                      absent_reason=("the wing span load could not be "
                                     "distributed from the planform and "
                                     "aerodynamic data as entered."))
    length = u.label("length")
    return Figure(
        key=key, title=title,
        data=PlotData(f"Butt line Y ({length})", f"Span load c*cl ({length})",
                      series),
        caption=("The Schrenk span load along the semi-span at three wing lift "
                 "coefficients: the basic distribution alone, which carries no "
                 "net lift but is not zero locally; unit CL; and the airplane's "
                 "own CLmax. This is span load c*cl, not running load -- it is "
                 "the shape the air load is distributed to, and it is an input "
                 "to the cases below. All three curves are LIMIT: no safety "
                 "factor is applied to any of them."
                 + (" The flap is in the landing position. Its lift is in the "
                    "basic distribution, which steps at the end of the flap; the "
                    "step is not faired." if flaps_down else "")))


def _flaps_down_span_load(project: Project, system: UnitSystem) -> Figure:
    """The flaps-down span load, or its absence with the reason (OR-53): never the
    clean curves under a flaps-down heading."""
    aero = _wing_aero_row(project)
    if aero is None or aero.flaps_down is None:
        return Figure(
            key="wing_span_load_flaps",
            title="Wing span loading, flaps down (LIMIT)",
            absent_reason=(
                "this project enters no landing section data for the wing -- the "
                "zero-lift angle, profile drag and pitching moment along the span "
                "with the flap down -- so there is no flaps-down span load to draw."))
    config = getattr(project.aero_coeffs, "flaps_down", None)
    return _span_load_figure(project, getattr(config, "stall_cl", None) or None,
                             system, flaps_down=True)


#: ``(figure key, title, curve attribute, points attribute, y label)`` for the
#: two airplane-coefficient figures 3.1 carries.
_AERO_CURVE_FIGURES: Tuple[Tuple[str, str, str, str, str], ...] = (
    ("aero_cl_alpha", "Airplane-less-tail lift coefficient (LIMIT)",
     "lift", "cl", "CL"),
    ("aero_cm_alpha", "Airplane-less-tail pitching moment (LIMIT)",
     "moment", "cm", "CM"),
)


def _aero_curves(project: Project):
    """``(curves, config)`` for the cruise configuration, or ``(None, None)``.

    Built through :mod:`sloads.aero_curves` -- the single authority the FLTLOADS
    balance itself evaluates -- and overlaid with the balanced points that
    balance produced, so the curve and the points on it cannot come from two
    readings of the same polynomial.
    """
    from ..aero_curves import build_aero_curves, operating_points
    from ..derived_geometry import wing_reference
    from ..modules.flight_envelope import build_envelope

    config = getattr(project.aero_coeffs, "cruise", None)
    if config is None:
        return None, None
    points = None
    try:
        reference = wing_reference(project, _wing_surface_name(project))
        if reference is not None:
            points = operating_points(build_envelope(project), config.name,
                                      wing_area_sqft=reference.s_sqft,
                                      mac_in=reference.mac)
    except REFUSALS:
        points = None
    return build_aero_curves(config, points=points), config


def _aero_curve_figure(curves, config, key: str, title: str,
                       curve_attr: str, point_attr: str, y_label: str) -> Figure:
    """One coefficient curve, with the balanced operating points on it."""
    if curves is None:
        return Figure(key=key, title=title,
                      absent_reason=("the project carries no airplane-less-tail "
                                     "aerodynamic coefficients, so there is no "
                                     "curve to draw."))
    trace = getattr(curves, curve_attr)
    series = [Series(f"Airplane less tail, as entered ({config.name})",
                     list(trace.x), list(trace.y), "solid")]
    points = curves.points
    marked = ([("", a, v) for a, v in zip(points.alpha_deg,
                                          getattr(points, point_attr))]
              if points is not None and len(points) else [])
    return Figure(
        key=key, title=title,
        data=PlotData("Angle of attack (deg)", y_label, series, marked,
                      points_label="Balanced envelope points (tail on)"),
        caption=(
            "The entered coefficient curve of the airplane less its horizontal "
            "tail -- the tail-off data the flight balance solves against -- "
            "with every balanced condition marked on it. A marked point is the "
            "tail-on solution at that angle of attack, recovered from the "
            "point's own dimensional output rather than from a second "
            "evaluation of the polynomial: it sits on the curve because the "
            "balance carries the tail load as a separate force rather than "
            "inside this coefficient, and any visible departure is the "
            "compressibility correction at that point's Mach. The tail load "
            "itself is a load and is reported with the tail. Coefficients are "
            "dimensionless and are stated LIMIT; nothing in this figure is "
            "scaled or marked ultimate."))


def _wing_inputs(project: Project, *, system: UnitSystem,
                 plan: Sequence[SectionPlan]) -> Section:
    """3.1 -- the wing data the load cases were run from."""
    net = _wing_net(project)
    figures = wing_axis_figures(project, system=system)
    figures += wing_span_load_figures(project, system=system)
    figures += wing_mass_span_figures(project, system=system)
    figures += aero_curve_figures(project, system=system)
    table = _lra_station_table(net, system)
    body = [
        "This subsection states the wing data the load cases of this section "
        "were run from: the axis the loads are stated about, the span load the "
        "air load is distributed to, and the airplane lift and moment "
        "coefficients the flight cases were balanced against. The planform "
        "itself is stated in " + section_ref(plan, "configuration_layout")
        + " and is not repeated here.",

        "The coefficients are the airplane less its horizontal tail, which "
        "is the form the balance requires and the form the aerodynamic data "
        "was produced in. The tail-on airplane is the balanced solution at each "
        "condition: the same angle of attack with the balancing tail load "
        "carried as a separate force, which is why the balanced conditions are "
        "marked on the tail-off curve rather than drawn as a second curve. "
        "This analysis publishes no tail-on lift coefficient of its own.",
        _LRA_NOTE,
        "The span loading and the coefficient curves below are inputs to the "
        "load cases and are stated LIMIT. Every load case in the rest of this "
        "section is delivered LIMIT. Both kinds carry the label wherever "
        "they are printed, so no number in this section leaves its basis to be "
        "inferred.",
    ]
    return Section("", body=body, figures=figures,
                   tables=[t for t in (table,) if t is not None])


def _sign_note(plan: Sequence[SectionPlan]) -> str:
    """The axes and sign statement, with its own cross-reference composed."""
    return (
        "Loads are stated in airplane axes, and both moments are stated about "
        "the loads reference axis given in "
        + subsection_ref(plan, _WING_STEP, _WING_INPUTS) + ". The symbols, "
        "their units and whether each is an applied increment or a cumulative "
        "load are tabulated below; the full sign convention is the "
        "analysis-wide one and is not restated per section.")


def _cg_weight(project: Project, name: str) -> Optional[float]:
    """The entered weight of the CG case ``name`` (OR-46: as entered, labelled)."""
    for case in list(getattr(project.weight, "cg_cases", ()) or ()):
        if case.name == name:
            return case.weight_lb
    return None


#: What the sign of the register's load factors means.
#:
#: Not a footnote. ``Nz`` here is the **inertia** load factor -- the negative of
#: the airplane's flight load factor, because the inertia opposes the air load
#: (``wing_inertia._resolve_case``: ``Nz = -NZ``) -- so a +3.8 g manoeuvre is
#: printed as -3.8. A reader who does not know that reads a table of positive-g
#: conditions as a table of negative ones, which is exactly what happened in the
#: owner's review of this section (2026-09-03).
_LOAD_FACTOR_SIGN = (
    "Nz is the inertia load factor, which opposes the air load and is therefore "
    "the negative of the airplane's flight load factor: a case printed at "
    "Nz = -3.8 is a +3.8 g condition. Nx is the inertia drag factor on the same "
    "convention.")


def _negative_case_sentence(net: Sequence[object],
                            where: str = "section") -> str:
    """Whether the analysed set contains a negative-flight-load-factor case.

    A wing is enveloped by its positive *and* its negative conditions -- FAR
    23.333(c)'s negative manoeuvre and the negative gust reverse the bending the
    positive cases produce. A set holding only positive-g cases does not envelop
    the wing, and on the printed sign convention that is not visible at a glance:
    every load factor in the table is a negative number either way. So it is
    stated (OR-58) -- in 3.2 and again in Appendix B (``where``), because the
    reader of an appendix must not need 3.2 to learn the document holds no
    down-bending wing case (#229).
    """
    if not net:
        return ""
    # Inertia Nz < 0 is a positive-g condition; > 0 is a negative-g one.
    negative = [r for r in net if float(getattr(r, "nz", 0.0)) > 0.0]
    if negative:
        names = ", ".join(getattr(r, "case", "") for r in negative)
        return (f"The set includes {len(negative)} negative-load-factor "
                f"condition{'' if len(negative) == 1 else 's'} ({names}), which "
                "reverse the bending the positive cases produce.")
    return (
        "Every case run here is a positive-load-factor condition. The set holds "
        f"no negative-load-factor case, so the distributions in this {where} do "
        "not envelop the wing: the negative manoeuvre and negative gust "
        "conditions of 14 CFR 23.333(c), which reverse the bending, are not "
        "among them.")


def _wing_selection(project: Project):
    """``(SELECT's wing conditions, the V-n matrix it searched)``, or ``([], None)``.

    The selection is asked for even when it is overridden, because *whether it was
    overridden* is a fact the register has to state (OR-57): a section that
    presents three entered cases as the outcome of a search is describing an
    analysis nobody ran.

    Read through :func:`sloads.modules.select.default_critical`, the same owner
    every other section of this document comes through (#272). Until then this
    was the report's one call to ``build_critical``, and 3.2's own claim -- that
    these are "the same cases the summary, the distributions and the
    station-by-station appendix state, one set projected four ways" -- was the
    thing that made the bypass a defect rather than a style question: a second
    enumeration is free to disagree with the first, and the set is exactly what
    note 44 OR-172's admission changes. It changes nothing on the wing today,
    because the conditions OR-172 admits are ``component="vtail"``; that is the
    reason this was latent, not a reason to keep two routes.
    """
    from ..modules.flight_envelope import build_envelope
    from ..modules.select import default_critical

    try:
        conditions = [c for c in default_critical(project).conditions
                      if getattr(c, "component", "") == "wing"]
    except REFUSALS:
        conditions = []
    try:
        envelope = build_envelope(project)
    except REFUSALS:
        envelope = None
    return conditions, envelope


def _matrix_sentence(envelope) -> str:
    """What the V-n matrix the selection searched actually enumerates.

    The reader's question this answers is a real one: a V-n diagram states a
    speed and a load factor and says nothing about weight, centre of gravity or
    altitude, so the set of *points* behind it has to be described or the
    selection looks like it ran on twenty conditions rather than on every
    combination of them.
    """
    if envelope is None or not envelope.vn:
        return ("The balanced V-n matrix the selection searches was not "
                "produced for this project.")
    points = envelope.vn
    configs = sorted({p.config for p in points})
    cgs = sorted({p.cg for p in points})
    altitudes = sorted({p.altitude_ft for p in points})
    conditions = len({p.condition for p in points})
    altitude_text = (f"the single altitude {format_value(altitudes[0], 'ft')} ft"
                     if len(altitudes) == 1
                     else "the altitudes "
                          + ", ".join(f"{format_value(a, 'ft')} ft" for a in altitudes))
    return (
        f"The selection searches the balanced V-n matrix: {len(points)} points, "
        f"every combination of {len(configs)} configuration"
        f"{'' if len(configs) == 1 else 's'} "
        f"({', '.join(configs)}), {len(cgs)} weight and centre-of-gravity "
        f"case{'' if len(cgs) == 1 else 's'} ({', '.join(cgs)}), "
        f"{altitude_text}, and {conditions} flight conditions. A V-n diagram "
        "states a speed and a load factor and nothing about loading or "
        "altitude; the matrix behind it carries all three, and it is the matrix "
        "that is searched.")


def _selection_table(conditions: Sequence[object],
                     run: Sequence[str]) -> Optional[Table]:
    """Every wing condition the selection names, and whether it was run.

    Printed whether or not the two agree, because the case a section does *not*
    carry is the one a reader has no other way of finding.
    """
    if not conditions:
        return None
    rows = []
    for condition in conditions:
        ref = getattr(condition, "case_ref", None)
        label = getattr(condition, "label", "")
        rows.append([
            getattr(ref, "case_id", "") or "--",
            label or "--",
            getattr(ref, "far_reference", "") or "--",
            str(getattr(condition, "case", "") or "--"),
            getattr(ref, "cg", "") or "--",
            "yes" if label in run else "no",
        ])
    return Table(
        title="Critical wing conditions named by the selection",
        columns=["Case", "Condition", "14 CFR", "V-n point", "CG case",
                 "Run here"],
        rows=rows,
        note=("The governing wing condition of each FAR family, as the "
              "critical-load selection found it in the V-n matrix. A condition "
              "marked 'no' is named by the selection and is not carried into "
              "the wing analysis of this project, because the project enters "
              "its own wing case list and an entered list is used as entered."
              + _feasibility_note(conditions)))


def _substitute_table(project: Project, component: str,
                      system: UnitSystem) -> Optional[Table]:
    """The substitutes of one component, against the conditions they stand in for
    (design note 88 D-88.5); ``None`` when the project has none."""
    from ..modules.balance import build_balanced_cases
    from ..modules.balance.queries import substitute_carrier
    from ..modules.select import (
        default_critical,
        default_envelope,
        substitute_pairs,
        substitute_quantities,
    )

    try:
        pairs = substitute_pairs(default_critical(project), default_envelope(project).vn)
    except REFUSALS:
        return None
    u = Units(system)
    rows = []
    pairs = [p for p in pairs if p[0].component == component]
    cases = []
    if pairs and component == "fuselage":
        try:
            cases = build_balanced_cases(project)
        except REFUSALS:
            cases = []
    for cond, point, alt, at in pairs:
        carrier = substitute_carrier(cases, alt)
        name = (getattr(alt.case_ref, "case_id", "") or "--") + (
            f" (the deck's {carrier})" if carrier else "")
        for what, units, critical, substitute in substitute_quantities(cond, point, alt, at):
            cells = [u.load(v, "force", _required_sf(cond)) if units == "lb" else format_value(v, units)
                     for v in (critical, substitute, substitute - critical)]
            rows.append([getattr(cond.case_ref, "case_id", "") or "--", cond.label, point.cg,
                         name, at.cg,
                         f"{what} ({u.ult_label('force') if units == 'lb' else units})", *cells,
                         sf_cell(_required_sf(cond))])
    if not rows:
        return None
    return Table(
        title="Substitute conditions (LIMIT)",
        columns=["For case", "Condition", "Its loading", "Substitute", "Substitute's loading",
                 "Quantity", "Critical", "Substitute value", "Difference", "SF"],
        rows=rows,
        note=("The itemized weights cannot produce the loading of the conditions in the first "
              "column, so no balanced airplane case can carry them. The substitute is the worst "
              "condition of the same kind on a loading they can produce. It stands in for the "
              "critical one in the solver deck and differs from it as stated."))


def _wing_case_table(project: Project, net: Sequence[object],
                     system: UnitSystem) -> Optional[Table]:
    """3.2's run register: one row per selected wing case."""
    if not net:
        return None
    u = Units(system)
    rows = []
    for result in net:
        ref = getattr(result, "case_ref", None)
        cg = getattr(ref, "cg", "") or ""
        weight = _cg_weight(project, cg)
        rows.append([
            getattr(ref, "case_id", "") or "--",
            getattr(result, "case", "") or "--",
            getattr(ref, "run", "") or "--",
            getattr(ref, "far_reference", "") or "--",
            cg or "--",
            u.plain(weight, "mass") if weight is not None else "--",
            format_value(getattr(ref, "speed_kt", 0.0) or 0.0, "kt(EAS)"),
            format_value(getattr(ref, "altitude_ft", 0.0) or 0.0, "ft"),
            format_value(getattr(result, "nz", 0.0), "g"),
            format_value(getattr(result, "nx", 0.0), "g"),
        ])
    return Table(
        title="Wing load cases run",
        columns=["Case", "Condition", "Run", "14 CFR", "CG case",
                 f"Weight ({u.label('mass')})", "V (KEAS)", "Altitude (ft)",
                 "Nz", "Nx"],
        rows=rows,
        note=("The cases carried into the wing analysis, each with the loading "
              "it was run at and the paragraph of 14 CFR Part 23 it is required "
              "by. Run is the manoeuvre label of the balanced V-n point the "
              "case was taken from -- with the CG case, altitude and "
              "configuration, the name of that point independent of its "
              "position in the matrix (design note 63 D-63.11); the case id is "
              "the deliverable's number. Speed is equivalent airspeed and "
              "altitude is feet: both are aviation standard in either unit "
              "system and are never converted. The weight is the CG case as "
              "entered, and the CG case is the mass state the inertia was "
              "built from. "
              + _LOAD_FACTOR_SIGN
              + " Nz and Nx are LIMIT and dimensionless, and the loads they "
              "produce are delivered LIMIT below."))


def _provenance_sentence(entered: bool, named: Sequence[str],
                         run: Sequence[str], missing: Sequence[str]) -> str:
    """Where the analysed case list came from -- selection, or entry (OR-57).

    Two different statements, and the report may not make the first while the
    second is true. An entered list is legitimate -- it chooses which slots run
    and can state an explicit mass state or override a derived value -- but it
    is the project's list, not the selection's, and the difference is the
    reader's to see (OR-46's rule, applied to a case set rather than a value).
    The accelerated roll's unbalanced moment is **derived** on either route
    (design note 52, D-52.2/D-52.9): it comes from condition A's root bending
    and the 23.349(a) percentage, not from the aileron analysis.
    """
    if not entered:
        return ("The cases below are the critical-load selection's own result: "
                "the governing condition of each FAR family, taken from the "
                "matrix without further choice.")
    sentence = (
        "The cases below are the wing case list entered in this project: a "
        "filter on the selection's slots, not a second source of points "
        "(design note 63 D-63.7). An entered case that names a slot runs at "
        "the slot's delivered point -- the net-governing run -- and carries "
        "what the entry states over the selection: an explicit mass state, or "
        "a value entered in place of a derived one (an accelerated-roll case's "
        "unbalanced rolling moment is otherwise derived from condition A, as "
        "the rolling-conditions subsection states).")
    if missing:
        sentence += (
            " The selection names "
            f"{len(named)} governing wing conditions and {len(run)} "
            f"{'is' if len(run) == 1 else 'are'} carried here; "
            f"{', '.join(missing)} "
            f"{'is' if len(missing) == 1 else 'are'} named and not run, and "
            "the table below states which is which.")
    return sentence


#: The symbols section 3 uses, in the order a reader meets them: the point
#: first, then what is applied at it, then what the structure carries there.
#:
#: A table rather than a sentence because the distinction the section turns on
#: -- which quantities are per-strip increments and which are running totals --
#: is a property of each symbol, and prose that carries it for ten symbols at
#: once is prose nobody checks a column heading against (owner review,
#: 2026-09-03).
_NOMENCLATURE: Tuple[Tuple[str, str, str, str], ...] = (
    ("X", "Station, positive aft along the fuselage reference line",
     "length", "coordinate"),
    ("Y", "Butt line, positive outboard on the starboard wing",
     "length", "coordinate"),
    ("Z", "Waterline, positive up", "length", "coordinate"),
    ("Fx", "Chordwise force applied at the station", "force", "increment"),
    ("Fy", "Spanwise force applied at the station (none in this suite)",
     "force", "increment"),
    ("Fz", "Normal force applied at the station", "force", "increment"),
    ("Mx", "Free moment applied about X (none under strip theory)",
     "moment", "increment"),
    ("My", "Free torsion applied about Y", "moment", "increment"),
    ("Mz", "Free moment applied about Z (none under strip theory)",
     "moment", "increment"),
    ("Sz", "Normal shear carried across the station", "force", "cumulative"),
    ("Sx", "Chordwise shear carried across the station", "force", "cumulative"),
    ("Mxx", "Bending moment about X", "moment", "cumulative"),
    ("Myy", "Torsion carried across the station", "moment", "cumulative"),
    ("Mzz", "Chord bending moment about Z", "moment", "cumulative"),
)


def _nomenclature_table(net: Sequence[object], system: UnitSystem) -> Table:
    """The symbols of section 3, each stated as increment or cumulative.

    The one owner of the distinction: a column heading anywhere in section 3 or
    its appendix names a symbol from this table and nothing else.
    """
    u = Units(system)
    axis = _torsion_axis(net) or "loads reference axis"
    rows = [[symbol, quantity, u.label(dim), sense]
            for symbol, quantity, dim, sense in _NOMENCLATURE]
    return Table(
        title="Notation", columns=["Symbol", "Quantity", "Units", "Sense"],
        rows=rows,
        note=("An increment is the load applied at that station alone. A "
              "cumulative value is the load the structure carries there: the "
              "sum of everything outboard of it, accumulated from the tip "
              f"inboard. Torsion is stated about the {axis}. "
              "The applied moments Mx, My and Mz are right-handed about the "
              "airplane axes; the carried Mxx, Myy and Mzz are the beam's own "
              "positive-magnitude bending and torsion, so Mxx and Mx share a "
              "sense while Mzz is the negation of a body-axis Mz. "
              "Coordinates are geometry -- they are neither scaled to ultimate "
              "nor marked."))


def _derivation_note(net: Sequence[object]) -> str:
    """How the cumulative loads are built from the applied ones.

    Written out because the appendix is a deck: a reader assembling a structural
    model from it has to know which of these terms the model will generate for
    itself, and there is no way to tell that from the column headings alone.
    """
    axis = _torsion_axis(net) or "loads reference axis"
    reference = appendix_ref(WING_LOAD_STATIONS)
    tail = (f" That is why {reference} tabulates the applied vector at each "
            "station's own point rather than the differences of the cumulative "
            "columns: the differences are mostly transfer, and a model given "
            "them would count it twice.") if reference else ""
    return (
        "The cumulative loads are the applied loads summed from the tip "
        "inboard. Writing i for a station, i+1 for the station outboard of it "
        f"and dy for the strip width, all moments about the {axis}:\n"
        "  Sz(i) = Sz(i+1) + Fz(i)\n"
        "  Sx(i) = Sx(i+1) + Fx(i)\n"
        "  Mxx(i) = Mxx(i+1) + Sz(i+1) dy\n"
        "  Myy(i) = Myy(i+1) - Sz(i+1) [X(i+1) - X(i)] + Sx(i+1) [Z(i+1) - "
        "Z(i)] + Myy free(i)\n"
        "  Mzz(i) = Mzz(i+1) + Sx(i+1) dy\n\n"
        "The two terms carrying Sz and Sx into Myy, and the terms carrying Sz "
        "into Mxx and Sx into Mzz, are position transfers -- the shear already "
        "carried at the station, moved across the sweep, dihedral and span of "
        "the bay. They are not applied loads, and a structural model generates "
        "them itself from its own geometry. Of the six applied components only "
        "My is non-zero: Fx and Fz are the applied forces, and Fy, Mx and Mz "
        "are zero for every row of this load set." + tail)


def _point_load_note(net: Sequence[object]) -> str:
    """How a concentrated wing mass enters, stated only where there is one."""
    if not any(getattr(r, "point_loads", ()) for r in net):
        return ""
    return (
        "A concentrated wing mass -- an engine, a gear leg, fuel, a store -- is "
        "not part of any strip. It applies a point force at its own X, Y and Z, "
        "and enters the cumulative loads of every station inboard of it: Fz and "
        "Fx into the shears, and their moments about that station's axis into "
        "Mxx and Myy. It carries no free moment of its own, because every "
        "moment it produces is that force acting through an arm the geometry "
        "already states. Fuel in a tank enters as a row of such forces along the "
        "tank, one per strip of it.")


def _wing_mass_tie_sentence(project: Project, system: UnitSystem,
                            net: Sequence[object] = ()) -> str:
    """The wing's mass model, and that each case's inertia is its own loading's (#257).

    Until design note 63 the suite carried two models of the wing's mass --
    WINGINER's entered panel and concentrated list, and the item data base's
    WING rows -- and this sentence reported whether they agreed. Since v67
    there is one: the panel is derived from the WING-tagged PANEL items and
    the concentrated masses are the POINT rows of **each case's own loading**
    (D-63.1, D-63.6), so the sentence now states that, names the mass state
    each case ran at, and reports the per-case tie
    (:func:`sloads.mass_distribution.wing_state_tie`) -- ``0 lb`` apart on
    every case, or the gap and its cause. An entered panel override is the
    one second opinion left, and is named when set.

    ``""`` when there is no wing mass input. A mass state the half-span models
    refuse (:class:`~sloads.mass_distribution.WingAsymmetric`, #301) or a
    missing input is stated with its reason; anything else is a defect and is
    not caught (#303).
    """
    from ..mass_distribution import WingAsymmetric, wing_mass_state, wing_mass_tie, wing_state_tie

    if project.wing_mass is None or project.weight is None:
        return ""
    u = Units(system)
    mass = u.label("mass")
    states = []
    for r in net:
        ref = getattr(r, "case_ref", None)
        label = getattr(r, "mass_state", "") or ""
        cg = (getattr(ref, "cg", "") or "") if label and "loading" in label else ""
        states.append((getattr(r, "case", "") or "--", label or "(not stated)", cg))
    try:
        ties = {cg: wing_state_tie(wing_mass_state(project, cg or None))
                for _, _, cg in states}
        override = wing_mass_tie(project)
    except (WingAsymmetric, MissingInputError) as exc:
        return f"The wing's mass model could not be read for these cases: {exc}."
    gaps = [t for t in ties.values() if not t.ok]
    parts = [
        "The wing's mass is the item data base, read once per case: the "
        "distributed panel is the WING-tagged PANEL items and each concentrated "
        "mass is a POINT row of the case's own loading, so a case flown without "
        "wing fuel carries no wing-fuel relief and one flown with it carries all "
        "of it (design note 63). "
        + ("Each case below names the loading it ran at: "
           + "; ".join(f"{case} at {label}" for case, label, _ in states) + ". "
           if states else ""),
    ]
    if not gaps:
        parts.append(
            "On every case the loading's WING rows and the inertia distributed "
            "for it are the same pounds, both sides together -- the two are "
            f"{u.plain(0.0, 'mass')} {mass} apart.")
    else:
        parts.append(
            "The loading's WING rows and the inertia distributed for it differ "
            "on: " + "; ".join(
                f"{t.detail} ({u.plain(abs(t.gap), 'mass')} {mass} apart)"
                for t in gaps) + ".")
    if override is not None:
        parts.append(
            f"The panel weight is an entered override, {u.plain(override.got, 'mass')} "
            f"{mass} per side against {u.plain(override.want, 'mass')} {mass} "
            "derived from the items; the override is what WINGINER integrates.")
    return " ".join(parts)


def _variant_table(project: Project, envelope: Optional["EnvelopeResult"],
                   system: UnitSystem) -> Tuple[Optional[Table], str]:
    """3.2's variant register (design note 63 D-63.7, #292): every wing slot
    at every FLIGHT mass state, the governing run marked.

    ``(table, "")``, or ``(None, sentence)`` stating why there is none.

    Read from ``wing_variants.wing_variant_table`` on the same matrix the
    selection searched. The table states its own reason when the wing
    analysis cannot run, and that reason is printed; nothing is caught,
    because ``wing_variant_table`` raises only on a defect (#303).
    """
    if envelope is None:
        return None, ""
    from ..modules.wing_variants import wing_variant_table

    table = wing_variant_table(project, envelope)
    if not table.variants:
        return None, ("There is no wing slot variant register: "
                      f"{table.reason or 'the variant table is empty'}.")
    u = Units(system)
    rows = []
    for v in table.variants:
        mark = "governing" if v.governing else ("air pick" if v.air_pick else "")
        rows.append([
            v.slot, v.cg, v.run, format_value(v.altitude_ft, "ft"), v.config or "--",
            u.plain(v.weight_lb, "mass"), format_value(v.v_eas_kt, "kt(EAS)"), format_value(v.nz, "g"),
            u.plain(v.air_root_mxx, "moment"), u.plain(v.inertia_root_mxx, "moment"),
            u.plain(v.root_mxx, "moment"), mark or "--",
        ])
    return (Table(
        title="Wing slot variants: every slot at every flight mass state",
        columns=["Slot", "CG case", "Run", "Altitude (ft)", "Config",
                 f"Weight ({u.label('mass')})", "V (KEAS)", "Nz",
                 f"Air root Mxx ({u.label('moment')})",
                 f"Inertia root Mxx ({u.label('moment')})",
                 f"Net root Mxx ({u.label('moment')})", "Marked"],
        rows=rows,
        note=("Each slot of the wing search is assessed at every FLIGHT "
              "weight/CG case: the air load is that family's own governing "
              "point among the points balanced at the case, the inertia is "
              "the case's loading (design note 63 D-63.7). The governing "
              "variant -- the extreme signed root bending, largest for the "
              "positive-lift slots and most negative for the negative ones -- "
              "is the run the slot is delivered as, under the slot's W id; the "
              "selection's air pick over the whole matrix is marked where it "
              "is not also the governing run. The steady-roll torsion slot and "
              "the load-factor extremes are delivered at their air pick, "
              "because their criterion is not the bending. The flaps-down "
              "conditions, where the project has them, are ranked on their own "
              "root loads and are not in this register. Root bending is "
              "the same about the 25 % chord and the loads reference axis; "
              "Nz is WINGINER's, the negated flight load factor. Every "
              "moment is LIMIT; the safety factor of its slot is stated in "
              "the wing root loads table and is applied to none of them.")), "")


def _flaps_down_table(project: Project, envelope: Optional["EnvelopeResult"],
                      system: UnitSystem) -> Optional[Table]:
    """The critical flaps-down wing conditions with the root loads they are the
    extremes of (design note 89 D-89.5); ``None`` where the project has none."""
    from .. import load_types
    from ..modules.wing_variants import _FLAPS_DOWN_CRITERIA, flaps_down_picks
    from ..safety_factors import table_for

    if envelope is None:
        return None
    u = Units(system)
    moment = u.label("moment")
    factors = table_for(project)
    rows = [[" / ".join((k.slot, *k.also)),
             "; ".join(_FLAPS_DOWN_CRITERIA[s][0] for s in (k.slot, *k.also)), k.run.run, k.run.cg,
             format_value(k.run.v_eas_kt, "kt(EAS)"),
             u.plain(k.run.root_mxx, "moment"), u.plain(k.run.root_myy_lra, "moment"),
             u.plain(k.run.root_mzz, "moment"),
             # A run is its slot's load type (design note 90 D-90.3).
             format_value(factors.row(load_types.of_label(k.slot)).factor)]
            for k in flaps_down_picks(project, envelope.vn)]
    if not rows:
        return None
    return Table(
        title="Critical flaps-down wing conditions (LIMIT)",
        columns=["Condition", "Extreme of", "Run", "CG case", "V (KEAS)",
                 f"Root Mxx ({moment})", f"Root Myy ({moment})", f"Root Mzz ({moment})", "SF"],
        rows=rows,
        note=("Each condition is the extreme of its own root load over every "
              "flaps-down point of 14 CFR 23.345(a) at every flight loading, net of "
              "inertia. Myy is about the loads reference axis. Two names on one row "
              "are one point that is the extreme of both. SF is the 14 CFR 23.303 "
              "factor the governing table prescribes, applied to none of them."))


def _wing_cases(project: Project, *, system: UnitSystem,
                plan: Sequence[SectionPlan]) -> Section:
    """3.2 -- what was run, at what condition, under which rule."""
    net = _wing_net(project)
    table = _wing_case_table(project, net, system)
    conditions, envelope = _wing_selection(project)
    variants, no_variants = _variant_table(project, envelope, system)
    run = [getattr(r, "case", "") for r in net]
    entered = bool(getattr(project.wing_mass, "cases", ()) or ())
    named = [getattr(c, "label", "") for c in conditions]
    missing = [name for name in named if name not in run]
    body = [
        "The wing is analysed at a subset of the flight envelope: not every "
        "point of it, but the conditions that govern the wing structure. Those "
        "cases are listed below, and they are the same cases the summary, the "
        "distributions and the station-by-station appendix state -- one set, "
        "projected four ways.",
        _matrix_sentence(envelope),
        _provenance_sentence(entered, named, run, missing),
        _negative_case_sentence(net),
        _wing_mass_tie_sentence(project, system, net),
        no_variants,
        _sign_note(plan),
        _derivation_note(net),
        _point_load_note(net),
    ]
    body = [paragraph for paragraph in body if paragraph]
    tables = [t for t in (table, _selection_table(conditions, run),
                          _substitute_table(project, "wing", system),
                          variants,
                          _flaps_down_table(project, envelope, system),
                          _nomenclature_table(net, system))
              if t is not None]
    if table is None:
        return Section("", body=body,
                       absent_reason=("No wing load cases were produced for "
                                      "this project, so there is nothing to "
                                      "register."))
    return Section("", body=body, tables=tables)


#: ``(LoadValue key, dimension for ``Units.plain``, row label)`` of the
#: accelerated roll's published derivation (design note 52, D-52.4), in the
#: order the construction runs. ``None`` is a dimensionless or
#: system-independent value printed through ``format_value`` on its own units.
_ROLL_ROWS: Tuple[Tuple[str, Optional[str], str], ...] = (
    ("other_side_percent", None, "Other-side percentage p (23.349(a)(2))"),
    ("condition_a_cl", None, "Condition A wing CL"),
    ("condition_a_v_eas", None, "Condition A speed"),
    ("condition_a_root_mxx", "moment", "Condition A root bending (governing side)"),
    ("unbalanced_rolling_moment", "moment", "Unbalanced rolling moment -(1 - p/100) x root"),
    ("roll_acceleration", None, "Roll acceleration UNB g / Iwxx"),
)

#: The steady roll's CAM 3.222 schedule, as published on the TORS case.
_SCHEDULE_ROWS: Tuple[Tuple[str, str], ...] = (
    ("aileron_down_va", "Down aileron at VA"),
    ("aileron_down_vc", "Down aileron at VC"),
    ("aileron_down_vd", "Down aileron at VD"),
    ("aileron_down_deflection", "Down aileron at the case's own speed"),
)


def _wing_rolling(project: Project, *, system: UnitSystem,
                  plan: Sequence[SectionPlan]) -> Section:
    """3.3 -- the rolling conditions (design note 52, D-52.6).

    The method of 23.349(a) and (b), the percentage, the unbalanced moment's
    derivation with its numbers, the roll acceleration and the deflection
    schedule -- each read from the ``LoadValue`` s the selection published on
    the delivered case (D-52.4), so the section states the values the loads
    were computed from and never re-derives one (OR-6). The distributions
    3.4 and 3.5 print for these cases are the governing (100 %) side.
    """
    conditions, _ = _wing_selection(project)
    by_label = {getattr(c, "label", ""): c for c in conditions}
    acrl, tors = by_label.get("ACRL"), by_label.get("TORS")
    if acrl is None and tors is None:
        return Section("", body=[], absent_reason=(
            "The selection names no rolling condition for this project, so "
            "there is no 23.349 construction to state."))
    u = Units(system)
    body = [
        "14 CFR 23.349 builds two rolling conditions. The accelerated roll "
        "(paragraph (a)) modifies symmetric condition A -- the stall line at "
        "the limit load factor, not the point at VA -- so that 100 per cent "
        "of the semispan air load acts on one side and p per cent on the "
        "other. p is 75 per cent at every weight for the normal, utility and "
        "commuter categories, per 23.349(a)(2) as amended by Amendment 23-48; "
        "the source manual's 70-to-75 per cent rule is the earlier wording, "
        "and the deviation is stated with the approved corrections of this "
        "document's methods statement. The airplane is balanced at the "
        "average of the two sides, (100 + p)/200 of the limit load factor, "
        "and the difference is an unbalanced rolling moment, (1 - p/100) "
        "times condition A's root bending, which the wing's mass reacts by "
        "roll acceleration. It is derived from the air load; no aileron "
        "geometry enters it.",
        "The distributions of the rolling cases in "
        + subsection_ref(plan, _WING_STEP, _WING_DISTRIBUTIONS)
        + " and the appendix are the governing (100 per cent) side: condition A's air "
        "load with the roll point's own inertia and the relief of the roll "
        "acceleration. The other side is the same rows at p per cent of the "
        "air load and is not printed, as the source prints only the "
        "governing side.",
    ]
    ail = project.aileron_loads
    inboard = ail.inboard_y_in if ail is not None else None
    outboard = ail.outboard_y_in if ail is not None else None
    body.append(
        "The steady roll (paragraph (b)) is the symmetric air load at two "
        "thirds of the limit load factor at VA, VC and VD, with the aileron "
        "down by the full deflection at VA, VA/VC of it at VC and half of "
        "VA/VD of it at VD. The section pitching moment over the aileron "
        + ("is modified by -0.01 per degree of that deflection, between the "
           f"aileron's entered butt lines {format_value(inboard, 'in')} and "
           f"{format_value(outboard, 'in')} in."
           if inboard is not None and outboard is not None else
           "would be modified by -0.01 per degree of that deflection; the "
           "aileron's butt lines are not entered for this project, so the "
           "section pitching moment is the entered one along the whole span, "
           "as the source's worked example ran it, and the torsion of the "
           "steady roll does not include the increment."))
    sfs: Dict[str, float] = {r.case: r.safety_factor for r in _wing_net(project)}
    carried = [label for label in ("ACRL", "TORS") if label in sfs]
    if carried:
        body.append(
            "Every rolling case delivered here is LIMIT; its factor of "
            "safety is stated per case ("
            + ", ".join(f"{label} {format_value(sfs[label], '')}" for label in carried)
            + ") and applied nowhere.")
    tables = []
    typed = entered_rolling_case(project, "ACRL")
    entered_unb = typed is not None and typed.unbal_moment is not None
    if acrl is not None and typed is not None and entered_unb:
        body.append(
            "This project enters the accelerated roll's unbalanced rolling "
            "moment, and the entered value is the couple the wing and the "
            "balanced deck carry; the derivation is stated beside it for "
            "comparison.")
    if acrl is not None:
        values = {v.key: v for v in getattr(acrl, "loads", ())}
        rows = []
        for key, dim, row_label in _ROLL_ROWS:
            v = values.get(key)
            if v is None:
                continue
            label = ("Unbalanced rolling moment, as entered"
                     if key == "unbalanced_rolling_moment" and entered_unb else row_label)
            if dim is not None:
                rows.append([label, u.plain(v.value, dim), u.label(dim)])
            else:
                rows.append([label, format_value(v.value, v.units), v.units or "--"])
        if rows:
            tables.append(Table(
                title="Accelerated roll: the unbalanced rolling moment and its derivation",
                columns=["Quantity", "Value", "Units"], rows=rows,
                note=("At the run the accelerated-roll case is delivered at. "
                      "The roll acceleration is per second squared in both "
                      "unit systems; the source prints it unlabelled.")))
    if tors is not None:
        values = {v.key: v for v in getattr(tors, "loads", ())}
        rows = [[label, format_value(values[key].value, "deg"), "deg"]
                for key, label in _SCHEDULE_ROWS if key in values]
        if rows:
            tables.append(Table(
                title="Steady roll: the down-aileron deflection schedule",
                columns=["Quantity", "Value", "Units"], rows=rows,
                note=("CAM 3.222 at the steady-roll speeds of the delivered "
                      "case's altitude; the last row is the deflection the "
                      "selection ranked the case on and the load applies.")))
    return Section("", body=body, tables=tables)


def _wing_summary_table(result: Optional[ModuleResult],
                        system: UnitSystem) -> Optional[Table]:
    """3.4's root values, one row per case, LIMIT with each case's own factor
    stated beside it.

    Built from the module's own conditions, so the quantities printed are the
    ones ``net_loads`` publishes -- including both torsions where the loads
    reference axis is not the quarter chord, which is the pair OR-51 requires
    the section to keep distinct.
    """
    conditions = _conditions(result, system)
    if not conditions:
        return None
    first = conditions[0]
    keys = [value.key for value in first.values]
    labels = {value.key: value for value in first.values}
    columns = ["Case", "Condition", "SF"]
    for key in keys:
        _text, units = _load_cell(labels[key], is_ultimate(first))
        columns.append(f"{labels[key].label} ({units})".replace(" ()", ""))
    rows = []
    for condition in conditions:
        ref = condition.case_ref
        by_key = {value.key: value for value in condition.values}
        row = [getattr(ref, "case_id", "") or "--",
               getattr(ref, "condition", "") or condition.title,
               format_value(_required_sf(condition))]
        for key in keys:
            value = by_key.get(key)
            row.append(_load_cell(value, is_ultimate(condition))[0]
                       if value is not None else "--")
        rows.append(row)
    return Table(
        title="Wing root loads by case (LIMIT)",
        columns=columns, rows=rows, small=True,
        note=("Root values of each selected case. Every load is LIMIT and "
              "states the safety factor prescribed for its case in its own row; "
              "nothing here has been multiplied by it. The "
              "torsion names the axis it is stated about; where the loads "
              "reference axis is not the quarter chord both are given, and they "
              "are the same load about two axes rather than two loads."))


def _wing_summary(results: Mapping[str, Optional[ModuleResult]], *,
                  system: UnitSystem,
                  plan: Sequence[SectionPlan]) -> Section:
    """3.4 -- the load cases assessed, at the root."""
    table = _wing_summary_table(results.get(_WING_STEP), system)
    body = [
        "The root of the wing carries the whole of each distribution, so the "
        "values below size the wing and are the ones a reader checks first. "
        "The distributions they are the root of are plotted in "
        + subsection_ref(plan, _WING_STEP, _WING_DISTRIBUTIONS)
        + " and tabulated station by station in "
        + (appendix_ref(WING_LOAD_STATIONS) or "the appendix") + ".",
    ]
    if table is None:
        return Section("", body=body,
                       absent_reason=("The wing load analysis produced no "
                                      "conditions for this project."))
    return Section("", body=body, tables=[table])


#: ``(figure key, station attribute, dimension, title)`` for 3.5's distributions.
#:
#: Chord bending Mzz is here (OR-72, superseding OR-55). OR-55 left it out as a
#: load "nobody reads off a plot"; at the root it is larger than the torsion
#: that does get a figure on four of the five example cases, so the reason did
#: not survive its own numbers. The five figures are the five columns of the
#: cumulative appendix, in the same order -- one projection each, and no
#: quantity the appendix tabulates goes unplotted.
_DISTRIBUTION_FIGURES: Tuple[Tuple[str, str, str, str], ...] = (
    ("wing_shear_sz", "sz", "force", "Vertical shear Sz"),
    ("wing_bending_mxx", "mxx", "moment", "Bending moment Mxx"),
    ("wing_torsion_myy", "myy", "moment", "Torsion Myy"),
    ("wing_shear_sx", "sx", "force", "Drag shear Sx"),
    ("wing_chord_bending_mzz", "mzz", "moment", "Chord bending Mzz"),
)

_CASE_STYLES = ("solid", "dashed", "dotted", "dashdotted", "densely dashed")


def _distribution_figure(net: Sequence[WingLoadResult], key: str, attr: str, dim: str,
                         title: str, system: UnitSystem, assessed: str) -> Figure:
    """One quantity along the span, every selected case on one axes."""
    axis = _torsion_axis(net)
    named = f"{title} ({axis})" if attr == "myy" and axis else title
    if not net:
        return Figure(key=key, title=f"{named} (LIMIT)",
                      absent_reason=("the wing load distributions were not "
                                     "produced for this project."))
    u = Units(system)
    series = []
    for result, style in zip(net, _CASE_STYLES * 4):
        stations = list(getattr(result, "stations", ()))
        if not stations:
            continue
        sf = case_sf(result)
        ref = getattr(result, "case_ref", None)
        name = getattr(ref, "case_id", "") or getattr(result, "case", "")
        series.append(Series(
            f"{name} {getattr(result, 'case', '')}".strip(),
            [u.plain_value(s.y, "length") for s in stations],
            [u.load_value(getattr(s, attr), dim, sf) for s in stations], style))
    if not series:
        return Figure(key=key, title=f"{named} (LIMIT)",
                      absent_reason=("the wing load distributions carry no "
                                     "stations to plot."))
    return Figure(
        key=key, title=f"{named} (LIMIT)",
        data=PlotData(f"Butt line Y ({u.label('length')})",
                      f"{named} ({u.ult_label(dim)})", series),
        caption=(f"{named} along the semi-span, every selected wing case on one "
                 "axes. The quantity is cumulative: it is summed from the tip "
                 "inboard, so a value is what the wing carries across that "
                 "station and not the load applied at it. All values are "
                 "LIMIT, each case stating its own safety factor as "
                 f"stated in {assessed}."))


def _wing_distributions(project: Project, *, system: UnitSystem,
                        plan: Sequence[SectionPlan]) -> Section:
    """3.5 -- the net distributions of every selected case."""
    net = _wing_net(project)
    axis = _torsion_axis(net)
    assessed = subsection_ref(plan, _WING_STEP, _WING_ASSESSED)
    figures = wing_distribution_figures(project, system=system,
                                        assessed=assessed)
    body = [
        "The distributions below are the net wing loads: the air load and "
        "the inertia load of the same case summed station by station, which is "
        "what the structure carries. Air and inertia are not shown separately; "
        "the loads shown are the net external load, referred to the loads "
        "reference axis" + (f" ({axis})" if axis else "") + ".",
        "Every case selected for the wing is drawn on each axes, so the "
        "governing case for a quantity can be read off the figure rather than "
        "taken on assertion. The station values behind these curves are "
        "tabulated in "
        + (appendix_ref(WING_LOAD_STATIONS) or "the appendix") + ".",
    ]
    return Section("", body=body, figures=figures)


def _wing_loads(project: Project, results: Mapping[str, Optional[ModuleResult]],
                *, system: UnitSystem, plan: Sequence[SectionPlan]) -> Section:
    """Section 3 -- Wing Loads, in its five subsections (OR-48; the rolling
    conditions joined at design note 52, D-52.6).

    The subsections carry no numbers of their own: each is titled here and
    numbered by :func:`build_section`, so a subsection cannot be renumbered
    without the section it sits under moving with it.
    """
    return Section("", body=[
        "This section states the wing loads: the data they were run from, the "
        "cases run, how the rolling conditions are built, the loads at the "
        "wing root, and the distributions along the span. Every load case delivered here is LIMIT with its safety "
        "factor stated and not applied, and every quantity that is not a "
        "delivered load says which it is.",
    ], subsections=[
        replace(_wing_inputs(project, system=system, plan=plan),
                title="Wing input data"),
        replace(_wing_cases(project, system=system, plan=plan),
                title="Load cases and sign convention"),
        replace(_wing_rolling(project, system=system, plan=plan),
                title="Rolling conditions"),
        replace(_wing_summary(results, system=system, plan=plan),
                title="Load cases assessed"),
        replace(_wing_distributions(project, system=system, plan=plan),
                title="Critical load distributions"),
    ])


# --------------------------------------------------------------------------- #
# Appendix B -- wing loads by station (OR-56)
# --------------------------------------------------------------------------- #
#: ``(station attribute, dimension, label)`` of each column the appendix prints.
#:
#: ``fz``/``fx`` are the **increment** each strip contributes; the rest are the
#: cumulative quantities of 3.5. Both are printed because the reader checking a
#: distribution needs the thing being summed as well as the sum, and neither is
#: recoverable from the other on a page.
#: The cumulative channels of B.2, in the order the structure carries them.
#:
#: ``Mzz`` is the chord bending the wing carries, and it is here (OR-71): it is
#: computed for every case, oracle-locked at the root (Appendix A p222), printed
#: by ``wing_span_loads.csv``, printed at the root by 3.4, and named by the
#: closure gate this appendix is written under -- and at the root it *exceeds*
#: the torsion beside it on four of the five example cases. The earlier omission
#: was recorded as "not delivered by this analysis", which was never true of the
#: number; see design note 47 section 1.3.
_CUMULATIVE_LOADS: Tuple[Tuple[str, str, str], ...] = (
    ("sz", "force", "Sz"),
    ("sx", "force", "Sx"),
    ("mxx", "moment", "Mxx"),
    ("myy", "moment", "Myy"),
    ("mzz", "moment", "Mzz"),
)

#: The applied channels of B.1 -- what a structural model is given, not what it

#: What the re-aggregation onto the beam's grids means for a reader of any
#: applied appendix (note 56 D-56.9, ruling 13). One wording, because all four
#: appendices make the same claim and a per-section paraphrase is how two of
#: them came to describe different load sets (note 44 OR-139).
#:
#: The sentence a reader most needs is the second one: a moment column that is
#: zero at a load station is **not** guaranteed zero here. Moving a force to a
#: grid across an offset makes a couple about the axes transverse to it, which
#: is exactly what keeps the resultant exact -- measured, it puts up to 839
#: lb-in of Mx on ``baron_58``'s h-tail rows, where the station-level set has
#: identically zero. G-OR-92 ("a component non-zero anywhere is not describable
#: as absent") is what makes saying so obligatory rather than optional.
LUMPED_SET_NOTE = (
    "The rows are the load set at the beam's own grids (note 56 D-56.9): the "
    "beam mesh is decided from geometry alone, so it does not align with the "
    "load stations, and several stations generally sum onto one grid. Each "
    "load moves to its grid with the exact lever-arm couple, so the set's "
    "resultant is unchanged -- but a moment component that is zero at a "
    "station need not be zero here, because moving a force across an offset "
    "makes a couple about the axes transverse to it. What the lumping costs "
    "the distribution is stated in the VMT comparison.")

#: carries. All six body-axis components are stated, in vector order, three of
#: them structurally zero: the wing chain has no producer for a spanwise strip
#: load and no wing condition is lateral (``Fy``), and a strip applies forces
#: and a section moment and nothing else, so there is no free ``Mx`` or ``Mz``
#: (all of the cumulative bending is those forces through spanwise arms). The
#: zeros are printed rather than omitted because a reader building cards from
#: this table cannot otherwise tell a zero from an omission. See
#: :func:`_derivation_note`.
_APPLIED_LOADS: Tuple[Tuple[str, str], ...] = (
    ("force", "Fx"),
    ("force", "Fy"),
    ("force", "Fz"),
    ("moment", "Mx"),
    ("moment", "My"),
    ("moment", "Mz"),
)


def applied_load_table(rows: Sequence[object], *, title: str,
                       note: str, system: UnitSystem, component: str,
                       small: bool = True) -> Optional[Table]:
    """The one applied-load appendix table, for every component (OR-139).

    B.1, C.1, D and E are this function with different rows. One column set,
    one order, one set of headings: a reader who has learnt one applied
    appendix has learnt all four, and a heading cannot drift between them
    because there is only one place it is written.

    ``Station`` and ``GID`` are both printed and are not the same identity. A
    concentrated wing mass has a name and no grid (the exported LRA beam
    model puts no node at a mass's own coordinates), so a table keyed on
    ``GID`` alone would
    print a nameless blank row for every mass -- and a table keyed on
    ``Station`` alone could not be matched to the deck, which is the whole
    claim these appendices make.

    The rows are the applied CSV's, and since #241 so is the identity: the
    ``Case`` column prints the minted ``case_id`` where the case has one, which
    is what the file's ``Case ID`` column carries. The file states the
    description and the named loading in two further columns and this table does
    not, because a page has a section around it -- Appendix F's own conditions
    table names all 33 loadings -- and a file has nothing but its own columns.

    The moments come through
    :func:`~sloads.report.applied.applied_body_moments` rather than off the
    record, because a beam stores its torsion about its own span axis and only
    that owner knows which airplane axis that is for the component in hand.
    """
    from .applied import APPLIED_CSV_NAMES, applied_body_moments

    if not rows:
        return None
    u = Units(system)
    length = u.label("length")
    columns = ["Case", "Station", "GID", f"X ({length})", f"Y ({length})",
               f"Z ({length})"]
    columns += [f"{label} ({u.ult_label(dim)})" for dim, label in _APPLIED_LOADS]
    columns.append("SF")
    out: List[List[str]] = []
    for load in rows:
        values = ((load.fx, load.fy, load.fz)          # type: ignore[attr-defined]
                  + applied_body_moments(load))        # type: ignore[arg-type]
        sf = load.safety_factor                        # type: ignore[attr-defined]
        out.append(
            [load.case_id or load.case, load.label,    # type: ignore[attr-defined]
             "" if load.gid is None else str(load.gid)]  # type: ignore[attr-defined]
            + [u.plain(getattr(load, a), "length") for a in ("x", "y", "z")]
            + [u.load(value, dim, sf)
               for value, (dim, _label) in zip(values, _APPLIED_LOADS)]
            + [format_value(sf)])
    return Table(title=title, columns=columns, rows=out, small=small, note=note,
                 data_file=APPLIED_CSV_NAMES[component])


def _case_name(result: object) -> str:
    """The case identity a table row is keyed by."""
    ref = getattr(result, "case_ref", None)
    return getattr(ref, "case_id", "") or getattr(result, "case", "")


def _applied_table(net: Sequence[WingLoadResult], system: UnitSystem,
                   assessed: str, project: Project) -> Optional[Table]:
    """B.1 -- the applied wing set: every strip, and every point mass.

    Deck-grade, which is why the point travels with the load: ``Fz`` applied at
    a station other than the one stated here produces a different ``Myy``, so a
    table that left the coordinates to a cross-reference would be half a load
    definition. The rows come from the export channel and the shape from
    :func:`applied_load_table`, so this function is now a title and a note.
    """
    from .applied import APPLIED_VERSUS_DECK, WING_ONE_SIDE, applied_loads

    if not net:
        return None
    axis = _torsion_axis(net) or "loads reference axis"
    return applied_load_table(
        applied_loads("wing", list(net), project), component="wing",
        title="Applied wing loads by station (LIMIT)", system=system,
        note=("The load applied at each station's own point: a strip row per "
              "load station, root to tip, and a row per concentrated wing mass "
              "at its own coordinates, summed onto the grids. Together they "
              "are the whole applied set, as the six body-axis components a "
              "model is given. All six are printed so that a zero cannot be "
              "read as an omission. Fy is zero for every row: the wing chain "
              "produces no spanwise strip load and no wing condition is "
              "lateral, and no couple can create one. Mx and Mz are zero AT THE "
              "STATION because a strip applies forces and a section "
              "moment and nothing else -- the whole of the cumulative Mxx and "
              "Mzz is those forces acting through the spanwise arms these "
              "coordinates state -- and carry here only what the transfer to "
              "the grid put in them. " + LUMPED_SET_NOTE + " "
              f"My is the free torsion about the {axis} plus that transfer; a "
              "point mass carries none, because every moment it produces is "
              "its force acting through an arm the coordinates already state. "
              "A concentrated mass has a name and no GID: the exported stick "
              "model nodes the load stations only, so there is no grid at its "
              "coordinates to reference. "
              + WING_ONE_SIDE + " " + APPLIED_VERSUS_DECK + " "
              "Moments are right-handed about the airplane axes. Every load is "
              "LIMIT, with its case's safety factor stated in its own row and "
              f"applied to nothing, as set out in {assessed}; the coordinates "
              "are geometry and are neither scaled nor marked."))


def _cumulative_table(net: Sequence[WingLoadResult], system: UnitSystem,
                      notation: str) -> Optional[Table]:
    """B.2 -- what the structure carries at each station."""
    if not net:
        return None
    u = Units(system)
    length = u.label("length")
    columns = ["Case", "Station", f"Y ({length})"]
    columns += [f"{label} ({u.ult_label(dim)})"
                for _attr, dim, label in _CUMULATIVE_LOADS]
    columns.append("SF")
    rows: List[List[str]] = []
    for result in net:
        name = _case_name(result)
        sf = case_sf(result)
        for index, station in enumerate(getattr(result, "stations", ()), start=1):
            rows.append([name, str(index), u.plain(station.y, "length")]
                        + [u.load(getattr(station, attr), dim, sf)
                           for attr, dim, _label in _CUMULATIVE_LOADS]
                        + [format_value(sf)])
    if not rows:
        return None
    axis = _torsion_axis(net)
    return Table(
        title="Cumulative wing loads by station (LIMIT)", columns=columns,
        rows=rows, small=True,
        note=("What the wing carries at each station: the applied loads of the "
              "table above, summed from the tip inboard by the relations in "
              f"{notation}. The station coordinates are printed once, with the "
              "applied set. Torsion is stated about the "
              f"{axis or 'loads reference axis'}. These are the beam's own "
              "quantities and not the body-axis vector of the table above: "
              "Mxx and Mzz are positive-magnitude bending integrals, so Mxx "
              "shares its sense with the applied Mx while Mzz is the negation "
              f"of a body-axis Mz. The distinction is defined once, in "
              f"{notation}. Every load is LIMIT and states in its own row the "
              "factor it does not apply."))


def _wing_hosted_id_sentence() -> str:
    """Why a W- case id in the 50s to 70s is not in Appendix B (#240 R19).

    The aileron, flap and wing-tab conditions take the wing's prefix because
    the wing hosts them, so a reader searching this appendix for W-50 finds
    nothing and is not told why. The bands are read from their owner,
    :mod:`sloads.case_ids`, so the sentence cannot drift from the ids minted."""
    from ..case_ids import (
        WING_BAND_AILERON,
        WING_BAND_FLAP,
        WING_BAND_SUBSTITUTE_FLAPS_DOWN,
        WING_BAND_TAB,
        band_last,
    )

    tab_last = band_last("wing", WING_BAND_TAB)
    return (
        f"A wing case id from W-{WING_BAND_AILERON} to W-{tab_last} is not a wing "
        f"load distribution and does not appear here: W-{WING_BAND_AILERON} to "
        f"W-{WING_BAND_FLAP - 1} are the aileron's conditions, "
        f"W-{WING_BAND_FLAP} to W-{WING_BAND_TAB - 1} the flap's and "
        f"W-{WING_BAND_TAB} to W-{tab_last} a wing tab's. They share the wing's "
        "prefix because the wing carries the surface, and their loads are stated in "
        f"that surface's own section. W-{WING_BAND_SUBSTITUTE_FLAPS_DOWN} to "
        f"W-{band_last('wing', WING_BAND_SUBSTITUTE_FLAPS_DOWN)} are substitutes "
        "for the flaps-down wing conditions and do appear here.")


def _wing_filter_sentence(project: Project) -> str:
    """Which selected wing conditions this appendix does not hold (#529 item
    17), from the owner the wing files' notes read; empty where none."""
    from ..input_statements import wing_case_filter_statement

    try:
        return wing_case_filter_statement(project) or ""
    # refusal: no wing case resolves, and the appendix states its absence
    except REFUSALS:
        return ""


def _station_appendix(project: Project, *, system: UnitSystem,
                      plan: Sequence[SectionPlan]) -> Section:
    """Appendix B's content: the applied set, then the cumulative one."""
    net = _wing_net(project)
    assessed = subsection_ref(plan, _WING_STEP, _WING_ASSESSED)
    notation = subsection_ref(plan, _WING_STEP, _WING_CASES)
    applied = _applied_table(net, system, assessed, project)
    carried = _cumulative_table(net, system, notation)
    body = [
        # "Every case run", not "every selected case": the tables carry the
        # entered set, which (correctly, per C210-30) replaced the selection --
        # W-02/03/04 are named in the register and have no station tables, and
        # this sentence must not claim otherwise (#229).
        "This appendix carries the wing load distributions of "
        + section_ref(plan, _WING_STEP) + " in full: every case run, at "
        "every load station, in the airplane axes and about the loads "
        "reference axis stated in "
        + subsection_ref(plan, _WING_STEP, _WING_INPUTS) + ". It is the same "
        "result the figures are drawn from, printed rather than plotted.",
        _negative_case_sentence(net, where="appendix"),
        "It is given in two parts, because they are two different quantities "
        "and a reader who takes one for the other builds the wrong model. The "
        "first is the load applied at each station -- what a structural model "
        "is given. The second is the load carried across each station -- what "
        "that model should return. The symbols and the relation between them "
        "are stated in " + notation + ".",
        _wing_hosted_id_sentence(),
        _wing_filter_sentence(project),
    ]
    body = [paragraph for paragraph in body if paragraph]
    if applied is None or carried is None:
        return Section("", body=body,
                       absent_reason=("The wing load distributions were not "
                                      "produced for this project, so there is "
                                      "nothing to tabulate."),
                       page_break=True)
    return Section("", body=body, page_break=True, landscape=True,
                   subsections=[Section("Applied loads", tables=[applied]),
                                Section("Cumulative loads", tables=[carried])])


# --------------------------------------------------------------------------- #
# Section 4 -- Fuselage Loads (note 44 section 13, OR-94 ... OR-102, and
# section 15, OR-108 ... OR-113)
# --------------------------------------------------------------------------- #
_BODY_STEP = "fuselage_loads"

#: The folded module that owns the pull-up maneuver quantities of blocks 4 and 5.
#:
#: ``run_sections`` keys a folded module by its own name, so SELECT's result is
#: reachable from here without re-running it -- which is the whole of OR-109:
#: the fuselage page states the number the tail analysis made.
_SELECT_MODULE = "select"

#: 4.x positions, for the cross-references the subsections make to each other.
_BODY_BEAM = 0
_BODY_CASES = 1
_BODY_CRITICAL = 2
_BODY_CLOSURE = 3
_BODY_DISTRIBUTIONS = 4

#: The two h-tail conditions the manual prints in its *fuselage* summary.
#:
#: ``(block heading, SELECT's own condition label)``. p198's blocks 4 and 5 are
#: the down-tail-load pull-ups -- H5CASE and H7CASE in the source -- and not
#: their up-load siblings, which the manual prints on the tail page alone.
_PULL_UP_BLOCKS: Tuple[Tuple[str, str], ...] = (
    ("Unchecked pull-up maneuver (down tail load)", "UNCHECKED MAN DN"),
    ("Checked pull-up maneuver (down tail load)", "CHECKED MAN DN"),
)

def _body_net(project: Project) -> List[BodyLoadResult]:
    """The net fuselage load distributions, or ``[]``.

    Asked of ``body_loads``' own builder -- the same one the Export bundle and
    the Fuselage Loads page call -- so the section, the appendix and the
    exported CSV describe one set of numbers. Returns ``[]`` rather than
    raising, on ``_wing_net``'s reasoning: G-OR-7 keeps a half-filled project
    building a complete document.

    This is the **only** thing section 4 reads from the builder rather than from
    the published result (OR-95, as rewritten under OR-108): the stations live
    here and no result type carries them. The case set, the root quantities and
    the register come from the ``ModuleResult``, exactly as section 3's do.
    """
    from ..modules.body_loads import build_body_loads

    try:
        return list(build_body_loads(project))
    except REFUSALS:
        return []


def _beam_stations(project: Project) -> List[FuselageStation]:
    """The station table the Ch 15 beam was integrated over, or ``[]``."""
    from ..mass_distribution import fuselage_beam_stations

    try:
        return list(fuselage_beam_stations(project))
    except REFUSALS:
        return []


def _beam_refusal(project: Project) -> str:
    """Why there is no station table, in the owner's words, or ``""``."""
    from ..mass_distribution import fuselage_beam_stations

    try:
        fuselage_beam_stations(project)
    except REFUSALS as exc:
        return str(exc)
    return ""


def _spread_statement(project: Project) -> str:
    """Which rows of the beam are spread, and on what footing (note 86 Q1)."""
    from ..fuselage_panel import FUSELAGE_STRIPS
    from ..mass_distribution import beam_rows, is_spread_on_body

    names = [it.name for it in beam_rows(project) if is_spread_on_body(it, project)]
    if not names:
        return ""
    return (f"Of these, {' and '.join(names)} is spread along the body outline as "
            f"{FUSELAGE_STRIPS} strips: weight per unit length follows the outline's size, "
            "tilted fore or aft so that the entered centre of gravity is kept. That shape is a "
            "modelling assumption and not a cited method.")


def _beam_is_derived(project: Project) -> bool:
    """Whether the beam is the mass SSOT's derived table or the entered one.

    **Asked, never asserted** (OR-96). In this document it is always the derived
    table -- ``stations_are_override`` is ``Origin.SLOADS``, so OR-43's
    projection strips it before the section sees it -- but a section that stated
    a derivation the analysis had not made would be OR-57's defect in a second
    place, and the honest form costs one attribute read.
    """
    fm = project.fuselage_mass
    return not bool(getattr(fm, "stations_are_override", False))


def _fuselage_lra(project: Project):
    """The body beam's LRA waterline, asked of its owner (never re-derived)."""
    from ..derived_geometry import fuselage_lra

    try:
        return fuselage_lra(project)
    # refusal: an unresolvable body axis; the table and figure say so
    except (ValueError, TypeError, ZeroDivisionError):
        return None


def _beam_table(project: Project, system: UnitSystem) -> Optional[Table]:
    """4.1's station table, with the beam's own total as its last row.

    The total is a row rather than a sentence because the reader's question --
    is this beam the whole airplane? -- is answered by comparing two numbers,
    and a number in prose is a number nobody adds up.
    """
    beam = _beam_stations(project)
    if not beam:
        return None
    u = Units(system)
    length = u.label("length")
    rows = [[str(index), u.plain(station.x, "length"),
             u.plain(station.y, "length"), u.plain(station.z, "length"),
             u.plain(station.weight_lb, "mass")]
            for index, station in enumerate(beam, start=1)]
    total = math.fsum(station.weight_lb for station in beam)
    rows.append(["Total", "--", "--", "--", u.plain(total, "mass")])
    lra = _fuselage_lra(project)
    return Table(
        title="Fuselage beam stations",
        columns=["Station", f"X ({length})", f"Y ({length})", f"Z ({length})",
                 f"Weight ({u.label('mass')})"],
        rows=rows, small=True,
        note=("The lumped mass the Ch 15 beam integrates, station by station. "
              "The weights are mass and are not loads: they carry no safety "
              "factor, and the inertia forces they produce are the load, "
              "computed at each case's own load factor. "
              "Y and Z are where that mass acts -- the weight-weighted centroid "
              "of the items lumped at the station -- and are not where the beam "
              "runs: the beam is a line along "
              + (f"waterline {u.plain(lra.z_at(beam[0].x), 'length')} {length}. "
                 if lra is not None else "the body. ")
              + "Chapter 15 solves the body as a symmetric-flight vertical beam, "
                "so a mass's Y and Z enter neither its shear nor its bending; "
                "only X does. They place the mass in the exported model and in "
                "the side view above."))


def _beam_reconciliation(project: Project, system: UnitSystem) -> str:
    """How far the **entered** station table is from the beam actually run (#257).

    The gap between the two mass models, stated on the page that ships rather
    than only on the Weight & Mass screen. 4.1 already says which table the beam
    is and how many stations each holds (OR-96); what it never said is *by how
    much they disagree*, and on every shipped example that is 13-41 % of the
    beam -- the entered table is the one a reader of the project file knows, and
    a station count does not tell them they are reading a different airplane.

    Read through :func:`sloads.mass_distribution.fuselage_reconciliation`, the
    same check the GUI states, so the document and the screen cannot disagree
    about a number that is the whole point of the check. ``""`` when there is
    nothing entered to compare, which is not a finding: it is a project whose
    fuselage mass is the item data base and nothing else.
    """
    from ..mass_distribution import FUSELAGE_GAP_WARN_FRACTION, fuselage_reconciliation

    try:
        check = fuselage_reconciliation(project)
    except REFUSALS:
        return ""
    if check is None or not check.want:
        return ""
    u = Units(system)
    mass = u.label("mass")
    account = (f"those {len(list(getattr(project.fuselage_mass, 'stations', ()) or []))} "
               f"entered stations total {u.plain(check.got, 'mass')} {mass} "
               f"against the beam's {u.plain(check.want, 'mass')} {mass}")
    if check.ok:
        return (f"The two tables are the same airplane: {account}, inside the "
                f"{FUSELAGE_GAP_WARN_FRACTION * 100:g} % of the beam at which "  # note 65 exempt: prose
                "they would be describing different ones.")
    share = abs(check.gap) / abs(check.want) * 100.0
    lighter = "lighter" if check.gap < 0.0 else "heavier"
    return (f"The two tables are not the same airplane: {account} -- "
            f"{u.plain(abs(check.gap), 'mass')} {mass} {lighter}, "
            f"{share:.0f} % of the beam, past the "  # note 65 exempt: a share the sentence composes
            f"{FUSELAGE_GAP_WARN_FRACTION * 100:g} % at which an entered table "
            "is a rounding of the item data base rather than a disagreement "
            "with it. " + ("Every load in this section is the beam's, not the "
                           "entered table's." if _beam_is_derived(project) else
                           "Every load in this section is the entered table's, "
                           "which this project marks an override, and not the "
                           "item data base's."))


def _untagged_surface_statement(project: Project) -> str:
    """The empennage surfaces no weight item claims, which this beam carries (#257).

    The same question as :func:`_beam_reconciliation` from the other side, and
    stated in the same paragraph because the answer is a fact about *this* beam:
    an item the data base never tagged to a surface is carried here, at its own
    station, by :func:`sloads.mass_distribution.infer_component`'s deliberate
    refusal to guess anything else. ``""`` when every modelled surface is
    claimed, or when there is no item data base to ask.
    """
    from ..mass_distribution import untagged_tail_surfaces

    try:
        untagged = untagged_tail_surfaces(project)
    except REFUSALS:
        return ""
    if not untagged or project.weight is None or not project.weight.items:
        return ""
    names = {"htail": "horizontal tail", "vtail": "vertical tail"}
    which = " or ".join(names.get(c, c) for c in untagged)
    verb = "is" if len(untagged) == 1 else "are"
    return (f"No weight item in this data base is tagged to the {which}, so "
            f"that surface's own mass {verb} not separately accounted: whatever "
            "of it the data base holds is inside a fuselage-carried item and "
            "rides this beam at that item's station.")


def _beam_provenance(project: Project, system: UnitSystem) -> str:
    """Where the beam's mass came from, and whether the beam is whole (OR-96).

    Since #257 it also states how far the entered table is from the derived one
    and which surfaces no item claims -- the two mass checks that reached the
    Weight & Mass screen and no issued document.
    """
    from ..mass_distribution import partition_closes

    beam = _beam_stations(project)
    entered = list(getattr(project.fuselage_mass, "stations", ()) or ())
    if not _beam_is_derived(project):
        sentence = (
            f"The beam is the fuselage station table entered in this project, "
            f"{len(entered)} stations, marked an explicit override and used "
            "exactly as entered.")
    elif _beam_refusal(project):
        return f"The fuselage beam could not be derived: {_beam_refusal(project)}."
    else:
        sentence = (
            f"The beam is derived from the weight item data base, not entered: "
            f"{len(beam)} stations, lumped from the items this airplane is "
            "weighed from. " + (_spread_statement(project) + " " if _spread_statement(project) else "")
            + (f"The project also carries {len(entered)} entered fuselage "
               "stations, which are an override and are not taken here."
               if entered else
               "The project enters no fuselage stations of its own, so there "
               "is no second table to take or to reconcile against."))
    reconciliation = _beam_reconciliation(project, system)
    untagged = _untagged_surface_statement(project)
    try:
        check = partition_closes(project)
    except REFUSALS:
        return " ".join(part for part in (sentence, reconciliation, untagged)
                        if part)
    if not check.parts:              # the beam was refused; its reason is said elsewhere
        return " ".join(part for part in (sentence, reconciliation, untagged) if part)
    # The check's own ``detail`` is an Imperial diagnostic sentence; the
    # document restates the account from the check's parts through the units
    # owner, so the SI issue does not read "5990.0 lb" beside a kg table (#232).
    u = Units(system)
    mass = u.label("mass")
    account = (" + ".join(f"{name} {u.plain(value, 'mass')}"
                          for name, value in check.parts)
               + f" = {u.plain(check.got, 'mass')} {mass} against "
               + f"{u.plain(check.want, 'mass')} {mass} of items")
    partition = (
        "The beam and the wing together account for the whole airplane: "
        f"{account}."
        if check.ok else
        "The beam and the wing do not account for the whole airplane: "
        f"{account}. The distributions below integrate the beam as it "
        "stands.")
    return " ".join(part for part in (sentence, reconciliation, untagged,
                                      partition) if part)


def _carry_through(project: Project):
    """The wing carry-through, asked of its owner; ``None`` when it refuses."""
    from ..derived_geometry import carry_through

    try:
        return carry_through(project)
    # refusal: no carry-through, no spar lines; the caption drops the clause
    except (ValueError, TypeError, ZeroDivisionError):
        return None


def _body_side_view(project: Project, system: UnitSystem) -> Figure:
    """4.1's side view: the body mass, the beam it runs on, and what loads it.

    A station table answers "how much, where along the body"; it cannot answer
    "does this look like the airplane". Drawn in the X-Z plane because that is
    the plane Chapter 15 solves in, with the three things a reader checks the
    beam against: where the mass sits, where the wing takes it out, and where
    the tail puts it back in.
    """
    key, title = "body_side_view", "Fuselage mass, beam and load introduction"
    beam = _beam_stations(project)
    if not beam:
        return Figure(key=key, title=title, absent_reason=(
            _beam_refusal(project)
            or "the project has no fuselage beam stations, so there is no body to "
               "draw."))
    u = Units(system)
    scale, length = _length_channel(system)
    lra = _fuselage_lra(project)
    xs = [station.x for station in beam]
    series = []
    if lra is not None:
        # The beam itself, sampled at every station so a body-following axis
        # draws as the line it is rather than as a chord between its ends.
        series.append(Series(
            "Fuselage beam (LRA)", [x * scale for x in xs],
            [lra.z_at(x) * scale for x in xs], "solid"))
    points = [(format_value(station.weight_lb * u.plain_value(1.0, "mass"), "lb"),
               station.x * scale, station.z * scale)
              for station in beam if station.weight_lb]
    vlines = []
    carry = _carry_through(project)
    if carry is not None:
        vlines += [("front spar", carry.x_f * scale),
                   ("rear spar", carry.x_r * scale)]
    from ..modules.body_loads import tail_entry

    entry = tail_entry(project)
    if entry.x is not None:
        vlines.append(("h-tail load enters", entry.x * scale))
    if not points and not series:
        return Figure(key=key, title=title, absent_reason=(
            "the fuselage beam carries no mass and no resolvable axis to draw."))
    spar = ("the wing carry-through, where the body's load is reacted into the "
            "wing, " if carry is not None else "")
    return Figure(
        key=key, title=title,
        data=PlotData(f"Fuselage station X ({length})",
                      f"Waterline Z ({length})", series,
                      points=points, vlines=vlines,
                      points_label="Body mass stations", to_scale=True),
        caption=(
            f"The airplane in side view, to scale on equal axes. Each marker is "
            f"one beam station at the waterline its mass acts at, labelled with "
            f"that mass in {u.label('mass')}; the line is the beam those masses "
            f"are carried on. The vertical lines mark {spar}"
            "and the station the horizontal tail's balancing load is applied at. "
            "Chapter 15 solves this plane, but as a vertical beam: a mass's "
            "waterline enters neither the shear nor the bending, only its "
            "station does. The spread of the markers about the beam is therefore "
            "a fact about the airplane rather than about the loads below."))


def _carry_through_sentence(project: Project, system: UnitSystem) -> str:
    """The carry-through the unbalanced moment is reacted over (OR-97, note 50).

    Stated in 4.1 because it is geometry, and stated again beside the fitting
    loads in 4.4 because that is where a reader meets the numbers it sized. The
    provenance travels with it in both places: an assumed spar station is never
    reported as input. The stations go through the length channel: they were
    the SI issue's only stations in inches (#232).
    """
    from ..derived_geometry import carry_through

    try:
        carry = carry_through(project)
    except REFUSALS:
        carry = None
    if carry is None:
        return (
            "The wing carry-through could not be derived for this project, so "
            "the wing reaction has no box to stand in and the beam is not "
            "produced. The consequence is stated with the distributions.")
    scale, length = _length_channel(system)
    span = (f"{format_value(carry.x_f * scale, 'in')} to "
            f"{format_value(carry.x_r * scale, 'in')} {length}")
    # An assumed wing station (no side of body) is stated in the register's
    # own words, beside the spars it sits between (note 64 §7b amendment 2).
    # The persisted clause carries no number (#338): the station is the
    # result's own x_wing, stated here in this document's channel.
    net = _body_net(project)
    assumed = next(((r.x_wing, r.wing_station_note) for r in net
                    if r.wing_station_note and r.x_wing is not None), None)
    suffix = "" if assumed is None else (
        f" The wing station is ASSUMED at fuselage station "
        f"{format_value(assumed[0] * scale, 'in')} {length}, {assumed[1]}.")
    if carry.assumed:
        return (
            "The wing carry-through runs from fuselage station "
            f"{span}, and neither station was entered for this airplane: "
            "both are the estimator's, placed at "
            f"{format_value(carry.front_pct * 100.0, '%')} and "
            f"{format_value(carry.rear_pct * 100.0, '%')} per cent of the root "
            "chord. Every wing-attach fitting load in this document is "
            "therefore sized on assumed geometry. The spar stations are an "
            "input of this analysis, so entering the measured ones replaces "
            "the estimate.") + suffix
    return (
        "The wing carry-through runs from fuselage station "
        f"{span}, entered for this airplane. The wing-attach fitting loads "
        "below are sized on that geometry as entered.") + suffix


def _body_beam(project: Project, *, system: UnitSystem,
               plan: Sequence[SectionPlan]) -> Section:
    """4.1 -- the fuselage beam the loads were run on."""
    table = _beam_table(project, system)
    body = [
        "This subsection states the beam the fuselage loads were run on: the "
        "mass it carries at each station, where that mass came from, and the "
        "wing carry-through the unbalanced moment is reacted over. The "
        "fuselage geometry itself is stated in "
        + section_ref(plan, "configuration_layout") + " and is not repeated "
        "here.",
        _beam_provenance(project, system),
        _carry_through_sentence(project, system),
        "The fuselage beam excludes the wing mass outside the fuselage, which "
        "the wing analysis carries: the two together are the whole airplane, "
        "and the carry-through enters this beam as a reaction rather than as "
        "mass, so applying both would count it twice.",
    ]
    if table is None:
        return Section("", body=body,
                       absent_reason=("This project carries no fuselage beam "
                                      "stations, so there is no beam to "
                                      "state."))
    return Section("", body=body, tables=[table],
                   figures=body_side_view_figures(project, system=system))


#: How the report names the p198 quantities SELECT publishes: (column label,
#: ``LoadValue.key``, dimension). One key per column -- ``select_fuselage``
#: keys the wing reaction ``LZW - NZ*WW`` and the tail load the same way on
#: every block since #222 (2026-09-20). Until then the down blocks and the up
#: block keyed the reaction two ways, and so did the tail load, and this table
#: carried both spellings per column to fold them (note 44 OR-14, filed under
#: the 0.8.2 freeze and fixed when the freeze lifted).
_BODY_QUANTITIES: Tuple[Tuple[str, str, str], ...] = (
    ("Total fuselage load on wing", "fuselage_load_on_wing", "force"),
    ("Nz", "load_factor_nz", ""),
    ("Tail load", "tail_load", "force"),
)


def _first_value(condition: ConditionResult,
                 keys: Sequence[str]) -> Optional[LoadValue]:
    """The first of ``keys`` this condition publishes, or ``None``."""
    by_key = _by_key(condition)
    for key in keys:
        if key in by_key:
            return by_key[key]
    return None


def _case_list_source(project: Project) -> str:
    """Which of the two paths the fuselage case list came from (OR-99).

    Asked of the module that makes the choice, so the sentence and the analysis
    cannot disagree about it.
    """
    from ..modules.body_loads import case_list_source

    return case_list_source(project)


def _body_conditions(results: Mapping[str, Optional[ModuleResult]],
                     system: UnitSystem) -> List[ConditionResult]:
    """The published fuselage conditions, in the document's units."""
    return _conditions(results.get(_BODY_STEP), system)


def _vn_points(project: Project) -> Dict[str, int]:
    """``{condition label: V-n point}`` for the fuselage cases.

    Identity, not load: the V-n row a condition was selected at is part of what
    names the case, and no result type carries it. Read from the same helper the
    module published its conditions from, so there is one case list and not two.
    """
    from ..modules.body_loads import critical_fuselage_conditions

    try:
        conditions = critical_fuselage_conditions(project)
    except REFUSALS:
        return {}
    return {c.label: c.case for c in conditions if c.case is not None}


def _body_case_table(project: Project,
                     results: Mapping[str, Optional[ModuleResult]],
                     system: UnitSystem) -> Optional[Table]:
    """4.2's run register: one row per fuselage condition carried."""
    conditions = _body_conditions(results, system)
    if not conditions:
        return None
    u = Units(system)
    vn = _vn_points(project)
    rows = []
    for condition in conditions:
        ref = condition.case_ref
        label = getattr(ref, "condition", "") or condition.title
        cg = getattr(ref, "cg", "") or ""
        weight = _cg_weight(project, cg)
        rows.append([
            getattr(ref, "case_id", "") or "--",
            label,
            stated_paragraph(condition) or "--",
            str(vn.get(label, "--")),
            cg or "--",
            u.plain(weight, "mass") if weight is not None else "--",
            format_value(_required_sf(condition)),
        ])
    return Table(
        title="Fuselage load cases run",
        columns=["Case", "Condition", "14 CFR", "V-n point", "CG case",
                 f"Weight ({u.label('mass')})", "SF"],
        rows=rows,
        note=("The conditions carried into the fuselage analysis, each with the "
              "V-n point it was selected at and the paragraph of 14 CFR Part 23 "
              "it is required by. The weight is the CG case as entered. Every "
              "case states the safety factor 14 CFR 23.303 prescribes for it; "
              "no load in this section has been multiplied by it."))


#: The symbols section 4 uses, and nothing else (OR-100). ``Fx``/``Sx`` since
#: design note 21 P-16 (#218): the body carries the longitudinal inertia.
_BODY_NOMENCLATURE: Tuple[Tuple[str, str, str, str], ...] = (
    ("X", "Fuselage station, positive aft along the fuselage reference line",
     "length", "coordinate"),
    ("Fx", "Axial force applied at the station, positive aft", "force", "increment"),
    ("Fz", "Normal force applied at the station", "force", "increment"),
    ("Sx", "Axial force carried across the station", "force", "cumulative"),
    ("Sz", "Normal shear carried across the station", "force", "cumulative"),
    ("Myy", "Bending moment carried across the station, about the lateral axis",
     "moment", "cumulative"),
)

#: What section 4 does not deliver, said once and never tabulated as zeros.
#:
#: Ch 15 p103 is a symmetric-flight vertical beam solve. The lateral body case
#: is a different analysis with a different producer, so a lateral shear or a
#: lateral bending column here would be a measured zero rather than an absent
#: quantity -- OR-61's finding, applied one section over.
_BODY_ABSENCES = (
    "This analysis delivers five quantities along the body and no others: the "
    "applied normal and axial forces Fz and Fx, and the normal shear Sz, axial "
    "force Sx and bending moment Myy the structure carries. The axial force is "
    "each station weight's longitudinal inertia, Fx = Nx W, the factor the wing "
    "applies to its own masses; the non-wing drag is not distributed along the "
    "body. There is no lateral shear and no lateral bending "
    "here, and they are not tabulated as zeros: Chapter 15's beam is a "
    "symmetric-flight vertical solve, so a lateral quantity is a load this "
    "section does not produce rather than a load it measured to be zero. The "
    "torsion the body carries is likewise not part of this solve.")

#: What the sign of the register's load factors means -- and it is not
#: section 3's.
#:
#: Section 3 prints the **inertia** load factor, whose sign is the negative of
#: the airplane's; section 4's Nz is the airplane's own flight load factor,
#: straight off the V-n row. Two sections, two conventions, one document: a
#: reader who carries section 3's rule into this table reads every condition
#: backwards. So it is stated here in its own words rather than cross-referenced
#: (OR-58, applied to a section whose convention differs).
_BODY_LOAD_FACTOR_SIGN = (
    "Nz in this section is the airplane's flight load factor, taken from the "
    "V-n point that selected the condition: a +3.8 g manoeuvre is printed as "
    "+3.8 and a negative-g condition is printed negative. This is not the "
    "convention of the wing section, which prints the inertia load factor and "
    "therefore the opposite sign; the two sections state their own.")


def _body_negative_sentence(conditions: Sequence[ConditionResult]) -> str:
    """Whether the analysed fuselage set holds a negative-g condition (OR-58).

    From the analysed set, never by assertion. The condition *names* carry the
    sense in words -- ``AFT UP BENDING`` -- and a name is not a number, which is
    exactly the trap this sentence exists to close.
    """
    negative = []
    for condition in conditions:
        value = _first_value(condition, ("load_factor_nz",))
        if value is not None and value.value < 0.0:
            label = getattr(condition.case_ref, "condition", "") or condition.title
            negative.append(label)
    if negative:
        one = len(negative) == 1
        return (f"The set includes {len(negative)} negative-load-factor "
                f"condition{'' if one else 's'} ({', '.join(negative)}), which "
                f"{'reverses' if one else 'reverse'} the bending the positive "
                "cases produce.")
    return (
        "Every condition run here is a positive-load-factor case. The set holds "
        "no negative-load-factor condition, so the distributions in this "
        "section do not envelop the fuselage: the negative-g conditions, which "
        "reverse the bending, are not among them.")


def _body_nomenclature_table(system: UnitSystem) -> Table:
    """Section 4's notation, restricted to the symbols it uses."""
    u = Units(system)
    rows = [[symbol, quantity, u.label(dim) if dim else "--", sense]
            for symbol, quantity, dim, sense in _BODY_NOMENCLATURE]
    return Table(
        title="Notation", columns=["Symbol", "Quantity", "Units", "Sense"],
        rows=rows,
        note=("An increment is the load applied at that station alone. A "
              "cumulative value is the load the structure carries there: "
              "everything forward of it, accumulated nose to tail. X is "
              "geometry -- it is neither scaled nor marked. Fx, Fz, Sx, Sz and "
              "Myy are LIMIT, each case stating the factor it does not apply."))


def _body_derivation_note(project: Project) -> str:
    """How the fuselage beam is built, in the manual's own two passes."""
    from ..modules.body_loads import tail_entry_notes

    return (
        "The beam follows Reference 1 page 103 with the wing reacting the body "
        "at one station. The inertia of each station weight at that case's "
        "load factor and the balancing tail air load "
        "leave a vertical force and a moment over. "
        + " ".join(tail_entry_notes(project)) +
        " The wing carries both, as "
        "a force and a couple at the wing station -- the side of body's own "
        "fuselage station, where the wing post of the beam model stands. The "
        "body is then integrated as two cantilevers, each from its free end "
        "toward the wing box: the forward body from the nose to the front "
        "spar and the aft body from the tail to the rear spar. Writing i for "
        "a station and i-1 for the station before it on the way in:\n"
        "  Fz(i) = -Nz W(i)    Fx(i) = Nx W(i)\n"
        "  Sz(i) = Sz(i-1) + Fz(i)    Sx(i) = Sx(i-1) + Fx(i)\n"
        "  Myy(i) = Myy(i-1) + Sz(i-1) |X(i) - X(i-1)| + dZ(i) Fx(i)\n\n"
        "where Nx = -(DX - T)/W is the condition's longitudinal inertia factor "
        "(T the rated thrust of a power-on '-P' condition, zero otherwise) and "
        "dZ(i) the station mass's height above the beam axis, so the axial "
        "load bends the beam by its couple about the axis (in the aft body's "
        "published sense, the negative). "
        "Shear and bending are positive for an up load in either body, so a "
        "positive load factor bends both bodies down. Nothing is integrated "
        "between the spars: a station at or between them is an applied load "
        "the box reacts, printed with no running shear or moment. The front "
        "and rear fitting loads are the static equivalent of the one reaction "
        "at the two spars, reported for the fittings and applied nowhere.")


def _body_cases(project: Project, results: Mapping[str, Optional[ModuleResult]],
                *, system: UnitSystem,
                plan: Sequence[SectionPlan]) -> Section:  # noqa: ARG001
    """4.2 -- what was run, at what condition, under which rule."""
    conditions = _body_conditions(results, system)
    table = _body_case_table(project, results, system)
    source = _case_list_source(project)
    provenance = (
        "The cases below are the fuselage conditions carried on this project's "
        "persisted critical-load set, as the selection wrote them: they were "
        "not re-selected for this report."
        if source == "envelope" else
        "The cases below are the critical-load selection's own result, "
        "computed from the V-n matrix for this analysis: this project carries "
        "no persisted fuselage conditions.")
    body = [
        "The fuselage is analysed at the conditions that govern it, not at "
        "every point of the flight envelope. Those conditions are listed below, "
        "and they are the same set the critical summary, the closure and the "
        "distributions state -- one case list, projected four ways.",
        provenance,
        _body_negative_sentence(conditions),
        _BODY_LOAD_FACTOR_SIGN,
        _BODY_ABSENCES,
        _body_derivation_note(project),
    ]
    if table is None:
        return Section("", body=body,
                       absent_reason=("No fuselage load cases were produced "
                                      "for this project, so there is nothing "
                                      "to register."))
    return Section("", body=body,
                   tables=[table, _body_nomenclature_table(system)])


def _critical_summary_table(project: Project,
                            results: Mapping[str, Optional[ModuleResult]],
                            system: UnitSystem) -> Optional[Table]:
    """4.3's blocks 1, 2, 3 and 7 -- the balanced-airplane fuselage conditions.

    One table rather than four blocks of prose: the manual prints them as four
    stanzas of the same three quantities, and four stanzas is a format a reader
    cannot compare across.
    """
    conditions = _body_conditions(results, system)
    if not conditions:
        return None
    u = Units(system)
    vn = _vn_points(project)
    columns = ["Case", "Condition", "14 CFR", "V-n point", "SF"]
    for label, _key, dim in _BODY_QUANTITIES:
        columns.append(f"{label} ({u.ult_label(dim)})" if dim else label)
    rows = []
    for condition in conditions:
        ref = condition.case_ref
        name = getattr(ref, "condition", "") or condition.title
        sf = _required_sf(condition)
        row = [getattr(ref, "case_id", "") or "--", name,
               stated_paragraph(condition) or "--", str(vn.get(name, "--")),
               format_value(sf)]
        for _label, key, dim in _BODY_QUANTITIES:
            value = _first_value(condition, (key,))
            if value is None:
                row.append("--")
            elif dim:
                row.append(_load_cell(value, is_ultimate(condition))[0])
            else:
                row.append(format_value(value.value, value.units))
        rows.append(row)
    return Table(
        title="Critical fuselage loads (LIMIT)", columns=columns, rows=rows,
        note=("The manual's own critical-fuselage summary (Reference 1 page "
              "198): the maximum total fuselage load acting down on the wing, "
              "the maximum aft-fuselage down and up bending, and the greatest "
              "vertical inertia factor for concentrated-weight installations. "
              "Every load is LIMIT and states the safety factor prescribed for "
              "its case; nothing here has been multiplied by it. The fuselage "
              "load on the wing is the wing lift less, at that case's load "
              "factor, everything the wing carries in that case's loading: its "
              "structure, the fuel in it, and the engines and landing gear "
              "mounted on it. It is the reaction the body beam delivers at the "
              "wing. The manual takes off the wing's own weight only."
              + _feasibility_note(_tail_critical(project, "fuselage"))))


def _pull_up_table(project: Project,
                   results: Mapping[str, Optional[ModuleResult]],
                   system: UnitSystem, tail_ref: str) -> Optional[Table]:
    """4.3's blocks 4 and 5 -- the pull-up maneuvers, read from SELECT (OR-109).

    The quantities are the tail analysis's, printed here because the fuselage
    question is asked here, and **read from SELECT's own h-tail conditions**
    rather than reassembled, so the fuselage page and the tail page cannot
    disagree about a number they both print.

    Weight and CG are case identity and are stated by lookup from the case's own
    CG name (OR-110), not recomputed. The 50 per cent tail MAC station is the
    entered one (OR-112): the manual prints zero in these two blocks while its
    own tail-loads echo states the real station, and its own arithmetic closes
    only with the real one (``docs/20_theory/02_approved_corrections.md``
    §SELECT-fs50-htail).
    """
    conditions = _conditions(results.get(_SELECT_MODULE), system)
    if not conditions:
        return None
    u = Units(system)
    xt50 = getattr(project.tail_loads, "xt50", None)
    rows = []
    for _block, label in _PULL_UP_BLOCKS:
        condition = next(
            (c for c in conditions
             if getattr(c.case_ref, "condition", "") == label), None)
        if condition is None:
            continue
        ref = condition.case_ref
        cg = getattr(ref, "cg", "") or ""
        case = _cg_case_named(project, cg)
        sf = _required_sf(condition)
        by_key = _by_key(condition)

        ultimate = is_ultimate(condition)

        def cell(key: str, _by_key=by_key, _ultimate=ultimate) -> str:
            value = _by_key.get(key)
            return _load_cell(value, _ultimate)[0] if value is not None else "--"

        def increment_cell(_by_key=by_key, _ultimate=ultimate) -> str:
            # The increment the moment is formed from: total less balanced, so
            # the three force columns add in every row (#529 item 23). The
            # unchecked case's own published increment is the camber load
            # alone, measured from zero, not from the balanced load.
            total = _by_key.get("total_tail_load")
            balanced = _by_key.get("balanced_tail_load")
            if total is None or balanced is None:
                return "--"
            return _load_cell(replace(total, label="Unbalanced increment",
                                      value=total.value - balanced.value,
                                      key="unbalanced_increment"), _ultimate)[0]

        rows.append([
            getattr(ref, "case_id", "") or "--",
            stated_paragraph(condition) or "--",
            cg or "--",
            u.plain(getattr(case, "weight_lb", None), "mass") if case else "--",
            u.plain(getattr(case, "xcg", None), "length") if case else "--",
            u.plain(xt50, "length") if xt50 else "--",
            cell("balanced_tail_load"),
            increment_cell(),
            cell("total_tail_load"),
            cell("unbalanced_moment_about_cg"),
            format_value(sf),
        ])
    if not rows:
        return None
    return Table(
        title="Pull-up maneuver fuselage loads (LIMIT)",
        columns=["Case", "14 CFR", "CG case",
                 f"Weight ({u.label('mass')})", f"XCG ({u.label('length')})",
                 f"FS 50% h-tail ({u.label('length')})",
                 f"Balanced tail load ({u.ult_label('force')})",
                 f"Unbalanced increment ({u.ult_label('force')})",
                 f"Total tail load ({u.ult_label('force')})",
                 f"Unbalanced moment about CG ({u.ult_label('moment')})", "SF"],
        rows=rows, small=True,
        note=("The two pull-up maneuvers the manual prints in its fuselage "
              "summary. The tail loads and the unbalanced pitching moment are "
              "the horizontal-tail analysis's own values, reproduced here and "
              "derived in " + tail_ref + "; the weight and CG are the case's, "
              "stated by its CG name so the rest of the case is found where it "
              "is defined. The unbalanced increment is the total tail load less "
              "the balanced one. The unbalanced moment is the pitching moment "
              "that increment leaves about the CG, positive nose up, and it is "
              "the fuselage's to carry; the manual prints the checked case's "
              "with the opposite sign (approved correction). All loads are LIMIT with the factor stated and not "
              "applied."))


def _cg_case_named(project: Project, name: str):
    """The entered CG case ``name``, or ``None`` (OR-110: identity by lookup)."""
    for case in list(getattr(project.weight, "cg_cases", ()) or ()):
        if case.name == name:
            return case
    return None


def _body_advisories(plan: Sequence[SectionPlan]) -> List[str]:
    """The manual's own advisories, carried because each names something true.

    Block 1's is about where the down shear lands, block 6 is the landing
    advisory and block 7 the pitching-acceleration one. The last is carried
    because it states a limitation this analysis still has (OR-113): the linear
    half of page 103's "linear and pitching load factors" is modelled and the
    pitching half is not, so the manual's warning is a true statement about
    these numbers rather than decoration. Reproducing an advisory that named
    nothing would be decoration, which is the only reason to carry prose from a
    printed page at all.
    """
    landing = section_ref(plan, "landing_loads")
    return [
        "The maximum down load on the wing may be critical for down shear just "
        "aft of the rear wing attachment, just forward of the front wing "
        "attachment, or both, and is probably the most critical aft-fuselage "
        "down bending and shear condition for an aft-mounted engine "
        "configuration.",

        "Landing conditions are not among the cases above. The forward "
        "fuselage is critical for up bending in the three-wheel level landing "
        "and may be critical for down bending in the two-wheel level landing; "
        "those conditions are analysed in " + landing + ", and the fuselage "
        "loads of this section are flight loads only.",

        "Pitching acceleration adds algebraically to the vertical inertia at "
        "every fuselage station, and this analysis does not model it. Chapter "
        "15 resolves the fuselage inertia into a linear and a pitching load "
        "factor; the loads delivered here carry the linear half only, with the "
        "pitching acceleration taken as zero on the balanced trim cases these "
        "conditions come from. Closing that gap is open item M4-21. The "
        "greatest-vertical-inertia condition above is the one this limitation "
        "bears on most directly.",
    ]


_COUNT_WORDS = ("zero", "one", "two", "three", "four", "five", "six", "seven",
                "eight", "nine", "ten", "eleven", "twelve")


def _count_word(n: int) -> str:
    """A small count in words, a larger one in digits."""
    return _COUNT_WORDS[n] if 0 <= n < len(_COUNT_WORDS) else str(n)


def _body_critical(project: Project,
                   results: Mapping[str, Optional[ModuleResult]], *,
                   system: UnitSystem, plan: Sequence[SectionPlan]) -> Section:
    """4.3 -- the critical fuselage loads, as the manual summarises them."""
    # The pull-ups are the horizontal tail's, and "tail_loads" retired as a
    # section key when OR-129 split the tail into its two surfaces (#230).
    tail_ref = section_ref(plan, _tail_section_key("htail"))
    summary = _critical_summary_table(project, results, system)
    pull_up = _pull_up_table(project, results, system, tail_ref)
    body = [
        "This subsection is the critical-fuselage summary of Reference 1 page "
        "198: the conditions that size the fuselage, each stated with the "
        "quantities the manual prints for it. It is the first thing a reader "
        "of this section wants and is therefore given before the machinery "
        "that produces the distributions.",
    ]
    # #529 item 27: the counts are the rows printed, not the manual's seven.
    n_pull = len(pull_up.rows) if pull_up is not None else 0
    n_all = n_pull + (len(summary.rows) if summary is not None else 0)
    if n_pull:
        body.append(
            f"{_count_word(n_pull).capitalize()} of the {_count_word(n_all)} "
            "conditions are pull-up maneuvers whose quantities "
            "are derived in the tail analysis. They are printed here, where the "
            "fuselage question is asked, with a reference to " + tail_ref + ", "
            "where they are derived; they are read from that analysis and not "
            "recomputed, so the two sections state the same numbers.")
    body += _body_advisories(plan)
    tables = [t for t in (summary, _substitute_table(project, "fuselage", system), pull_up)
              if t is not None]
    if not tables:
        return Section("", body=body,
                       absent_reason=("The fuselage analysis produced no "
                                      "conditions for this project."))
    return Section("", body=body, tables=tables)


def _fitting_table(project: Project, system: UnitSystem) -> Optional[Table]:
    """4.4's wing-attach fitting loads, with their spar provenance beside them.

    The provenance is in the table and not in a footnote, because these are the
    sizing loads for the wing-attach fittings and on an airplane whose spar
    stations were never entered they are sized on an estimate (OR-97).
    """
    net = _body_net(project)
    if not net:
        return None
    u = Units(system)
    rows = []
    about = sorted({u.plain(max(s.x for s in result.stations), "length")
                    for result in net if result.stations})
    for result in net:
        if result.r_front is None or result.r_rear is None:
            continue
        sf = case_sf(result)
        ref = getattr(result, "case_ref", None)
        rows.append([
            getattr(ref, "case_id", "") or "--",
            u.plain(result.x_front, "length"),
            u.load(result.r_front, "force", sf),
            u.plain(result.x_rear, "length"),
            u.load(result.r_rear, "force", sf),
            u.load(result.m_unbalanced, "moment", sf),
            "assumed" if result.spars_assumed else "entered",
            format_value(sf),
        ])
    if not rows:
        return None
    return Table(
        title="Wing-attach fitting loads (LIMIT)",
        columns=["Case", f"X front ({u.label('length')})",
                 f"R front ({u.ult_label('force')})",
                 f"X rear ({u.label('length')})",
                 f"R rear ({u.ult_label('force')})",
                 f"M unbalanced ({u.ult_label('moment')})", "Spars", "SF"],
        rows=rows, small=True,
        note=("The front and rear spar reactions that close the beam -- the "
              "sizing loads for the wing-attach fittings. The Spars column "
              "states where their stations came from: 'entered' is the "
              "geometry this airplane was measured at, 'assumed' is the "
              "estimator's, and a fitting load marked assumed is sized on a "
              "spar location nobody entered. The unbalanced moment is the "
              "moment the first pass leaves at the aft end of the beam "
              f"(X {' or '.join(about)} {u.label('length')}), which these "
              "reactions carry. Every load is LIMIT with the factor stated and "
              "applied nowhere; the stations are geometry and are neither "
              "scaled nor marked."))


def _closure_sentence(project: Project, system: UnitSystem) -> str:
    """What the beam closed to, read off the aft end of each case.

    Chapter 15 ships no printed station oracle, so equilibrium closure is what
    this analysis is held to; a section that claims a beam closes and does not
    say to what is asking to be taken on trust.
    """
    from ..modules.body_loads import closure_residuals

    net = _body_net(project)
    if not net:
        return ""
    u = Units(system)
    res_f = res_m = peak_sz = peak_myy = 0.0
    for result in net:
        stations = list(getattr(result, "stations", ()))
        if not stations:
            continue
        force, moment = closure_residuals(result)
        res_f = max(res_f, abs(force))
        res_m = max(res_m, abs(moment))
        peak_sz = max(peak_sz, *(abs(s.sz) for s in stations))
        peak_myy = max(peak_myy, *(abs(s.myy) for s in stations))
    return (
        "The beam closes. In every case the forward body's shear and moment "
        "at the front spar, the aft body's at the rear spar, the loads "
        "applied within the box and the wing reaction sum to a vertical "
        f"residual of at most {u.plain(res_f, 'force')} {u.label('force')} "
        f"and a moment about the wing station of at most "
        f"{u.plain(res_m, 'moment')} {u.label('moment')}, against peaks "
        f"along the body of {u.plain(peak_sz, 'force')} {u.label('force')} and "
        f"{u.plain(peak_myy, 'moment')} {u.label('moment')}: the residue of "
        "the arithmetic, not a load. Chapter 15 publishes no "
        "station-by-station figures, so this closure is the acceptance "
        "criterion the distributions are held to, in place of a printed "
        "oracle.")


def _body_closure(project: Project, *, system: UnitSystem,
                  plan: Sequence[SectionPlan]) -> Section:  # noqa: ARG001
    """4.4 -- the closure of the beam and the wing-attach fitting loads."""
    table = _fitting_table(project, system)
    body = [
        "The fuselage beam is not in equilibrium under its inertia and its tail "
        "load alone: the two leave a vertical force and a moment over, and the "
        "wing carries both. This subsection states what the wing attachment "
        "carries and what is left at the aft end once it does.",
        _carry_through_sentence(project, system),
        _closure_sentence(project, system),
        "Every load in this subsection is LIMIT. The safety factor 14 CFR "
        "23.303 prescribes for each case is stated in its own row and is "
        "applied to nothing: this analysis delivers the loads, and the sizing "
        "analysis applies the factor. No special factor of 14 CFR Part 23 "
        "Subpart D -- the casting, bearing, fitting and control-surface-hinge "
        "factors of 23.619, 23.621, 23.623 and 23.625 -- is applied to any "
        "load in this document either. Those factors qualify a material "
        "allowable or a fitting's strength at the stress analysis, not the "
        "external load a loads analysis delivers, and the fitting loads above "
        "are the external loads. A fitting factor applied here would be "
        "applied twice.",
    ]
    body = [paragraph for paragraph in body if paragraph]
    if table is None:
        return Section("", body=body,
                       absent_reason=("This project produced no wing-attach "
                                      "fitting loads: see the distributions "
                                      "for why."))
    return Section("", body=body, tables=[table])


#: ``(figure key, station attribute, dimension, title)`` for 4.5.
#:
#: The two cumulative quantities, in the order the beam produces them. The
#: applied Fz is not plotted: it is an increment at a station, not a curve, and
#: it is tabulated in the appendix beside the shear it produces.
_BODY_DISTRIBUTION_FIGURES: Tuple[Tuple[str, str, str, str], ...] = (
    ("body_shear_sz", "sz", "force", "Vertical shear Sz"),
    ("body_bending_myy", "myy", "moment", "Bending moment Myy"),
)


def _body_distribution_figure(net: Sequence[BodyLoadResult], key: str, attr: str,
                              dim: str, title: str, system: UnitSystem,
                              critical: str) -> Figure:
    """One quantity along the body, every fuselage case on one axes."""
    if not net:
        return Figure(key=key, title=f"{title} (LIMIT)",
                      absent_reason=("the fuselage load distributions were not "
                                     "produced for this project."))
    u = Units(system)
    series = []
    for result, style in zip(net, _CASE_STYLES * 4):
        stations = list(getattr(result, "stations", ()))
        if not stations:
            continue
        sf = case_sf(result)
        ref = getattr(result, "case_ref", None)
        name = getattr(ref, "case_id", "") or getattr(result, "case", "")
        series.append(Series(
            f"{name} {getattr(result, 'case', '')}".strip(),
            [u.plain_value(s.x, "length") for s in stations],
            [u.load_value(getattr(s, attr), dim, sf) for s in stations], style))
    if not series:
        return Figure(key=key, title=f"{title} (LIMIT)",
                      absent_reason=("the fuselage load distributions carry no "
                                     "stations to plot."))
    return Figure(
        key=key, title=f"{title} (LIMIT)",
        data=PlotData(f"Fuselage station X ({u.label('length')})",
                      f"{title} ({u.ult_label(dim)})", series),
        caption=(f"{title} along the fuselage, every fuselage case on one set of axes. "
                 "The quantity is cumulative: it is accumulated nose to tail, "
                 "so a value is what the body carries across that station and "
                 "not the load applied at it. Every curve returns to zero at the "
                 "aft end, which is the closure the beam is held to. All values "
                 "are LIMIT, each case stating the safety factor it does not "
                 f"apply, as set out in {critical}."))


def _body_distributions(project: Project, *, system: UnitSystem,
                        plan: Sequence[SectionPlan]) -> Section:
    """4.5 -- the net distributions of every fuselage case."""
    critical = subsection_ref(plan, _BODY_STEP, _BODY_CRITICAL)
    body = [
        "The distributions below are the net fuselage loads: the inertia of "
        "the station masses, the balancing tail air load and the wing "
        "carry-through reaction, summed nose to tail, which is what the body "
        "structure carries. The station values behind these curves are "
        "tabulated in "
        + (appendix_ref(BODY_LOAD_STATIONS) or "the appendix") + ".",
    ]
    figures = body_distribution_figures(project, system=system,
                                        critical=critical)
    return Section("", body=body, figures=figures)


def _fuselage_loads(project: Project,
                    results: Mapping[str, Optional[ModuleResult]], *,
                    system: UnitSystem, plan: Sequence[SectionPlan]) -> Section:
    """Section 4 -- Fuselage Loads, in its five subsections (OR-94).

    Five rather than section 3's four: the manual's own critical-fuselage
    summary is what an analyst turns to first, and folding it into a subsection
    about closure machinery would make it a footnote to the machinery.
    """
    return Section("", body=[
        "This section states the fuselage loads: the beam they were run on, "
        "the cases run, the critical fuselage loads the manual summarises, the "
        "closure of the beam and the loads it puts into the wing attachment, "
        "and the distributions along the body. Every load case delivered here "
        "is LIMIT with its safety factor stated and not applied, and every "
        "quantity that is not a delivered load says which it is.",
    ], subsections=[
        replace(_body_beam(project, system=system, plan=plan),
                title="The fuselage beam"),
        replace(_body_cases(project, results, system=system, plan=plan),
                title="Load cases and notation"),
        replace(_body_critical(project, results, system=system, plan=plan),
                title="Critical fuselage loads"),
        replace(_body_closure(project, system=system, plan=plan),
                title="Beam closure and wing-attach fitting loads"),
        replace(_body_distributions(project, system=system, plan=plan),
                title="Load distributions"),
    ])


# --------------------------------------------------------------------------- #
# Appendix C -- fuselage loads by station (OR-101)
# --------------------------------------------------------------------------- #
def _body_station_appendix(project: Project, *, system: UnitSystem,
                           plan: Sequence[SectionPlan]) -> Section:
    """Appendix C: the fuselage set, applied in C.1 and carried in C.2.

    Split on OR-59's reasoning unchanged (OR-144): the applied load and the
    load carried are different quantities, and a reader who takes one for the
    other builds the wrong model. They shared one table until 2026-09-07, with
    the distinction carried by a sentence in the note -- the arrangement §12
    rejected for the wing, for a reason that was never the wing's alone.

    A **view of the export owner**, not a second assembler: C.1's rows are
    ``applied.applied_loads("fuselage", ...)``, the same list
    ``fuselage_applied_loads.csv`` is written from, converted at this
    document's own boundary rather than the solver deck's.
    """
    from .applied import (
        APPLIED_VERSUS_DECK,
        BODY_FREE_BODY,
        applied_loads,
        body_station_gids,
    )

    net = _body_net(project)
    body = [
        "This appendix carries the fuselage load distributions of "
        + section_ref(plan, _BODY_STEP) + " in full: every case at every "
        "station of the beam stated in "
        + subsection_ref(plan, _BODY_STEP, _BODY_BEAM) + ". It is the same "
        "result the figures are drawn from, printed rather than plotted, and "
        "the same rows the fuselage span-load export writes.",
        "It is given in two parts, because they are two different quantities "
        "and a reader who takes one for the other builds the wrong model. The "
        "first is the load applied at each station -- what a structural model "
        "is given. The second is the load carried across it -- what that model "
        "should return. The grid identifier is the one the exported deck uses, "
        "so a row here can be found in the model it built.",
    ]
    absent_c = Section("", body=body, absent_reason=(
        "The fuselage load distributions were not produced for this project, "
        "so there is nothing to tabulate."), page_break=True)
    if not net:
        return absent_c
    u = Units(system)
    lra = _fuselage_lra(project)
    applied = applied_load_table(
        applied_loads("fuselage", net, project), system=system,
        component="fuselage",
        title="Applied fuselage loads by station (LIMIT)",
        note=("The load applied at each station of the body beam. X, Y and Z "
              "place the station on the airplane: the beam runs down the "
              "centre plane on the fuselage loads reference axis, so Y is zero "
              "by construction and Z is that axis's waterline -- the position "
              "of the structure, not of the mass it carries, which the beam "
              "table states separately. All six components are printed so that "
              "a zero cannot be read as an omission. Fz and Fx are the whole "
              "applied force set: Fx is each station weight's longitudinal "
              "inertia, Nx W, reacted at the wing station, and Fy is zero for "
              "every row because the body beam has no lateral producer. My at "
              "a station is the couple its axial load makes about the axis "
              "from the mass's own waterline (and, at the wing station, the "
              "closing couple); Mx and Mz are zero AT THE STATION and carry "
              "here only the transfer to the grid. " + LUMPED_SET_NOTE + " "
              + BODY_FREE_BODY + " " + APPLIED_VERSUS_DECK + " "
              "Moments are right-handed about the airplane "
              "axes. Every load is LIMIT and states in its own row the factor "
              "it does not apply; the station is geometry and is neither "
              "scaled nor marked."))
    rows = []
    for result in net:
        ref = getattr(result, "case_ref", None)
        name = getattr(ref, "case_id", "") or getattr(result, "case", "")
        sf = case_sf(result)
        for gid, station in zip(body_station_gids(result), result.stations):
            box = station.region == "box"
            rows.append([
                name, str(gid), u.plain(station.x, "length"),
                station.region,
                "" if box else u.load(station.sx, "force", sf),
                "" if box else u.load(station.sz, "force", sf),
                "" if box else u.load(station.myy, "moment", sf),
                format_value(sf),
            ])
    if applied is None or not rows:
        return absent_c
    carried = Table(
        title="Cumulative fuselage loads by station (LIMIT)",
        columns=["Case", "GID", f"X ({u.label('length')})", "Region",
                 f"Sx ({u.ult_label('force')})",
                 f"Sz ({u.ult_label('force')})",
                 f"Myy ({u.ult_label('moment')})", "SF"],
        rows=rows, small=True,
        note=("What the fuselage carries at each station: the applied loads of "
              "C.1 accumulated from each free end toward the wing box, as "
              "defined in the notation of "
              + subsection_ref(plan, _BODY_STEP, _BODY_CASES) + ". The forward "
              "body runs from the nose to the front spar and the aft body from "
              "the tail to the rear spar, each ending in a row at its spar "
              "that applies nothing and carries the whole of that body; a "
              "station at or between the spars is the box's -- an applied "
              "load the box reacts -- and prints no running load. Shear and "
              "bending are positive for an up load in either body. The station "
              "coordinates are printed once, with the applied set. These are "
              "the beam's own quantities and not the body-axis vector of the "
              "table above; Myy is about the fuselage loads reference axis, "
              "which runs fore and aft, so the letter and the airplane axis "
              "agree here. Every load is LIMIT and states the factor it does "
              "not apply."))
    if lra is None:
        body.append(
            "The fuselage loads reference axis is not resolvable for this "
            "project, so the waterline column states zero rather than a "
            "guessed height. The station X and every load are unaffected.")
    return Section("", body=body, page_break=True, landscape=True,
                   subsections=[
                       Section("Applied loads", tables=[applied]),
                       Section("Cumulative loads", tables=[carried]),
                   ])


# --------------------------------------------------------------------------- #
# Sections 5 and 6 -- tail loads, by surface (OR-128 ... OR-137)
# --------------------------------------------------------------------------- #
#: The surface each tail section is about, and how the document names it.
#:
#: Read by every builder below, so the horizontal and the vertical section are
#: one set of code parameterised by component rather than two that have to be
#: kept in step -- the partition of OR-129 expressed once. ``surface`` is the
#: reader's noun, ``control`` the movable surface's, and ``span_axis`` names what
#: the spanwise coordinate *is*, which differs between the two: a horizontal
#: tail's is a butt line and a fin's is a waterline.
_TAIL_SURFACES = {
    "htail": {
        "surface": "horizontal tail", "control": "elevator",
        "span_axis": "butt line", "control_load_key": "elevator_load",
        "control_load_label": "Elevator load",
    },
    "vtail": {
        "surface": "vertical tail", "control": "rudder",
        "span_axis": "waterline", "control_load_key": "load_on_rudder",
        "control_load_label": "Rudder load",
    },
}


def _refusal(build: Callable[[], object],
             catches: Tuple[Type[Exception], ...] = (ValueError,)) -> Optional[str]:
    """The message of the refusal ``build`` raises, or ``None`` (#361).

    For the sections whose builder helpers hand back an empty set on any
    refusal: asked only once a set has come back empty, so the absence can say
    *why*. A :class:`MissingInputError` is an absence -- the section's own "not
    entered" wording is then true -- and answers ``None``; any other caught
    refusal answers its own message, which the section states in place of a
    "not entered" that would be false.
    """
    try:
        build()
    except MissingInputError:
        return None
    except catches as exc:
        return str(exc).rstrip(".") or type(exc).__name__
    return None


def _absence(absent: str, refused: Optional[str]) -> str:
    """An ``absent_reason``: the section's "not entered" clause, or -- when the
    inputs were present and refused -- the refusal, in the #316 shape (#361)."""
    return absent if refused is None else f"{REFUSED_REASON} {refused}."


_TAIL_REFUSALS = (ValueError, TypeError, ZeroDivisionError, KeyError)
_CONTROL_REFUSALS = (ValueError, TypeError, ZeroDivisionError, AttributeError, IndexError)


def _tail_critical(project: Project, component: str) -> List[CriticalCondition]:
    """The critical conditions for one surface, from SELECT's single owner.

    :func:`sloads.modules.select.default_critical` is the owner every other
    consumer reads -- TAILDIST distributes exactly this list -- so the report
    states the same case set the analysis ran and cannot select a tenth of its
    own. The same route section 4 takes to the fuselage blocks (OR-109).
    """
    from ..modules.select import default_critical

    try:
        return [c for c in default_critical(project).conditions
                if c.component == component]
    # refusal: no tail conditions; the section states the absence
    except (ValueError, TypeError, ZeroDivisionError):
        return []


def _tail_chordwise(project: Project, component: str) -> List[TailChordResult]:
    """The chordwise distributions for one surface (TAILDIST's own builder)."""
    from ..modules.taildist import build_tail_chordwise

    try:
        return [r for r in build_tail_chordwise(project) if r.component == component]
    # refusal: no chordwise sets; the section states the absence
    except (ValueError, TypeError, ZeroDivisionError, KeyError):
        return []


def _tail_spanwise(project: Project, component: str) -> List[TailSpanResult]:
    """The spanwise results for one surface (plan 09's ``tail_span``).

    Read from the builder rather than from a ``ModuleResult``, which is OR-95's
    ruling one section over: the station tables live nowhere else. That the
    producer is **not an oracle step** is the whole of OR-130a -- the spanwise
    loads are a modern deliverable and enter as appendix content on the
    Appendix B precedent, not as a derived section claiming a program that
    never existed.
    """
    from ..modules.tail_span import build_tail_span

    try:
        return list(build_tail_span(project).get(component, []))
    # refusal: no spanwise sets; the section and package manifest omit them
    except (ValueError, TypeError, ZeroDivisionError, KeyError):
        return []


def _value_of(condition, key: str):
    """One published ``LoadValue`` of ``condition`` by key, or ``None``."""
    return next((v for v in getattr(condition, "loads", ()) if v.key == key), None)


def _tail_case_id(condition) -> str:
    """The case identity a tail row prints: the stamped id, else the V-n case."""
    ref = getattr(condition, "case_ref", None)
    return getattr(ref, "case_id", "") or str(getattr(condition, "case", "") or "--")


# --- 5.1 / 6.1 -- the surface the loads were run on ------------------------- #
def _tail_lra_planform_figure(project: Project, component: str,
                              results: Sequence[TailSpanResult],
                              system: UnitSystem) -> Figure:
    """The tail planform with its control surface and its loads reference axis.

    Section 3.1's figure for the wing, one surface over: the outline a reader
    recognises, with the axis every distributed load in the section is stated
    about drawn through the stations it is evaluated at. Section 2.1 draws the
    same planform without the axis -- that figure answers "what shape is it",
    this one answers "where are the loads".
    """
    from .planform_tex import LRA_STYLE, OUTLINE_STYLE, REGION_STYLES

    names = _TAIL_SURFACES[component]
    key = f"planform_{component}_lra"
    title = f"{names['surface'].capitalize()} loads reference axis"
    surface = project.geometry.by_name(component) if project.geometry else None
    if surface is None:
        return Figure(key=key, title=title, absent_reason=(
            f"the project defines no {names['surface']} planform, so there is "
            "no surface to draw an axis on."))
    if not results:
        return Figure(key=key, title=title, absent_reason=(
            f"the {names['surface']} spanwise loads were not produced, so the "
            "axis they are stated about cannot be drawn."))
    scale, length_units = _length_channel(system)
    frame = "butt" if component == "htail" else "water"
    mirror = bool(surface.symmetric) and frame == "butt"
    # The provenance word from the one owner (#235), never typed in place.
    word = _PROVENANCE_WORD[_planform_assumed(project, component)]
    try:
        series = _region_series(project, component, OUTLINE_STYLE,
                                names["surface"].capitalize(), mirror, frame, scale)
        control = _CONTROL_OF[component]
        if project.geometry is not None and project.geometry.by_name(control):
            series += _region_series(project, control, REGION_STYLES[0],
                                     names["control"].capitalize(), mirror,
                                     frame, scale)
    except ValueError as problem:
        return Figure(key=key, title=title, absent_reason=(
            f"the {names['surface']} planform cannot be drawn as {word} -- "
            f"{problem}"))
    stations = list(getattr(results[0], "stations", ()))
    # The in-plane pair of the resolved airplane point: a butt-line frame plots
    # (X, Y) and a waterline frame (X, Z). Taking the *station's* own second
    # coordinate instead is what drew the fin's axis flat along its root.
    airplane = [_station_point(st, component) for st in stations]
    points = [_oriented(frame, x * scale,
                        (y if frame == "butt" else z) * scale)
              for x, y, z in airplane]
    axis = getattr(results[0], "torsion_axis", "") or "loads reference axis"
    series.append(Series(f"Loads reference axis ({axis})",
                         [x for x, _y in points], [y for _x, y in points],
                         LRA_STYLE))
    x_label, y_label = _PLANFORM_AXES[frame]
    return Figure(
        key=key, title=title,
        data=PlotData(f"{x_label} ({length_units})",
                      f"{y_label} ({length_units})", series,
                      [("", x, y) for x, y in points],
                      points_label="Load stations", to_scale=True),
        caption=(f"The {names['surface']} and its {names['control']} as "
                 f"{word}, with the loads reference axis of this analysis "
                 f"({axis}) drawn through the load stations every distributed "
                 f"load in this section is stated at. The marked points are "
                 f"those stations. Nothing in this figure is a load."))


#: The movable surface each tail component carries, for the planform figure.
_CONTROL_OF = {"htail": "elevator", "vtail": "rudder"}


def _station_point(station, component: str) -> Tuple[float, float, float]:
    """One tail station as an airplane ``(x, y, z)`` point.

    Through :func:`sloads.export.coordinates.tail_station_to_airplane`, the
    owner the exported deck and Appendices D and E already use -- never off
    ``station.y``/``station.z``, which are **not** airplane axes on a fin.

    ``WingStationLoad`` calls its coordinates airplane axes and for the
    horizontal tail they are, which is why reading them directly worked in
    section 5 and was wrong in section 6: on the vertical tail ``y`` is the
    span coordinate in the surface's own plane and ``z`` is the root offset the
    span is measured from. Read at face value, the fin's loads reference axis
    drew as a flat line along its root waterline (owner, 2026-09-07) and its
    station table labelled the height above the root a butt line. One owner
    rather than a second convention here is what makes the figure, the table
    and the deck agree by construction.
    """
    from ..export.coordinates import tail_station_to_airplane

    return tail_station_to_airplane(station.x, station.y, component, station.z)


def _htail_waterline_sentence(project: Project, system: UnitSystem) -> str:
    """The provenance of the waterline every h-tail station prints (#236).

    Asked of the owner (``tail_geometry.h_tail_waterline``) -- the same
    resolution ``tail_span`` placed the stations with -- so the sentence cannot
    claim a placement the analysis did not make. The wing-root branch is the one
    the 2026-09-08 review filed (R12): the placeholder printed as an airplane
    coordinate with no statement, placing the GA-6's tail 32.5 in low for any
    reader importing the points.
    """
    from ..tail_geometry import h_tail_waterline

    resolved = h_tail_waterline(project)
    u = Units(system)
    z = u.plain(resolved.z, "length")
    length = u.label("length")
    if resolved.basis == "entered":
        return (f" The waterline every station sits on, {z} {length}, is "
                "entered geometry: the wing-root reference plane plus the "
                "entered h-tail offset (h_tail_z).")
    if resolved.basis == "fin-tip":
        sentence = (f" The waterline every station sits on, {z} {length}, is "
                    "the fin tip the horizontal surface is mounted on, from "
                    "the same owner that places the fin.")
        if "NOT USED" in resolved.note.template:
            sentence += (" The entered h-tail offset (h_tail_z) disagrees "
                         "with the fin tip and is NOT USED (D-54.4).")
        return sentence
    if resolved.basis == "mid-fin":
        return (f" The waterline every station sits on, {z} {length}, is "
                "ASSUMED as the mid-fin point a defaulted cruciform is drawn "
                "at. Enter h_tail_z to state it.")
    if resolved.basis == "mass-item":
        return (f" The waterline every station sits on, {z} {length}, is "
                "ASSUMED as the weight-weighted height of the h-tail mass "
                "items -- an entered statement of where the surface's mass "
                "sits, not a surface definition. Enter h_tail_z to state it.")
    return (f" The waterline printed for every station, {z} {length}, is "
            "ASSUMED: it is the wing-root reference plane the analysis "
            "carries, not the surface's true waterline, because no h-tail "
            "offset (h_tail_z) is entered. No load in this document depends "
            "on it -- the surface loads normal to its own plane, so this "
            "coordinate places the points, not the forces on them.")


def _tail_lra_station_table(results: Sequence[TailSpanResult], component: str,
                            system: UnitSystem, *, project: Project,
                            withheld: bool = False) -> Optional[Table]:
    """The tail's loads reference axis, station by station.

    Printed even where OR-133 withholds the loads applied at these stations
    (owner, 2026-09-07). These are entered geometry resolved through a planform
    -- the same numbers Section 2's three-view is drawn from -- and withholding
    verifiable geometry to document a *load* limitation would cost the reader
    something real while documenting nothing. ``withheld`` puts the reason in
    the table's own note, so a station list above a withheld subsection cannot
    read as loads that merely failed to compute.
    """
    if not results:
        return None
    stations = list(getattr(results[0], "stations", ()))
    if not stations:
        return None
    names = _TAIL_SURFACES[component]
    u = Units(system)
    length = u.label("length")
    rows = []
    for index, station in enumerate(stations, start=1):
        x, y, z = _station_point(station, component)
        rows.append([str(index), u.plain(x, "length"), u.plain(y, "length"),
                     u.plain(z, "length")])
    axis = getattr(results[0], "torsion_axis", "") or "loads reference axis"
    return Table(
        title=f"Loads reference axis by station ({axis})",
        columns=["Station", f"Station X ({length})", f"Butt line Y ({length})",
                 f"Waterline Z ({length})"],
        rows=rows, small=True,
        note=("The load stations the distributed air load and the surface's own "
              "inertia are evaluated at, tip to tip. These are geometry: "
              "nothing here is a load, nothing is scaled and nothing carries a "
              f"safety factor. The point is in airplane axes, so the "
              f"{names['span_axis']} is the coordinate that runs with the span "
              f"and the other two are fixed by where the surface is mounted."
              + (_htail_waterline_sentence(project, system)
                 if component == "htail" else "")
              + (" The loads applied at these stations are withheld for this "
                 "airplane's tail arrangement, and the reason is stated in "
                 "full with this section's spanwise loads. The stations "
                 "themselves are unaffected by that restriction: they are "
                 "where the loads act, not what the loads are."
                 if withheld else "")))


def _tail_inputs(project: Project, component: str, *, system: UnitSystem,
                 plan: Sequence[SectionPlan]) -> Section:
    """5.1 / 6.1 -- the surface data the load cases were run from."""
    names = _TAIL_SURFACES[component]
    results = _tail_spanwise(project, component)
    figure = _tail_lra_planform_figure(project, component, results, system)
    withheld = _vtail_withheld(project, component)
    tables = [t for t in (_tail_constants_table(project, component),
                          _tail_lra_station_table(results, component, system,
                                                  project=project,
                                                  withheld=withheld))
              if t is not None]
    body = [
        f"This subsection states the {names['surface']} data the load cases of "
        f"this section were run from: the surface and its {names['control']}, "
        f"the axis the distributed loads are stated about, and the aerodynamic "
        f"constants inside every load below. The planform's own dimensions are "
        f"stated in " + section_ref(plan, "configuration_layout") + " and are "
        "not repeated here.",
        f"The loads reference axis is the beam the {names['surface']}'s "
        f"distributed loads are applied to and its torsion is stated about. It "
        f"is a structural axis, not an aerodynamic one: the chordwise pressures "
        f"later in this section are stated about the surface's own chord, and "
        f"the two are related by geometry rather than by a further analysis.",
    ]
    return Section("", body=body, figures=[figure], tables=tables)


# --- 5.2 / 6.2 -- the conditions and how they were chosen ------------------- #
#: What each section says its method searched, in the section's own terms
#: (OR-131): the categories differ, so neither section may borrow the other's.
_TAIL_METHOD = {
    "htail": (
        "The horizontal tail's design conditions are the largest up and down "
        "balancing loads of 14 CFR 23.421, the unchecked and checked manoeuvre "
        "loads of 23.423(a) and 23.423(b), the positive and negative gust loads "
        "of 23.425(a)(1), and the unsymmetrical load of 23.427(a) taken over "
        "them."),
    "vtail": (
        "The vertical tail's design conditions are the sudden full rudder "
        "deflection of 14 CFR 23.441(a)(1), the yaw to a 19.5 degree sideslip "
        "with the rudder held of 23.441(a)(2), the 15 degree yaw with the "
        "rudder neutral of 23.441(a)(3), and the lateral gust at the design "
        "cruising speed of 23.443(c)."),
}


def _tail_conditions_section(project: Project, component: str, *,
                             system: UnitSystem,
                             plan: Sequence[SectionPlan]) -> Section:  # noqa: ARG001
    """5.1 / 6.1 -- the design conditions and the search that produced them."""
    names = _TAIL_SURFACES[component]
    conditions = _tail_critical(project, component)
    body = [
        _TAIL_METHOD[component],
        "The candidate set for every one of them is the entire balanced "
        "flight envelope -- one balanced point per condition, loading and "
        "altitude -- filtered only by the flight condition each requirement "
        "names, from which the governing point is the extreme of that "
        "requirement's own measure. The requirement of 23.333(b) that each "
        "combination of airspeed and load factor be investigated is discharged "
        "by balancing the whole matrix; the selection below is the reduction of "
        "that matrix to design conditions, not a sample of it.",
        "Every condition carries its load resolved into two parts: an "
        "angle-of-attack load acting at the quarter chord of the mean "
        "aerodynamic chord, and a camber load acting at the half chord. Their "
        "sum is the total load on the surface. The split is not presentational "
        "-- it is what the chordwise distribution is built from, and it is the "
        "reason the same total can produce different pressures on the surface "
        "in two different conditions.",
    ]
    if component == "htail":
        body.append(
            "The unsymmetrical condition of 23.427(a) is a redistribution of "
            "the largest of the conditions above, not an eleventh search: the "
            "governing magnitude is applied to one side and a stated percentage "
            "of it to the other. This analysis includes the unchecked manoeuvre "
            "conditions among the candidates it is taken over. The worked "
            "example in the reference does not, and reports a smaller load in "
            "consequence; the program listing the reference itself prints "
            "does, and 23.427(a) applies to the loads prescribed in 23.421 "
            "through 23.425, which spans the 23.423 unchecked case. The listing "
            "and the regulation govern here, the difference is a registered "
            "deviation from the printed example, and the methods statement "
            "accompanying this analysis declares it.")
    # OR-131, both halves: the flaps-extended gust of 23.425(a)(2) is a
    # *horizontal* tail requirement, and stating it under the vertical tail --
    # which 23.441 and 23.443 give no flapped counterpart -- would have section
    # 6 borrowing section 5's method to describe an absence that is not its own.
    absences = []
    if component == "htail":
        extended = any(family_label(getattr(c, "label", "")) in EXTENDED_HTAIL_CONDITIONS
                       for c in conditions)
        absences.append(
            "The conditions are selected with the flaps retracted and, for the "
            "balancing loads of 23.421 and the gust of 23.425(a)(2), with the flaps "
            "in the landing position; the manoeuvres of 23.423 are taken with the "
            "flaps retracted only." if extended else
            "This analysis selects its conditions with the flaps retracted. The "
            "flaps-extended gust conditions of 23.425(a)(2) are computed where a "
            "flapped envelope is present and are absent here rather than assumed "
            "to be non-critical.")
    if component == "htail":
        # The pointer, not the statement: OR-133 puts the statement in full with
        # the loads it withholds, and a reader who starts at the horizontal tail
        # must not meet the restriction for the first time two sections later.
        absences.append(_NON_CONVENTIONAL_POINTER)
    body.extend(absences)
    if not conditions:
        return Section("", absent_reason=(
            f"no {names['surface']} design conditions were produced for this "
            "project, so there is nothing to state a method for."))
    substitutes = _substitute_table(project, component, system)
    return Section("", body=body, tables=[
        _tail_category_table(conditions,
                             short=_vtail_withheld(project, component)),
        *([substitutes] if substitutes is not None else [])])


def _tail_category_table(conditions: Sequence[CriticalCondition], *,
                         short: bool = False) -> Table:
    """The register: one row per condition, with the requirement it answers.

    ``short`` is OR-133a: on a non-conventional tail this set omits a condition,
    and a four-row table that looks complete reads as a measured completeness
    (OR-61's argument, one deliverable over). The note names the missing case.
    """
    return Table(
        title="Design conditions analysed",
        columns=["Case", "Condition", "14 CFR", "SF"],
        rows=[[_tail_case_id(c), getattr(c, "label", ""),
               stated_paragraph(c) or "--",
               format_value(_required_sf(c))] for c in conditions],
        note=("One governing case per requirement"
              + (", and a substitute for each whose loading the itemized weights "
                 "cannot produce" if any(is_substitute(getattr(c, "label", ""))
                                         for c in conditions) else "")
              + ", identified by the case "
              "reference every table in this section keys on. The safety factor "
              "is the one 14 CFR 23.303 prescribes for that requirement; it is "
              "stated here and with every load, and applied nowhere."
              + (_MISSING_CONDITION_NOTE if short else "")))


# --- 5.2 / 6.2 -- the critical-case summary --------------------------------- #
def _tail_summary_table(project: Project, component: str,
                        system: UnitSystem) -> Optional[Table]:
    """5.2 / 6.2 -- one row per design condition, read across.

    The split and the control-surface load are taken from the condition's own
    published values, so this table states what the analysis produced and
    computes nothing. ``LT25``/``LT50`` come from the condition's fields rather
    than from a load key, because the label those keys carry differs by
    condition family -- balancing calls the camber term an elevator load and the
    manoeuvre families call it a deflection increment -- while the field is one
    quantity with one meaning across all of them (M4-9: the key is the machine
    identity, the label is display text).
    """
    conditions = _tail_critical(project, component)
    if not conditions:
        return None
    names = _TAIL_SURFACES[component]
    u = Units(system)
    force = u.ult_label("force")
    columns = ["Case", f"Total load ({force})",
               f"AoA load, quarter chord ({force})",
               f"Camber load, half chord ({force})",
               f"{names['control_load_label']} ({force})",
               "Sides RH / LH", "SF"]
    rows = []
    borrowed: List[str] = []
    for condition in conditions:
        sf = _required_sf(condition)
        total = _value_of(condition, "total_tail_load") \
            or _value_of(condition, "total_tail_load_cp_25_pct")
        control = _value_of(condition, names["control_load_key"])
        source = _split_source(condition, conditions, total)
        # #529 item 26: the unsymmetrical case carries its governing symmetric
        # case's LT25/LT50 (select.py, the chordwise shape it is distributed
        # with), so its two columns sum to that case's total, not to its own.
        # Said in the two cells, the case named; the Case cell stays the id
        # every case-keyed table of the section joins on.
        of = f" (of {source})" if source is not None else ""
        if source is not None:
            borrowed.append(f"{_tail_case_id(condition)} takes {source}'s")
        rh, lh = _value_of(condition, "rh_side_load"), _value_of(condition, "lh_side_load")
        sides = "--"
        if rh is not None and lh is not None:
            # OR-135: the split is printed in the row that carries the load, and
            # never in a table of its own. Alone, a control-surface load on an
            # unsymmetrical case reads as one surface's load, when the case's
            # whole content is that the two sides differ.
            sides = f"{u.load(rh.value, 'force', sf)} / {u.load(lh.value, 'force', sf)}"
        rows.append([
            _tail_case_id(condition),
            u.load(total.value, "force", sf) if total is not None else "--",
            u.load(getattr(condition, "lt25", None), "force", sf) + of
            if getattr(condition, "lt25", None) is not None else "--",
            u.load(getattr(condition, "lt50", None), "force", sf) + of
            if getattr(condition, "lt50", None) is not None else "--",
            u.load(control.value, "force", sf) if control is not None else "--",
            sides, format_value(sf)])
    return Table(
        title=f"Critical {names['surface']} loads (LIMIT)",
        columns=columns, rows=rows,
        note=("Every load is LIMIT and states the safety factor 14 CFR 23.303 "
              "prescribes for its condition; nothing in this table has been "
              "multiplied by it. "
              + _split_sentence(borrowed)
              + f" The {names['control']} load is the part of the total "
              f"the {names['control']} itself carries -- the camber share aft of "
              f"the hinge line plus its share of the angle-of-attack load -- and "
              f"is what the {names['control']} and its system are sized to, not "
              f"the surface total beside it."
              + (_MISSING_CONDITION_NOTE
                 if _vtail_withheld(project, component) else "")))


def _split_source(condition, conditions, total) -> Optional[str]:
    """The case whose angle-of-attack and camber loads a row carries, when they
    are not a split of the row's own total (#529 item 26).

    The unsymmetrical case (23.427(a)) is distributed with the chordwise shape
    of its governing symmetric case and publishes that case's ``lt25``/``lt50``
    unscaled (:func:`sloads.modules.select`'s unsymmetrical builder); the
    source is the other condition at the same V-n case with the same pair.
    ``None`` for a row whose two loads sum to its total.
    """
    lt25, lt50 = getattr(condition, "lt25", None), getattr(condition, "lt50", None)
    if total is None or lt25 is None or lt50 is None:
        return None
    if math.isclose(lt25 + lt50, total.value, rel_tol=1e-6, abs_tol=1e-6):
        return None
    for other in conditions:
        if other is condition or getattr(other, "case", None) != condition.case:
            continue
        if other.lt25 == lt25 and other.lt50 == lt50:
            return _tail_case_id(other)
    return "its governing symmetric case"


def _split_sentence(borrowed: Sequence[str]) -> str:
    """The note's sentence on the split columns (#529 item 26)."""
    if not borrowed:
        return "The angle-of-attack and camber loads sum to the total."
    return ("The angle-of-attack and camber loads sum to the total, except where "
            "they name another case ('of'), on an unsymmetrical case: it is "
            "distributed with "
            "the chordwise shape of its governing symmetric case, so its two "
            "columns are that case's and sum to that case's total, not to its "
            "own (" + "; ".join(f"{b} split" for b in borrowed) + ").")


def _tail_state_table(project: Project, component: str,
                      system: UnitSystem) -> Optional[Table]:
    """The aerodynamic state each condition was computed at (note 35 AS-2).

    Beside the loads rather than inside them: an angle and a dynamic pressure
    are not loads, carry no safety factor and must not be scaled or marked, so
    putting them in the load table above would mean a table whose columns obey
    two different rules (CONVENTIONS section 3).
    """
    conditions = _tail_critical(project, component)
    if not conditions:
        return None
    names = _TAIL_SURFACES[component]
    angle = "deg"
    basis = _inertia_basis(project, component)
    q_scale, q_units = _scalar_channel("lb/ft^2", system)
    i_scale, i_units = _scalar_channel("slug-ft^2", system)
    rows = []
    for condition in conditions:
        extra = _value_of(condition, "pitch_inertia_iyy") \
            or _value_of(condition, "yaw_inertia_izz")
        rows.append([
            _tail_case_id(condition),
            _fmt_angle(getattr(condition, "alpha_tail_deg", None)),
            _fmt_angle(getattr(condition, "delta_deg", None)),
            _fmt_angle(getattr(condition, "beta_deg", None)),
            _scalar_cell(getattr(condition, "q_psf", None), q_scale, "lb/ft^2"),
            _scalar_cell(extra.value if extra is not None else None, i_scale, "slug-ft^2"),
        ])
    return Table(
        title="Aerodynamic state of each condition",
        columns=["Case", f"Surface angle of attack ({angle})",
                 f"{names['control'].capitalize()} deflection ({angle})",
                 f"Sideslip ({angle})",
                 f"Dynamic pressure ({q_units})", f"Inertia ({i_units})"],
        rows=rows,
        note=(basis +
              "The state each load was computed at, published by the condition "
              "itself rather than reconstructed here. An empty cell is a "
              "quantity the method does not define for that condition -- a "
              "symmetric pitch-plane condition has no sideslip, the checked "
              "manoeuvre increment is a pitching-acceleration inertia term with "
              "no deflection of its own, and the lateral gust requirement is "
              "linear in airspeed and so has no dynamic-pressure term. None of "
              "these is a load: none is scaled and none carries a factor."
              + _feasibility_note(conditions)))


def _inertia_basis(project: Project, component: str) -> str:
    """Where the inertia in the state table came from (OR-135, design note 86 D-86.9),
    for the vertical tail's yaw inertia and the horizontal tail's pitch inertia.

    Provenance in the same visual field as the value (OR-97). On the distributed
    basis the sentence is general and the case that took the rod estimate is named;
    on the rod basis the sentence is the original program's.
    """
    from ..airplane_inertia import is_distributed, rod_fallbacks

    if is_distributed(project):
        axis, load = (("yaw", "lateral gust load of 14 CFR 23.443(c)") if component == "vtail"
                      else ("pitch", "checked-manoeuvre increment of 14 CFR 23.423(b)"))
        try:
            rods = [r.case for r in rod_fallbacks(project)]
        # refusal: SELECT refuses the same input and the section states it
        except (MissingInputError, ValueError):
            rods = []
        return (f"The {axis} inertia is that of the payload case the condition is assessed "
                "at, from the distributed mass model the balanced cases use (design note "
                f"86); the {load} varies with it. "
                + (f"The loading of {', '.join(rods)} cannot be derived from the weight "
                   "items, so a condition at it uses the original program's rod "
                   "estimate instead. " if rods else ""))
    if component != "vtail":
        # The horizontal tail's checked pair reads SELECT's own pitch inertia,
        # which is the rod estimate in every case (``select.py``, ``iyy``) and
        # never the weight data base's IYY. An earlier comment here said the
        # reverse and suppressed the statement; on the GA6 the two differ by
        # about a factor of two (#240 R21).
        return (
            "The pitch inertia beside the checked manoeuvres is SELECT's own "
            "estimate, made the same way in every case: the airplane taken as a "
            "uniform rod of its fuselage length at that case's weight, times "
            "0.44. It is not the IYY the weight data base computes from the "
            "entered items under Weight and Mass Properties, and it can differ "
            "from it by a factor "
            "of two; the checked-manoeuvre increment of 14 CFR 23.423(b) is in "
            "proportion to it. ")
    vtail = getattr(project, "vtail_loads", None)
    entered = float(getattr(vtail, "izz_slugft2", 0.0) or 0.0) > 0.0
    if entered:
        return ("The yaw inertia is the value entered for this airplane. ")
    return (
        "The yaw inertia was not entered for this airplane and is estimated "
        "from the airplane's weight and length on a uniform-rod idealisation. "
        "That estimate has been measured 49 per cent above a database value on "
        "a comparable airplane, and the lateral gust load of 14 CFR 23.443(c) "
        "varies with it, so the condition below is stated on an estimate and "
        "not on a measurement. Entering the yaw inertia replaces it. ")


def _fmt_angle(value) -> str:
    """An angle cell: the value, or empty where the method defines none."""
    return "--" if value is None else format_value(value, "deg")


def _tail_summary(project: Project, component: str, *,
                  system: UnitSystem,
                  plan: Sequence[SectionPlan]) -> Section:  # noqa: ARG001
    """5.2 / 6.2 -- the critical loads, with the state that produced them."""
    names = _TAIL_SURFACES[component]
    table = _tail_summary_table(project, component, system)
    if table is None:
        return Section("", absent_reason=(
            f"no {names['surface']} design conditions were produced, so there "
            "are no critical loads to summarise."))
    state = _tail_state_table(project, component, system)
    # The state ahead of the loads (owner, 2026-09-07): a reader checks what the
    # airplane was doing before reading what that did to the surface, and the
    # loads table is the one they stop at.
    tables = ([state] if state is not None else []) + [table]
    return Section("", body=[
        f"The design loads for the {names['surface']}, one row per condition. "
        f"These are the loads the {names['surface']} and its supporting "
        f"structure are sized to; the distributions in the subsections that "
        f"follow spread exactly these totals over the surface and introduce no "
        f"load of their own.",
    ], tables=tables)


def _scalar_channel(units: str, system: UnitSystem) -> Tuple[float, str]:
    """``(scale, units)`` taking one entered Imperial scalar into ``system``.

    :func:`_length_channel` generalised to any unit string, and for its reason:
    :func:`sloads.units.convert_results` is the single conversion owner, and a
    constant multiplied in here would be the drift the units history is the
    cautionary precedent for. Used for the quantities that are neither loads nor
    lengths -- a dynamic pressure in pounds per square foot, a mass moment of
    inertia in slug-feet squared -- which have no column in the deliverable unit
    set because nothing is ever sized to them.
    """
    probe = ConditionResult(title="", far_reference="",
                            values=[LoadValue("probe", 1.0, units, key="probe")])
    converted = convert_results([probe], system)[0].values[0]
    return float(converted.value), converted.units


def _scalar_cell(value, scale: float, units: str = "") -> str:
    """One converted scalar cell at the Imperial ``units``'s precision (note 65
    D-65.5), or ``--`` where the method defines none."""
    return "--" if value is None else format_value(value * scale, units)


# --- 5.3 / 6.3 -- the chordwise distribution -------------------------------- #
def _tail_chord_stations_table(results: Sequence[TailChordResult],
                               system: UnitSystem) -> Optional[Table]:
    """The five chord stations the pressure profile is defined at.

    Printed once rather than repeated per condition: the stations are a property
    of the surface's geometry -- the average chord and the hinge line -- and are
    identical in every condition. Repeating them per case would invite a reader
    to look for a difference that cannot exist.
    """
    if not results:
        return None
    scale, length = _length_channel(system)
    stations = list(getattr(results[0], "stations", ()))
    if not stations:
        return None
    meanings = ["Leading edge", "Quarter chord", "Trailing edge",
                "Hinge line", "Chord less the hinge-line station"]
    rows = [[f"X{i}", meaning, format_value(station.x * scale, "in")]
            for i, (station, meaning) in enumerate(zip(stations, meanings), start=1)]
    return Table(
        title="Chord stations of the pressure profile",
        columns=["Station", "Location", f"Distance aft of the leading edge ({length})"],
        rows=rows,
        note=("The profile is defined on the surface's average chord, which is "
              "its area divided by its span. The stations are geometry and are "
              "the same in every condition; only the pressures at them change."))


def _tail_pressure_table(results: Sequence[TailChordResult],
                         system: UnitSystem) -> Optional[Table]:
    """One row per condition, the net pressure at each of the five stations."""
    if not results:
        return None
    u = Units(system)
    force = u.ult_label("force")
    pressure = _scalar_channel("lb/in^2", system)
    columns = ["Case", f"AoA load ({force})", f"Camber load ({force})"] + [
        f"psi(X{i}) ({pressure[1]})" for i in range(1, 6)] + ["SF"]
    rows = []
    for result in results:
        sf = case_sf(result)
        row = [_tail_case_id(result),
               u.load(getattr(result, "lt25", None), "force", sf),
               u.load(getattr(result, "lt50", None), "force", sf)]
        row += [_scalar_cell(s.psi, pressure[0], "lb/in^2")
                for s in getattr(result, "stations", ())]
        row.append(format_value(sf))
        rows.append(row)
    return Table(
        title="Net chordwise pressure (LIMIT)", columns=columns, rows=rows,
        note=("The net pressure at each chord station: the sum of an additive "
              "distribution carrying the angle-of-attack load -- four times the "
              "average pressure at the leading edge, the average at the quarter "
              "chord, zero at the trailing edge -- and a camber distribution "
              "carrying the camber load, constant from the hinge line aft. "
              "Every pressure is LIMIT and states the factor its condition does "
              "not apply."))


def _tail_chord_figure(results: Sequence[TailChordResult], component: str,
                       system: UnitSystem) -> Figure:
    """The pressure profile, every condition on one axes."""
    names = _TAIL_SURFACES[component]
    key = f"chordwise_{component}"
    title = f"{names['surface'].capitalize()} chordwise pressure"
    if not results:
        return Figure(key=key, title=f"{title} (LIMIT)", absent_reason=(
            f"the {names['surface']} chordwise distributions were not produced "
            "for this project."))
    scale, length = _length_channel(system)
    p_scale, p_units = _scalar_channel("lb/in^2", system)
    series = []
    for result, style in zip(results, _CASE_STYLES * 4):
        stations = sorted(getattr(result, "stations", ()), key=lambda s: s.x)
        if not stations:
            continue
        series.append(Series(str(getattr(result, "case", "")),
                             [s.x * scale for s in stations],
                             [s.psi * p_scale for s in stations], style))
    if not series:
        return Figure(key=key, title=f"{title} (LIMIT)", absent_reason=(
            f"the {names['surface']} distributions carry no chord stations to plot."))
    return Figure(
        key=key, title=f"{title} (LIMIT)",
        data=PlotData(f"Distance aft of the leading edge ({length})",
                      f"Net pressure ({p_units})", series),
        caption=(f"Net pressure along the {names['surface']}'s average chord, "
                 "every design condition on one axes. The profiles cross zero "
                 "where the angle-of-attack and camber contributions cancel, "
                 "which is why a condition with a large total load can carry "
                 "little pressure over part of the chord. All values are LIMIT."))


def _tail_constants_table(project: Project, component: str) -> Optional[Table]:
    """AHT, or AVT and the rudder effectiveness -- once per section (AS-5)."""
    from ..modules.taildist import component_constants

    try:
        constants = component_constants(project, component)
    # refusal: no surface constants; the table is omitted
    except (ValueError, TypeError, ZeroDivisionError):
        constants = None
    if constants is None or not constants.values:
        return None
    return Table(
        title="Aerodynamic constants of the surface",
        columns=["Quantity", "Value", "Units"],
        rows=[[v.label, format_value(v.value, v.units), v.units] for v in constants.values],
        note=("Reference constants, not loads: they carry no safety factor and "
              "nothing here is sized to them. Printed once because they are the "
              "same constants inside every condition above -- read from the "
              "owner the loads themselves were computed with, so the printed "
              "intermediate is arithmetically the one used."))


def _tail_chordwise_section(project: Project, component: str, *,
                            system: UnitSystem,
                            plan: Sequence[SectionPlan]) -> Section:  # noqa: ARG001
    """5.3 / 6.3 -- the chordwise pressure distribution."""
    names = _TAIL_SURFACES[component]
    results = _tail_chordwise(project, component)
    if not results:
        from ..modules.taildist import build_tail_chordwise
        return Section("", absent_reason=_absence(
            f"the {names['surface']} chordwise distributions were not produced "
            "for this project: no design condition carries the load split they "
            "are built from, or the surface's chordwise geometry is not entered.",
            _refusal(lambda: build_tail_chordwise(project), _TAIL_REFUSALS)))
    tables = [t for t in (_tail_chord_stations_table(results, system),
                          _tail_pressure_table(results, system)) if t is not None]
    return Section("", body=[
        f"Each design condition's total load is spread along the "
        f"{names['surface']}'s chord as a net pressure. The distribution is the "
        f"sum of two shapes: an additive shape carrying the angle-of-attack "
        f"load, largest at the leading edge and zero at the trailing edge, and "
        f"a camber shape carrying the {names['control']} load, constant from "
        f"the hinge line aft. These replace the generalised profiles of the "
        f"regulation's own appendix with distributions computed for this "
        f"surface and this condition.",
        "The distribution conserves the total: integrating the pressure over "
        "the surface returns the condition's total load, so nothing in this "
        "subsection adds load to or removes load from the summary above.",
    ], tables=tables, figures=[_tail_chord_figure(results, component, system)])


# --- 5.4 / 6.4 -- the spanwise loads ---------------------------------------- #
#: The one sentence Section 5 carries about the limitation Section 6 owns
#: (OR-133): stated where the loads are withheld, pointed at from here.
_NON_CONVENTIONAL_POINTER = (
    "This analysis treats the empennage as a conventional tail, with the "
    "horizontal and the vertical surface each carried by the fuselage and each "
    "loaded independently, and as a T-tail, with the horizontal surface carried "
    "by the fin. For any other arrangement the vertical tail also carries the "
    "horizontal tail, and this analysis models that path in part at most; the "
    "limitation is stated in full with the vertical tail's loads, and it does "
    "not affect anything in this section. On a T-tail the rolling moment the "
    "fin's side load induces on this surface is carried by the fin and is not "
    "in the loads of this section; the vertical tail's section states how near "
    "it comes to sizing this surface.")

#: What the reader is told a non-conventional layout is, in the report's words.
#:
#: Read off :class:`sloads.models.TailType` rather than spelled out per value:
#: a fifth arrangement added to the enum must not silently acquire the wording
#: of a fourth.
_LAYOUT_NAMES = {
    "t_tail": "a T-tail, with the horizontal tail mounted on top of the fin",
    "v_tail": "a V-tail, whose two surfaces are neither horizontal nor vertical",
    "cruciform": "a cruciform tail, with the horizontal tail mounted part-way "
                 "up the fin",
}


def _layout_phrase(project: Project) -> str:
    """"a T-tail, with ..." -- the arrangement this project declares."""
    from ..tail_geometry import tail_layout

    layout = tail_layout(project)
    value = getattr(layout, "value", "") if layout is not None else ""
    return _LAYOUT_NAMES.get(value, f"a {value.replace('_', ' ')} tail" if value
                             else "an arrangement other than a conventional tail")


def _vtail_withheld(project: Project, component: str) -> bool:
    """Whether OR-133 withholds this component's spanwise loads.

    The vertical tail only, and only on a layout whose fin load path the
    analysis does not carry. The horizontal tail's loads are unaffected in every
    arrangement -- OR-133 says so in its own words, and G-OR-87 asserts it by
    diffing the two builds.

    **A T-tail is no longer withheld** (design note 51 D-51.11, #328). The
    withholding rested on two omissions: the 23.427(a) case never reacted
    through the fin, and the sideslip-induced rolling moment of 27-73 % of the
    fin's root bending. On a T-tail the fin now carries both (``HTAIL UNSYM``
    and the AC 23-9 moment at the tip), so the statement would describe an
    omission the code no longer has. A V-tail or cruciform carries neither, and
    keeps it.
    """
    from ..tail_geometry import is_conventional_tail, is_t_tail

    return (component == "vtail" and not is_conventional_tail(project)
            and not is_t_tail(project))


def _ttail_htail_paragraphs(project: Project, results: Sequence["TailSpanResult"],
                            system: UnitSystem) -> List[str]:
    """What a T-tail's horizontal tail carries for the fin (note 51 D-51.12).

    One condition per fin condition carrying the AC 23-9 induced rolling
    moment, read from the h-tail results themselves (their notes and stations),
    so the document states what the applied table and the deck carry.
    """
    from ..modules.tail_span import INDUCED_ROLL_LABEL, htail_root_bending
    from ..safety_factors import ultimate_basis
    from ..tail_geometry import is_t_tail

    induced = [r for r in results if r.case.startswith(INDUCED_ROLL_LABEL)]
    if not is_t_tail(project) or not induced:
        return []
    u = Units(system)
    governing = extreme(results, lambda r: ultimate_basis(htail_root_bending(r),
                                                          r.safety_factor))
    label = u.ult_label("moment", is_ultimate(governing))
    return [
        "This airplane is a T-tail, so the rolling moment the fin's side load "
        "induces on the horizontal tail (FAA AC 23-9 paragraph 5a) is carried "
        "by the horizontal tail as well as by the fin (14 CFR 23.427(c)). Each "
        f"fin condition that carries it has a condition here, {INDUCED_ROLL_LABEL} "
        "followed by the fin condition's name, with the fin condition's own "
        "safety factor: the horizontal tail's balancing load at that fin "
        "condition's flight state, its own inertia, and the moment spread in "
        "proportion to the local chord at the quarter chord, upward on one side "
        "and downward on the other, so that it adds no lift and each root "
        f"carries half of it ({len(induced)} conditions; design note 51 D-51.12).",
        f"The governing per-side root bending of the horizontal tail, compared "
        f"on one safety-factor basis, is {governing.case}: "
        f"{u.load(htail_root_bending(governing), 'moment', governing.safety_factor)} "
        f"{label}.",
    ]


def _ttail_vtail_paragraphs(project: Project, results: Sequence["TailSpanResult"],
                          system: UnitSystem) -> List[str]:
    """What a T-tail's fin carries from the surface above it (note 51 §9).

    Read from each fin result's own transfer record, so the document states the
    numbers the applied table and the deck carry, and nothing re-derived.
    """
    from ..constants import AC23_9_MACH_WARN
    from ..modules.tail_span import (
        HTAIL_UNSYM_LABEL,
        INDUCED_ROLL_LABEL,
        vtail_root_roll_with_tip,
    )
    from ..tail_geometry import is_t_tail

    if not is_t_tail(project):
        return []
    u = Units(system)
    rows = []
    over_mach = []
    dihedral = 0.0
    for r in results:
        t = r.tip_transfer
        if t is None:
            continue
        label = u.ult_label("moment", is_ultimate(r))
        root = f"{u.load(vtail_root_roll_with_tip(r), 'moment', r.safety_factor)} {label}"
        if t.induced is None:
            if r.case == HTAIL_UNSYM_LABEL:
                rows.append(f"{r.case}: the horizontal tail's net rolling moment "
                            f"{u.load(t.mxx, 'moment', r.safety_factor)} {label} at "
                            f"the fin tip; fin root rolling moment {root}")
            continue
        i = t.induced
        dihedral = i.dihedral_deg
        if i.mach > AC23_9_MACH_WARN:
            over_mach.append(f"{r.case} (Mach {format_value(i.mach, '')})")
        rows.append(f"{r.case}: induced rolling moment "
                    f"{u.load(i.m_r, 'moment', r.safety_factor)} {label} at "
                    f"sideslip {format_value(i.beta_deg, 'deg')} deg; fin root "
                    f"rolling moment with the tip set {root}")
    if not rows:
        return []
    lead = (
        "This airplane is a T-tail, so the vertical tail is the horizontal "
        "tail's supporting structure (14 CFR 23.427(c)) and three horizontal-"
        "tail sets ride the fin tip, each at the transfer node of the applied "
        "table. In every fin condition, the horizontal tail's balancing load and "
        "its own inertia at that condition's flight state -- for an engine-out "
        "condition, the 1 g point the balanced deck assembles it on. The "
        f"unsymmetrical load of 23.427(a), reacted through the fin as the "
        f"condition {HTAIL_UNSYM_LABEL}, with no air load on the fin of its "
        "own. And in every condition that loads the fin sideways, the rolling "
        "moment the fin's side load induces on the horizontal tail, by FAA AC "
        "23-9 paragraph 5a, in the sense of the fin's own bending. The "
        "horizontal tail carries that moment too, as its own condition "
        f"{INDUCED_ROLL_LABEL} for each fin condition (design note 51 D-51.12), "
        "stated with the horizontal tail's loads. The station columns of the "
        "appendix and the root table of this subsection are the fin's own "
        "loads, without the tip set; the fin root rolling moments in the next "
        "paragraph include it, and they are what the root attachment carries. "
        "They are right-handed about the airplane x axis, where the table's "
        "Root Mxx is the beam's own bending, so the two can differ in sign for "
        "one condition.")
    limits = (
        "The AC's method is for static strength only and is not a flutter "
        "input, and it includes neither compressibility nor stabilizer "
        "dihedral. "
        + (f"Conditions above Mach {format_value(AC23_9_MACH_WARN, '')}: "
           + ", ".join(over_mach) + ". " if over_mach else "")
        + (f"Stabilizer dihedral entered: {format_value(dihedral, 'deg')} deg, "
           "which the delivered moment is not scaled for; 6 deg can raise it by "
           "50 per cent." if dihedral > 0.0 else
           "No stabilizer dihedral is entered."))
    return [lead, "; ".join(rows) + ".", limits]


def _non_conventional_statement(project: Project) -> str:
    """The lead sentence 6.5 renders in place of the loads it withholds.

    Only a V-tail or a cruciform reaches here since design note 51 D-51.11: a
    T-tail's fin carries the horizontal tail's sets and publishes its loads
    (:func:`_vtail_withheld`), so the branch that described a T-tail's partly
    modelled path went with the withholding it explained.
    """
    path = (
        "No part of that load path is modelled -- the tip transfer this "
        "suite computes belongs to a T-tail, and this arrangement is not "
        "one -- so the vertical tail's spanwise loads are withheld rather "
        "than printed.")
    return (
        f"This analysis models the empennage as a conventional tail: a "
        f"horizontal and a vertical surface each carried by the fuselage and "
        f"each loaded independently. This airplane is entered as "
        f"{_layout_phrase(project)}, and in that arrangement the vertical tail "
        f"is additionally the supporting structure of the horizontal tail in "
        f"the sense of 14 CFR 23.427(a). {path}")


#: The second path of 6.5's first paragraph on the arrangements that still
#: withhold (a V-tail, a cruciform). The T-tail's own wording (#254) went with
#: its withholding at design note 51 D-51.11.
_SECOND_PATH = (
    " Separately, the four conditions that are analysed carry no "
    "horizontal-tail set onto the fin at all: the tip transfer this suite "
    "computes belongs to a T-tail, so on this arrangement the reaction the "
    "fin takes from the surface above it is simply absent -- in precisely "
    "the cases where sideslip and rudder deflection load the horizontal "
    "surface asymmetrically.")

#: The remaining paragraphs 6.5 carries under the statement above: what the
#: omission is worth, and what the withholding does *not* reach (OR-133).
_NON_CONVENTIONAL_BODY = (
    "The second of these is quantified: the induced rolling moment reaches 27 "
    "to 73 per cent of the governing vertical-tail case's own root bending on "
    "the configurations it has been measured on. A distribution carrying an "
    "error of that size is not a conservative distribution, and it is not "
    "published under a factor of safety as though it were.",
    "What is unaffected, stated positively rather than left to inference. The "
    "vertical tail's total loads and the conditions they were selected at, "
    "earlier in this section, are the surface's own and are unchanged -- what "
    "is missing there is the additional condition named above. The chordwise "
    "pressure distribution is unchanged: it distributes this surface's own "
    "total across its own chord and is indifferent to what the fin carries "
    "above it. The horizontal tail's loads and distributions are unchanged "
    "entirely. And the loads reference axis stated earlier in this section is "
    "geometry, which this restriction does not touch: it is where the loads "
    "would be applied, and it is stated so that what is withheld is legible "
    "as a withholding rather than as a gap in the data.",
)


def _non_conventional_body() -> List[str]:
    """6.5's paragraphs on an arrangement that withholds (#254, note 51)."""
    first = (
        "Two load paths are unmodelled, and they fail differently. The "
        "horizontal tail's unsymmetrical condition of 23.427(a) is never "
        "reacted through the vertical tail, so the vertical tail's design "
        "conditions omit a case rather than understate one -- there is no row "
        "in this section that is too small; there is a row that is not there."
        f"{_SECOND_PATH}")
    return [first, *_NON_CONVENTIONAL_BODY]

#: The note OR-133a attaches to the condition register and the summary table on
#: a non-conventional layout: the set is short a case, and the case is named.
#:
#: Named rather than merely counted, because OR-133's own distinction is that
#: this is an omitted condition and not an understated one -- and because a
#: statement that names the missing case is one a reader can check and one a
#: later step can delete, where a hedge is neither.
_MISSING_CONDITION_NOTE = (
    " This airplane is not entered as a conventional tail, and on any other "
    "arrangement this set is short one condition: the horizontal tail's "
    "unsymmetrical load of 14 CFR 23.427(a), reacted through the vertical "
    "tail as the horizontal tail's supporting structure. It is not analysed "
    "and it is not tabulated below. The restriction is stated in full with "
    "this section's spanwise loads.")

#: A beam-frame torsion symbol follows its surface's **span** axis (OR-146).
#:
#: The wing and the horizontal tail span ``y``, so their torsion is ``Myy`` and
#: the letter happens to agree with the airplane axis. A fin spans ``z``. Until
#: 2026-09-07 section 6.5 printed ``Myy`` for the fin too -- 4,561 lb-in at
#: ``ga6_normal``'s fin root, under the name of a component whose body-axis
#: value is **identically zero**: a lateral load can make no moment about the
#: ``y`` axis at all. Section 3.2 maps the beam symbols onto body axes two
#: chapters earlier, so a reader carries that map into section 6, where it was
#: wrong by ninety degrees. The exported deck has called it ``mzz`` since it was
#: written (``coordinates.tail_torsion_to_airplane``).
_TAIL_TORSION_SYMBOL = {"htail": "Myy", "vtail": "Mzz"}
#: The airplane axis each surface's torsion is about, named beside the symbol so
#: the letter is never the only thing carrying the claim.
_TAIL_TORSION_AXIS_NAME = {"htail": "y", "vtail": "z"}


def _tail_span_symbols(component: str) -> Tuple[Tuple[str, str, str, str], ...]:
    """The spanwise notation of 5.5 / 6.5, in this surface's own frame."""
    torsion = _TAIL_TORSION_SYMBOL[component]
    axis = _TAIL_TORSION_AXIS_NAME[component]
    return (
        ("Fn", "Load applied at a station, normal to the surface",
         "force", "applied"),
        ("Sn", "Shear carried across a station, normal to the surface",
         "force", "cumulative"),
        ("Mxx", "Bending moment carried across a station, about the airplane "
         "x axis", "moment", "cumulative"),
        (torsion, "Torsion carried across a station, about the load reference "
         f"axis -- which runs along this surface's span, the airplane {axis} "
         "axis", "moment", "cumulative"),
    )


def _tail_span_notation_table(system: UnitSystem, component: str) -> Table:
    """5.5 / 6.5's symbol table: symbol, quantity, units, and its sense."""
    u = Units(system)
    torsion = _TAIL_TORSION_SYMBOL[component]
    return Table(
        title="Notation for the spanwise loads",
        columns=["Symbol", "Quantity", "Units", "Sense"],
        rows=[[symbol, text, u.ult_label(dim), sense]
              for symbol, text, dim, sense in _tail_span_symbols(component)],
        note=("An applied quantity is the load put on the surface at that "
              "station; a cumulative quantity is what the structure carries "
              "across it, accumulated from the tip. A column heading in this "
              "subsection or its appendix names a symbol from this table and "
              "nothing else. These are the beam's own quantities, not the "
              "body-axis vector the appendix tabulates: the torsion symbol "
              f"names the axis it is about, which is why it is {torsion} here "
              "and not the other surface's letter."))


#: The root table's note on a T-tail's fin (#517; design note 51 D-51.10).
_VTAIL_OWN_LOADS_NOTE = (
    "The shear, bending and torsion of the fin's own loads at its root, with "
    "the applied air load they accumulate from. On this T-tail they are not "
    "what the root attachment carries: the horizontal tail's loads at the fin "
    "tip are left out of these columns, so a condition with no air load on the "
    "fin of its own is a row of zeros. The fin root rolling moment with the "
    "tip set is stated for each condition in the paragraph before this table, "
    "and the applied table of the appendix and the exported deck carry the "
    "tip set. ")


def _tail_span_root_table(results: Sequence[TailSpanResult], component: str,
                          system: UnitSystem) -> Optional[Table]:
    """The root values and the control-surface loads, one row per condition.

    On a T-tail's fin the columns are the fin's own loads (design note 51
    D-51.10) and the note says so: the tip set is not in them, so they are not
    what the root attachment carries (#517).
    """
    from ..modules.tail_span import ROOT_ONLY, air_total, root_cut

    if not results:
        return None
    names = _TAIL_SURFACES[component]
    u = Units(system)
    force, moment = u.ult_label("force"), u.ult_label("moment")
    torsion = _TAIL_TORSION_SYMBOL[component]
    cuts = [root_cut(r) for r in results if getattr(r, "stations", ())]
    # A surface with two halves names the half each row is (#518): a handed
    # case states its heavier one. A one-sided surface has no such column.
    sided = any(cut.side != ROOT_ONLY for cut in cuts)
    columns = (["Case"] + (["Side"] if sided else [])
               + [f"Root Sn ({force})", f"Root Mxx ({moment})",
                  f"Root {torsion} ({moment})", f"Applied air load ({force})", "SF"])
    rows = []
    for result in results:
        sf = case_sf(result)
        stations = list(getattr(result, "stations", ()))
        if not stations:
            continue
        cut = root_cut(result)
        root = stations[cut.station]
        rows.append([
            _tail_case_id(result), *([cut.side] if sided else []),
            u.load(root.sz, "force", sf), u.load(root.mxx, "moment", sf),
            u.load(root.myy, "moment", sf),
            u.load(air_total(result), "force", sf),
            format_value(sf)])
    if not rows:
        return None
    tip_set = any(getattr(r, "tip_transfer", None) is not None for r in results)
    return Table(
        title=f"{names['surface'].capitalize()} spanwise loads at the root (LIMIT)",
        columns=columns, rows=rows,
        note=((_VTAIL_OWN_LOADS_NOTE if tip_set else
               "The shear, bending and torsion the structure carries at its root "
               "attachment, which is where each of them is greatest, with the "
               "applied air load they accumulate from. ")
              + (_root_cut_sentence(cuts, u) if sided else "")
              + "Torsion is about the "
              "loads reference axis, not the quarter chord, and that axis runs "
              f"along this surface's span -- the airplane "
              f"{_TAIL_TORSION_AXIS_NAME[component]} axis, which is why it is "
              f"{torsion}."))


def _root_cut_sentence(cuts: Sequence[Any], u: Units) -> str:
    """Which half and which cut the root table's rows are (#518)."""
    y = max(abs(cut.y) for cut in cuts)
    return ("Each row is one half of the surface, named in the Side column: a "
            "case that loads its two halves differently states the half with the "
            "larger root shear, and a symmetric case states either. The cut is "
            "the innermost strip station of that half, at butt line "
            f"{u.plain(y, 'length')} {u.label('length')}, and not the centreline: "
            "the bending about the centreline is larger, and is the per-side "
            "root bending stated for the fin-tip joint where the tail is a "
            "T-tail. ")


def _control_load_mode_sentence(project: Project, component: str) -> str:
    """How the control surface's load is carried, and what the other mode needs.

    Stated because its absence is otherwise invisible: a reader who expects a
    hinge moment and finds none cannot tell whether the analysis computed zero,
    could not compute one, or chose a model in which there is none to compute.
    """
    from ..modules.tail_span import control_load_mode

    names = _TAIL_SURFACES[component]
    try:
        mode = control_load_mode(project, component)
    # refusal: an unknown mode refuses build_tail_span before this sentence
    except (ValueError, TypeError):
        mode = ""
    if mode == "discrete":
        return (
            f"The {names['control']}'s load is reacted at its hinges and its "
            f"actuator, so this analysis states the load the {names['control']} "
            f"carries, the moment about its hinge line, and the arm that moment "
            f"acts on.")
    return (
        f"The {names['control']}'s load is carried into the "
        f"{names['surface']} rather than reacted at discrete hinges, so no "
        f"hinge moment is stated. That is a modelling choice and not a missing "
        f"calculation: the hinge line itself is known -- it is the chordwise "
        f"station the pressure distribution above is built on -- but a hinge "
        f"moment needs the hinges' and the actuator's positions along the span, "
        f"and this project states neither. Entering at least two hinge span "
        f"stations and the actuator span station selects the discrete load "
        f"path, in which the {names['control']} load is concentrated where the "
        f"structure actually takes it and the hinge moment and its arm are "
        f"reported with it.")


def _tail_mass_provenance(project: Project, component: str,
                          system: UnitSystem) -> str:
    """Where the surface weight the spanwise distribution applies came from (#257).

    5.4/6.4 state that "the surface's own weight is applied against it at the
    condition's load factor" and, until #257, said nothing about *which* weight
    that is. It is the mass SSOT's derived sum unless the project marks an
    explicit override (:func:`sloads.mass_distribution.tail_surface_weight`),
    and the two can disagree -- which is exactly what
    :func:`sloads.mass_distribution.tail_reconciliation` reports, to no
    consumer at all before this. Same obligation as 4.1's beam provenance and
    ``_inertia_basis``'s entered-or-estimated sentence (OR-135): a quantity the
    analysis chose between two sources for says which it took.

    A surface carrying no mass at all is stated, never rendered as a silent
    zero: an air-only empennage distribution is the defect step B1 was made to
    end, and it must not be able to ship unremarked.
    """
    from ..mass_distribution import (
        TAIL_GAP_WARN_FRACTION,
        derived_tail_surface_weight,
        tail_reconciliation,
        tail_surface_weight,
    )

    names = _TAIL_SURFACES[component]
    try:
        used = tail_surface_weight(project, component)
        derived = derived_tail_surface_weight(project, component)
        check = tail_reconciliation(project, component)
    except REFUSALS:
        return ""
    u = Units(system)
    mass = u.label("mass")
    if not used:
        return (f"No weight is applied against the air load: no item in this "
                f"data base is tagged to the {names['surface']} and the "
                f"project enters no panel weight for it, so the distribution "
                f"below is air alone. That is an absent inertia relief, not a "
                f"weightless surface.")
    entered = next((tm for tm in project.tail_mass or []
                    if tm.surface == component), None)
    override = bool(entered is not None and entered.weight_is_override)
    lead = (f"The weight applied against it is "
            f"{u.plain(used, 'mass')} {mass}: "
            + ("the panel weight entered for this surface, which the project "
               "marks an explicit override."
               if override else
               f"the sum of the items this data base tags to the "
               f"{names['surface']}, derived rather than entered."))
    if check is None:
        return lead
    share = (abs(check.gap) / abs(derived) * 100.0) if derived else 0.0
    if check.ok:
        return (lead + f" The entered panel weight and the tagged items agree "
                       f"to within {TAIL_GAP_WARN_FRACTION * 100:g} % of each "  # note 65 exempt: prose
                       f"other, so which was taken changes nothing.")
    return (lead + f" The project's other figure for the same surface -- "
                   f"{u.plain(check.got if override else check.want, 'mass')} "
                   f"{mass}, the "
            + ("tagged items" if override else "entered panel weight")
            + f" -- differs by {share:.0f} %, so the two are not the same "  # note 65 exempt: prose share
              "surface and the one stated above is what the loads below were "
              "computed with.")


def _tail_span_section(project: Project, component: str, *,
                       system: UnitSystem,
                       plan: Sequence[SectionPlan]) -> Section:  # noqa: ARG001
    """5.4 / 6.4 -- the spanwise loads, with the station table in the appendix."""
    names = _TAIL_SURFACES[component]
    appendix = (HTAIL_LOAD_STATIONS if component == "htail"
                else VTAIL_LOAD_STATIONS)
    # OR-133, ahead of the results test: the withholding is a statement about
    # the airplane's arrangement and must not depend on whether the builder
    # happened to produce anything. It does -- `build_tail_span` is untouched,
    # which is what keeps the balanced deck's lateral cases assembling -- and a
    # reader must not be told "not produced" about loads that were.
    if _vtail_withheld(project, component):
        return Section("", body=_non_conventional_body(),
                       absent_reason=_non_conventional_statement(project),
                       absent_lead="Not supported")
    results = _tail_spanwise(project, component)
    if not results:
        from ..modules.tail_span import build_tail_span
        return Section("", absent_reason=_absence(
            f"the {names['surface']} spanwise loads were not produced for this "
            "project: the surface has no entered planform, or no design "
            "condition carries the load split they are distributed from.",
            _refusal(lambda: build_tail_span(project), _TAIL_REFUSALS)))
    table = _tail_span_root_table(results, component, system)
    body = [
        f"Each design condition's total load is distributed along the "
        f"{names['surface']}'s span in proportion to the local chord, and the "
        f"surface's own weight is applied against it at the condition's load "
        f"factor. The result is the load set a beam model of the "
        f"{names['surface']} is built from: what is applied at each station, "
        f"and what the structure carries across it.",
        f"This distribution has no counterpart in the original analysis, which "
        f"gives the {names['surface']}'s totals and its chordwise profile and "
        f"stops. It is therefore held to stated closures rather than to a "
        f"published example: the distributed air load sums to the condition's "
        f"own total, and the applied set reproduces the carried set at every "
        f"station. The per-station numbers are in "
        f"{appendix_ref(appendix)}; the values below are the root, where each "
        f"carried quantity is greatest.",
        _tail_mass_provenance(project, component, system),
        _control_load_mode_sentence(project, component),
        *(_ttail_vtail_paragraphs(project, results, system)
          if component == "vtail" else
          _ttail_htail_paragraphs(project, results, system)),
    ]
    body = [paragraph for paragraph in body if paragraph]
    tables = [_tail_span_notation_table(system, component)]
    if table is not None:
        tables.append(table)
    return Section("", body=body, tables=tables)


# --- the sections ----------------------------------------------------------- #
def _tail_section(project: Project, component: str, *, system: UnitSystem,
                  plan: Sequence[SectionPlan]) -> Section:
    """Sections 5 and 6 -- one surface's loads, in five subsections (OR-130).

    One builder for both surfaces rather than two that must be kept in step:
    the partition of OR-129 is a parameter here, not a pair of copies, which is
    what makes the two sections provably the same analysis read twice. OR-130
    agreed four subsections; the input-data subsection was added to both by the
    owner's review of 2026-09-07 and the mirror is what carried it into Section
    6 for free -- which is the argument for one builder, demonstrated.
    """
    names = _TAIL_SURFACES[component]
    return Section("", body=[
        f"This section states the {names['surface']}'s loads: the surface they "
        f"were run on, the design "
        f"conditions and how they were selected, the critical loads themselves, "
        f"their distribution along the chord, and their distribution along the "
        f"span. Every load delivered here is LIMIT, states the safety factor 14 "
        f"CFR 23.303 prescribes for its condition, and has been multiplied by "
        f"nothing.",
    ], subsections=[
        replace(_tail_inputs(project, component, system=system, plan=plan),
                title=f"{names['surface'].capitalize()} input data"),
        replace(_tail_conditions_section(project, component, system=system, plan=plan),
                title="Design conditions"),
        replace(_tail_summary(project, component, system=system, plan=plan),
                title=f"Critical {names['surface']} loads"),
        replace(_tail_chordwise_section(project, component, system=system, plan=plan),
                title="Chordwise load distribution"),
        replace(_tail_span_section(project, component, system=system, plan=plan),
                title="Spanwise loads"),
    ])


def _htail_loads(project: Project,
                 results: Mapping[str, Optional[ModuleResult]], *,  # noqa: ARG001
                 system: UnitSystem, plan: Sequence[SectionPlan]) -> Section:
    """Section 5 -- Horizontal Tail and Elevator Loads."""
    return _tail_section(project, "htail", system=system, plan=plan)


def _vtail_loads(project: Project,
                 results: Mapping[str, Optional[ModuleResult]], *,  # noqa: ARG001
                 system: UnitSystem, plan: Sequence[SectionPlan]) -> Section:
    """Section 6 -- Vertical Tail and Rudder Loads."""
    return _tail_section(project, "vtail", system=system, plan=plan)


# --------------------------------------------------------------------------- #
# Appendix D -- horizontal tail loads by station (OR-130a / OR-136)
# --------------------------------------------------------------------------- #
#: Index of the spanwise subsection within a tail section, for cross-references.
#: Composed rather than typed as "5.5": a literal is a reference that does not
#: move when a subsection is inserted above it (OR-2, F-R2).
_TAIL_SPAN_SUBSECTION = 4


def _tail_section_key(component: str) -> str:
    """The plan key of the section a component's loads are printed in."""
    return f"{component}_loads"


def _tail_station_appendix(project: Project, component: str, *,
                           system: UnitSystem,
                           plan: Sequence[SectionPlan]) -> Section:
    """Every tail case's **applied** load at every station, in airplane axes.

    An applied-load deck and nothing else (owner, 2026-09-07). Appendix B splits
    applied from carried because the wing section is where a reader checks a
    beam model's own answer; the empennage appendix is a deck to load a model
    *with*, so the carried set would be a second thing to keep in step for a
    question this appendix is not asked. What the structure carries is stated at
    the root in the section itself.

    The point is in **airplane axes**, not the surface's own: ``X``, ``Y`` and
    ``Z`` are where the load acts on the airplane, taken from the same mapper
    the exported deck uses (``export.coordinates.tail_station_to_airplane``), so
    a row here and a card in the deck place the same load at the same point.
    """
    from ..tail_geometry import is_t_tail


    names = _TAIL_SURFACES[component]
    if _vtail_withheld(project, component):
        # An appendix is a second projection of its section, so it inherits the
        # section's state rather than deciding one (OR-136). Two appendices
        # rather than one exist for exactly this: a shared tail appendix could
        # only express this by going half empty.
        return Section("", body=[
            "The station-by-station loads this appendix would carry are the "
            "ones withheld with this surface's spanwise loads. The reason is "
            "stated in full there and is not repeated here."],
            absent_reason=_non_conventional_statement(project),
            absent_lead="Not supported", page_break=True)
    results = _tail_spanwise(project, component)
    if not results:
        from ..modules.tail_span import build_tail_span
        return Section("", absent_reason=_absence(
            f"the {names['surface']} spanwise loads were not produced for this "
            "project, so there are no stations to list.",
            _refusal(lambda: build_tail_span(project), _TAIL_REFUSALS)), page_break=True)
    from .applied import APPLIED_VERSUS_DECK, applied_loads

    torsion = "My" if component == "htail" else "Mz"
    normal = "Fz" if component == "htail" else "Fy"
    # Every zero column is named with the producer it lacks, and every non-zero
    # one with the producer it has. The fin's list is not the h-tail's: a fin
    # spans vertically, so vertical acceleration on its own mass is an axial
    # column load and ``Fz`` is **not** zero -- which is what this appendix
    # asserted, of a component the deck has been emitting all along (OR-143).
    if component == "htail":
        absent = (f"Fz is the normal load and {torsion} the strip torsion about "
                  "the surface's span axis, which for a horizontal tail is "
                  "airplane y. Fx and Fy are zero for every row: this analysis "
                  "models no chordwise load on either tail surface, no "
                  "spanwise acceleration reaches a horizontal tail, and no "
                  "couple can create a force. Mx and Mz are zero AT THE "
                  "STATION -- a strip applies forces and a torsion and "
                  "nothing else -- and carry here only what the transfer to "
                  "the grid put in them: the bending the structure carries is "
                  "those forces acting through the arms these coordinates "
                  "state.")
    else:
        absent = (f"{normal} is the normal load and {torsion} the strip torsion "
                  "about the surface's span axis, which for a fin is airplane "
                  "z. Fx is zero for every row: this analysis models no "
                  "chordwise load on either tail surface, and no couple can "
                  "create a force. Fz is not zero -- a fin's span is vertical, "
                  "so vertical acceleration on its own mass is an axial column "
                  "load, carried on the same card as the side load. My and Mx "
                  "are zero AT THE STATION: a side load makes no moment "
                  "about y, and the bending the structure carries is the "
                  "normal load acting through the arms these coordinates "
                  "state. Both carry here what the transfer to the grid put in "
                  "them -- the fin's axial Fz moved fore-aft makes a small My, "
                  "which is the couple that keeps the resultant exact and not "
                  "a lateral load acting about y.")
    table = applied_load_table(
        applied_loads(component, results, project), system=system,
        component=component,
        title=f"Applied {names['surface']} loads by station (LIMIT)",
        note=("Every load is LIMIT and states the factor 14 CFR 23.303 "
              "prescribes for its condition, which is applied to none of them. "
              "The station point is the loads reference axis of the surface, "
              "mapped to airplane axes, and the moments are right-handed about "
              "those axes about that point. " + LUMPED_SET_NOTE
              + (_htail_waterline_sentence(project, system)
                 if component == "htail" else "")
              + f" {absent}"))
    if table is None:
        return Section("", absent_reason=(
            f"the {names['surface']} spanwise loads produced no applied "
            "stations for this project, so there is nothing to tabulate."),
            page_break=True)
    return Section("", body=[
        f"Every {names['surface']} design condition's applied load, at every "
        f"station of its beam. This is the load set a structural model is "
        f"given: one row per load, at the point stated beside it, in airplane "
        f"axes. The grid identifiers are the ones the exported deck uses. All "
        f"six components of the load are here, not the normal force alone: the "
        f"strip torsion has its column beside the forces.",
        APPLIED_VERSUS_DECK,
        # The rows are the deck's grids since note 56 D-56.9; a control-surface
        # load and the T-tail transfer are summed into a grid, never rows of
        # their own, and the sentence used to promise rows that never appeared
        # (#240 R19). The T-tail clause is stated only on a T-tail.
        "The rows are the grids of the beam the deck is written at, in span "
        "order. A discrete control-surface load"
        + (" and the horizontal tail's transfer onto the fin are"
           if is_t_tail(project) else " is")
        + " not a row of its own: each is moved to the nearest grid of its "
        "member with the couple that keeps it exact, and is part of that "
        "grid's row. All six components are printed for every row, so that a "
        "zero cannot be read as an omission. "
        + absent.split(". ", 1)[0] + ".",
        "What the structure carries across each station -- shear, bending and "
        "torsion -- is not repeated here. It is stated at the root, where each "
        "is greatest, in " + subsection_ref(plan, _tail_section_key(component),
                                             _TAIL_SPAN_SUBSECTION) + ".",
    ], tables=[table], page_break=True, landscape=True)


def _htail_station_appendix(project: Project, *, system: UnitSystem,
                            plan: Sequence[SectionPlan]) -> Section:
    """Appendix D's content."""
    return _tail_station_appendix(project, "htail", system=system, plan=plan)


def _vtail_station_appendix(project: Project, *, system: UnitSystem,
                            plan: Sequence[SectionPlan]) -> Section:
    """Appendix E's content."""
    return _tail_station_appendix(project, "vtail", system=system, plan=plan)


# =========================================================================== #
# Sections 7, 8 and 9 -- the control-surface pressures (note 44 §19)
# =========================================================================== #
#: The host each control surface is cut into, the frame it is drawn in, and the
#: airplane axis its outward normal is (OR-149, OR-150).
#:
#: The normal is the axis a reader applies the pressure in, and it is a property
#: of the *host*, not of the control surface: an aileron and a flap hang off a
#: wing and push in airplane z, a rudder hangs off a fin and pushes in airplane
#: y. Declared as data for the reason ``_PLANFORM_FIGURES`` is: a surface added
#: to the schema without a normal fails the suite rather than inheriting one.
_CONTROL_HOSTS: Dict[str, Tuple[str, str, str]] = {
    #  control surface -> (host surface, planform frame, airplane normal axis)
    "aileron": ("wing", "butt", "z"),
    "flap": ("wing", "butt", "z"),
    "elevator": ("htail", "butt", "z"),
    "rudder": ("vtail", "water", "y"),
}

#: Which control surface a tab is cut into, per host surface (OR-149).
#:
#: A tab is not cut into the fixed surface. ``TabSpec.surface`` names the wing,
#: the horizontal tail or the fin, and the tab sits in that surface's *control*
#: surface -- so the locator is drawn on the aileron, the elevator or the
#: rudder, which are the outlines §2.1 already carries as regions.
_TAB_HOSTS = {"wing": "aileron", "htail": "elevator", "vtail": "rudder"}

#: The station name a tab's ``station_in`` is, per host (OR-157).
_TAB_STATION_NAMES = {"wing": "Butt line", "htail": "Butt line",
                      "vtail": "Waterline"}

#: How far the entered analysis area and the entered outline may differ before
#: the section says so (OR-152). Measured on the shipped examples: +0.2 % on
#: ``ga6_normal``, +4.0 % on ``baron_58``, -4.5 % on ``cessna_210`` and **+77 %**
#: on ``concept_regional_jet``. The owner set the threshold where the middle two
#: speak as well as the outlier, because a 4 % disagreement between the area a
#: pressure was computed from and the area it is drawn over is worth a sentence.
_AREA_TOLERANCE = 0.02


def _control_sign_convention(surface: str, host: str, *,
                             label: str = "") -> str:
    """The one sign-convention paragraph all three sections carry (OR-150).

    Stated in the same words in each, and in the same words §5.3 and §6.3 state
    the elevator's and the rudder's -- three sections that each phrased one
    convention their own way would read as three conventions.
    """
    axis = _CONTROL_HOSTS.get(surface, (host, "butt", "z"))[2]
    # ``label`` names the surface the pressure is *on* where that is not the
    # surface the axis is read from -- a tab, whose own plane is the one it is
    # applied normal to and whose host chain ends at the airplane axis two
    # surfaces up. Without it §9 stated the convention about the elevator, and
    # a reader would have had to decide for themselves which hinge line "the
    # hinge line" was.
    printed = (label or _REGION_NAMES.get(surface, surface)).lower()
    carrier = _REGION_NAMES.get(surface, surface).lower()
    host_printed = _REGION_NAMES.get(host, host).lower()
    if label:
        host_printed = f"{carrier}, which the {host_printed} carries"
    return (
        f"Pressure is positive acting normal to the {printed}'s own plane, in "
        f"the sense a trailing-edge-down deflection produces. A positive "
        f"pressure gives a nose-down moment about the hinge line -- the "
        f"{printed}'s own, leading edge down, trailing edge up -- and a "
        f"negative pressure, which is what a trailing-edge-up throw produces, "
        f"gives a trailing-edge-down moment about it. The {printed} is carried "
        f"by the {host_printed}, so that normal is the airplane {axis} axis.")


#: How the pressure varies along the span, and why that is not an assumption
#: added by this document (OR-151).
_SPANWISE_RULE = (
    "The pressure is uniform along the span of the surface, and the chordwise "
    "profile is stated in fractions of the local surface chord. That is what "
    "the analysis does rather than a rule added here: the load is divided by an "
    "area to obtain the pressure, so the pressure is uniform over that area by "
    "construction. It follows that the load per unit span is proportional to "
    "the local chord -- a tapered surface carries more load per unit span at "
    "its wide end at the same pressure -- and that the total is recovered by "
    "integrating the pressure over the surface's area, not by multiplying it by "
    "a mean chord.")

#: The hinge-moment absence, stated where a reader meets it (OR-154).
_HINGE_MOMENT_ABSENCE = (
    "No hinge moment is stated. The analysis produces the surface's load and "
    "its pressure distribution and does not produce a hinge moment, and this "
    "document reports what the analysis produced rather than deriving a "
    "quantity beside it. Nor is that a gap in this analysis against the method "
    "it follows: the method sizes control surfaces for their air load and does "
    "not limit any of them by pilot effort, which is the one place a hinge "
    "moment enters the regulation it is drawn from (CAM 3.224-1(a), as a cap on "
    "tab deflection). The sense of the moment is the sign convention above; "
    "the magnitude is the reader's to take from the pressure and their own "
    "hinge geometry. One thing goes with it, because it is met immediately: the "
    "area forward of the hinge line carries the same-signed pressure and "
    "contributes the opposite moment about the hinge, which is what that area "
    "is for.")


def _control_records(project: Project, kind: str) -> List[ControlSurfaceLoadResult]:
    """One module's control-surface records, or ``[]`` where it cannot run.

    Read from the module's own builder -- the same records the export channel
    consumes -- rather than reconstructed from the rendered condition, which is
    OR-95's ruling: a section projects the published result and reads the
    builder only for what the result does not carry. Here that is the chordwise
    profile, which is on the record and not on the ``ConditionResult``.
    """
    from ..modules.aileron import build_aileron
    from ..modules.flap import build_flap
    from ..modules.tab import build_tabs

    builders = {"aileron": build_aileron, "flap": build_flap, "tab": build_tabs}
    try:
        return list(builders[kind](project))
    # refusal: no control records; the section states the absence
    except (MissingInputError, ValueError, TypeError, ZeroDivisionError,
            AttributeError, IndexError):
        # G-OR-7: a half-filled project still builds a complete document. The
        # section states the absence; it does not raise through the builder.
        return []


def _control_refusal(project: Project, kind: str) -> Optional[str]:
    """Why :func:`_control_records` came back empty, when the cause was a
    refusal rather than an absent input (#361)."""
    from ..modules.aileron import build_aileron
    from ..modules.flap import build_flap
    from ..modules.tab import build_tabs

    builders = {"aileron": build_aileron, "flap": build_flap, "tab": build_tabs}
    return _refusal(lambda: builders[kind](project), _CONTROL_REFUSALS)


def _profile_centroid(stations: Sequence[ControlSurfaceStation]) -> Optional[float]:
    """Chordwise centroid of a pressure profile, as a fraction of chord.

    Where the resultant of the printed profile acts -- the one thing a reader
    applying it as a single force needs and the profile does not say. It is a
    property of the drawn shape, not a load: the same number for both throws of
    an aileron, whose profiles differ only in sign.
    """
    points = sorted(stations, key=lambda s: s.x)
    if len(points) < 2:
        return None
    areas, moments = [], []
    for first, second in zip(points, points[1:]):
        dx = second.x - first.x
        if dx <= 0:
            continue
        delta = second.psi - first.psi
        areas.append(dx * (first.psi + delta / 2.0))
        moments.append(dx * (first.x * first.psi
                             + (first.x * delta + dx * first.psi) / 2.0
                             + dx * delta / 3.0))
    total = math.fsum(areas)
    if not areas or abs(total) < 1e-12:
        return None
    return math.fsum(moments) / total


def _control_chord_figure(records: Sequence[ControlSurfaceLoadResult], *,
                          key: str, title: str, surface: str, host: str,
                          system: UnitSystem,
                          hinge: Optional[float] = None,
                          label: str = "") -> Figure:
    """The chordwise application diagram: how the pressure is applied (OR-153).

    Built from the module's own station profile and nothing else, so it is
    available on every project that runs the module -- unlike the locator
    beside it, which needs an outline the project may not enter.
    """
    # ``label`` for the same reason the sign convention takes one: a tab's
    # profile is over the tab's chord, not over the chord of the control
    # surface it is cut into, and the caption must not say otherwise.
    printed = (label or _REGION_NAMES.get(surface, surface)).lower()
    if not records:
        return Figure(key=key, title=title, absent_reason=(
            f"the {printed} loads were not produced for this project."))
    p_scale, p_units = _scalar_channel("lb/in^2", system)
    series = []
    for record, style in zip(records, _CASE_STYLES * 4):
        stations = sorted(record.stations, key=lambda s: s.x)
        if not stations:
            continue
        series.append(Series(str(record.case),
                             [s.x for s in stations],
                             [s.psi * p_scale for s in stations], style))
    if not series:
        return Figure(key=key, title=title, absent_reason=(
            f"the {printed} loads carry no chord stations to plot."))
    vlines = []
    if hinge is not None:
        vlines.append(("Hinge line", hinge))
    centroid = _profile_centroid(records[0].stations)
    if centroid is not None:
        vlines.append(("Resultant acts here", centroid))
    axis = _CONTROL_HOSTS.get(surface, (host, "butt", "z"))[2]
    caption = [
        f"How to apply the {printed} pressure. The horizontal axis is the "
        f"fraction of the {printed}'s local chord, 0 at its leading edge and 1 "
        f"at its trailing edge, so the profile is applied at every station of "
        f"the span at the same pressures. A positive pressure acts normal to "
        f"the surface in the airplane {axis} direction.",
        "The resultant of the profile acts at the marked chord fraction; the "
        "profile itself is the load, and the resultant is where a reader "
        "replacing it by a single force would put that force.",
        "All values are LIMIT and state the factor their condition does not "
        "apply.",
    ]
    return Figure(
        key=key, title=title,
        data=PlotData("Fraction of the surface chord (0 = LE, 1 = TE)",
                      f"Pressure ({p_units})", series, vlines=vlines),
        caption=" ".join(caption))


def _outline_series(project: Project, name: str, style: str, mirror: bool,
                    frame: str, scale: float) -> List[Series]:
    """One surface's outline, or ``[]`` where it is not entered or half entered."""
    try:
        return _region_series(project, name, style,
                              _REGION_NAMES.get(name, name), mirror, frame,
                              scale)
    # refusal: a half-entered outline is not drawn; the figure says so
    except ValueError:
        return []


def _control_locator_figure(project: Project, *, key: str, title: str,
                            surface: str, host: str, system: UnitSystem,
                            extra: Sequence[Series] = (),
                            extra_note: str = "", label: str = "") -> Figure:
    """Where the pressure acts: §2's entered outline, with the surface on it.

    The outline is Section 2's, read through the same owner 2.1 draws it with
    (OR-148), so the two figures cannot disagree about the shape. Where the
    outline is not entered the figure states the absence rather than drawing
    a shape nobody entered -- measured, that is the flap on three of the four
    examples and the elevator on three.
    """
    from .planform_tex import OUTLINE_STYLE, REGION_STYLES

    printed = _REGION_NAMES.get(surface, surface).lower()
    host_printed = _REGION_NAMES.get(host, host).lower()
    frame = _CONTROL_HOSTS.get(surface, (host, "butt", "z"))[1]
    host_surface = project.geometry.by_name(host) if project.geometry else None
    if host_surface is None:
        return Figure(key=key, title=title, absent_reason=(
            f"the project enters no {host_printed} planform, so there is "
            f"nothing to locate the {printed} on."))
    scale, length_units = _length_channel(system)
    mirror = bool(host_surface.symmetric) and frame == "butt"
    # The provenance word from the one owner (#235), never typed in place.
    host_word = _PROVENANCE_WORD[_planform_assumed(project, host)]
    series = _outline_series(project, host, OUTLINE_STYLE, mirror, frame, scale)
    if not series:
        return Figure(key=key, title=title, absent_reason=(
            f"the {host_printed} planform cannot be drawn as {host_word}, so "
            f"there is nothing to locate the {printed} on."))
    region = _outline_series(project, surface, REGION_STYLES[0], mirror, frame,
                             scale)
    if not region and not extra:
        return Figure(key=key, title=title, absent_reason=(
            f"the project enters no {printed} leading- and trailing-edge "
            f"polylines, so its outline cannot be drawn. The loads and the "
            f"pressures above are unaffected: they are computed from the "
            f"entered areas, not from a drawn shape."))
    series += list(region) + list(extra)
    x_label, y_label = _PLANFORM_AXES[frame]
    if label:
        opening = (f"Where the {label} pressure acts: the {label} drawn on the "
                   f"{printed}, which is itself shaded on the {host_printed}, "
                   f"all to scale on equal axes.")
        applied = (f"The pressure of the profile beside this figure is applied "
                   f"over the {label}, uniformly along its span.")
    else:
        opening = (f"Where the pressure acts: the {printed} shaded on the "
                   f"{host_printed} as both are {host_word}, drawn to scale on "
                   f"equal axes.")
        applied = ("The pressure of the profile beside this figure is applied "
                   "over the shaded region, uniformly along its span.")
    caption = [
        opening + " The outlines are Section 2's own and are drawn from the "
        "same entered polylines.",
        applied,
    ]
    if extra_note:
        caption.append(extra_note)
    caption.append("Nothing here is a load: no value is scaled and none carries "
                   "a safety factor.")
    return Figure(
        key=key, title=title,
        data=PlotData(f"{x_label} ({length_units})",
                      f"{y_label} ({length_units})", series, to_scale=True),
        caption=" ".join(caption))


def _area_discrepancy(project: Project, surface: str, entered_sqft: float,
                      system: UnitSystem) -> str:
    """OR-152: the sentence a disagreeing pair of entered areas earns.

    Two *entered* numbers are compared -- the area the analysis was run on and
    the area the drawn outline encloses -- and neither is derived into a load.
    That distinction is the whole of why this is allowed where §2.1 refuses to
    label a region with a summed area: a legend entry reads as a tabulated
    quantity, and this reads as what it is, a disagreement between two inputs.
    """
    from ..derived_geometry import planform_area_sqft

    if entered_sqft <= 0:
        return ""
    try:
        drawn = planform_area_sqft(project, surface)
    # refusal: an undrawable outline has no area to compare
    except (ValueError, TypeError, ZeroDivisionError):
        drawn = None
    if drawn is None or drawn <= 0:
        return ""
    if abs(drawn - entered_sqft) <= _AREA_TOLERANCE * entered_sqft:
        return ""
    scale, units = _scalar_channel("ft^2", system)
    printed = _REGION_NAMES.get(surface, surface).lower()
    difference = (drawn - entered_sqft) / entered_sqft * 100.0
    sense = "larger" if difference > 0 else "smaller"
    return (
        f"The two entered areas of this {printed} disagree: the analysis was "
        f"run on {format_value(entered_sqft * scale, 'ft^2')} {units} and the entered "
        f"outline encloses {format_value(drawn * scale, 'ft^2')} {units}, "
        f"{abs(difference):.0f} % {sense} than the area the pressure was "  # note 65 exempt: prose share
        f"computed from. The "
        f"pressures above are the analysis's own and were computed from the "
        f"first of those; the figure below draws the second. Which is the "
        f"airplane is a question for the configuration, not for this document, "
        f"and it is stated here rather than resolved silently in either "
        f"direction.")


def _control_case_table(records: Sequence[ControlSurfaceLoadResult],
                        system: UnitSystem, *, title: str,
                        note: str) -> Optional[Table]:
    """Case, speed, load and the whole profile -- one row per case.

    Every station of the profile gets a column, headed by the chord fraction it
    sits at, rather than the leading-edge pressure alone: the figure beside it
    draws the shape and this states its numbers, and a reader applying the load
    needs both ends of a taper. It is also what stops a printed profile being
    half a profile -- the aileron's zero at the trailing edge is a value of the
    distribution, not an omission from it.
    """
    if not records:
        return None
    u = Units(system)
    p_scale, p_units = _scalar_channel("lb/in^2", system)
    stations = sorted({round(s.x, 6) for r in records for s in r.stations})  # note 65 exempt: a key, never printed
    rows = []
    for record in records:
        sf = case_sf(record)
        by_x = {round(s.x, 6): s.psi for s in record.stations}  # note 65 exempt: a key, never printed
        rows.append([
            str(record.case),
            _tail_case_id(record) if record.case_ref else "--",
            format_value(record.v_kt, "kt(EAS)"),
            u.load(record.load_lb, "force", sf),
        ] + [_scalar_cell(by_x.get(x), p_scale, "lb/in^2") for x in stations] + [
            format_value(sf)])
    return Table(
        title=title,
        columns=["Condition", "Case ID", "Speed (KEAS)",
                 f"Load ({u.ult_label('force')})"]
                + [f"psi at {x:.2f}c ({p_units})" for x in stations]  # note 65 exempt: a column header
                + ["SF"],
        rows=rows, note=note)





# --- Section 7 -- the aileron ------------------------------------------------ #
def _aileron_loads(project: Project,
                   results: Mapping[str, Optional[ModuleResult]], *,  # noqa: ARG001
                   system: UnitSystem,
                   plan: Sequence[SectionPlan]) -> Section:
    """Section 7 -- the aileron's critical loads and the pressure to apply."""
    records = _control_records(project, "aileron")
    inputs = project.aileron_loads
    if not records or inputs is None:
        return Section("", absent_reason=_absence(
            "the aileron loads were not produced for this project: the aileron "
            "geometry or the design speeds they are computed at are not "
            "entered.",
            _control_refusal(project, "aileron")))
    geometry_ref = section_ref(plan, "configuration_layout")
    entered_area = float(inputs.area_fwd_hinge_sqft or 0.0) + float(
        inputs.area_aft_hinge_sqft or 0.0)
    table = _control_case_table(
        records, system, title="Critical aileron loads (LIMIT)",
        note=("The largest down load and the largest up load, each at the speed "
              "it occurs at. Both are LIMIT and state the factor 14 CFR 23.303 "
              "prescribes for the condition, which is applied to neither. The "
              "pressure columns are the profile itself, at fractions of the "
              "aileron's local chord: constant from its leading edge to the "
              "hinge line, then tapering to zero at its trailing edge."))
    body = [
        f"The ailerons are sized for the deflected rolling conditions of 14 CFR "
        f"23.455(a)(2); the symmetrical undeflected case is never critical. The "
        f"load is the CAM 3.222(c) simplified coefficient over the aileron "
        f"area, evaluated at the three rolling-condition speeds -- full "
        f"deflection at VA, (VA/VC) of it at VC per 23.455(a)(2)(ii), and half "
        f"of (VA/VD) of it at VD -- for the up and "
        f"the down throw, with the largest of each governing. The aileron's "
        f"geometry, its deflection limits and its areas forward and aft of the "
        f"hinge line are stated in {geometry_ref} and are not repeated "
        f"here.",
        _control_sign_convention("aileron", "wing"),
        "Both throws are printed and they carry opposite signs: the down "
        "throw's positive pressure gives a nose-down moment about the hinge "
        "line, and the up throw's negative pressure gives a trailing-edge-down "
        "moment about it. They are one rule read from the two throws.",
        _SPANWISE_RULE,
        "The chord fraction the profile breaks at is the aileron's area "
        "forward of the hinge line as a fraction of its total area. That is a "
        "chord fraction only where the ratio of hinge-forward chord to total "
        "chord is constant along the span; where it is not, it is the span "
        "mean of it.",
    ]
    discrepancy = _area_discrepancy(project, "aileron", entered_area, system)
    if discrepancy:
        body.append(discrepancy)
    body.append(_HINGE_MOMENT_ABSENCE)
    figures = aileron_figures(project, system=system)
    return Section("", body=body,
                   tables=[t for t in (table,) if t is not None],
                   figures=figures)


# --- Section 8 -- the flap --------------------------------------------------- #
#: The four flaps-extended conditions the critical flap load is chosen from,
#: as ``(load key, lift-coefficient key, printed name)`` (OR-156).
#:
#: Every one is a value ``flap.run`` already publishes, so the table is a
#: projection of the published result and derives nothing: a pick printed
#: without the set it was picked from is a number a reader cannot check.
_FLAP_CANDIDATES = (
    ("flap_load_1g_stall", "flap_cl_1g_stall", "1G stall"),
    ("flap_load_2g_stall", "flap_cl_2g_stall", "2G stall"),
    ("flap_load_2g_at_vf", "flap_cl_2g_at_vf", "2G at VF"),
    ("flap_load_gust_at_vf", "flap_cl_gust_at_vf", "Gust at VF"),
)


def _flap_candidate_table(condition: Optional[ConditionResult],
                          system: UnitSystem) -> Optional[Table]:
    """The four conditions and the pick, as ``flap.run`` published them."""
    values = _by_key(condition)
    if condition is None or not values:
        return None
    u = Units(system)
    sf = condition.safety_factor
    loads = [values.get(load_key) for load_key, _cl, _name in _FLAP_CANDIDATES]
    governing = max(
        (v.value for v in loads if v is not None), default=None)
    rows = []
    for (_load_key, cl_key, name), load in zip(_FLAP_CANDIDATES, loads):
        if load is None:
            continue
        cl = values.get(cl_key)
        critical = (governing is not None
                    and math.isclose(load.value, governing, rel_tol=1e-9))
        rows.append([name,
                     format_value(cl.value) if cl is not None else "--",
                     u.load(load.value, "force", sf),
                     sf_cell(sf),
                     "critical" if critical else ""])
    if not rows:
        return None
    return Table(
        title="Flaps-extended conditions (LIMIT)",
        columns=["Condition", "Flap CL", f"Load ({u.ult_label('force')})",
                 "SF", ""],
        rows=rows,
        note=("The four conditions of 14 CFR 23.345(a) the critical flap load "
              "is the largest of, printed with the pick so that the pick can be "
              "read against what it was chosen from. Every load is LIMIT and "
              "states the factor its condition does not apply."))


def _flap_slipstream_table(result: Optional[ModuleResult],
                           system: UnitSystem) -> Optional[Table]:
    """The 23.457(b) slipstream condition, where the airplane has one.

    Built through :class:`~sloads.report.content.Units` rather than through
    :func:`_value_table`, which is section 2's shape and marks a load it meets
    ``-ULT`` by design -- it is the description section's table and no load is
    meant to reach it. This one carries a load, so it states the factor in an ``SF``
    column and marks nothing (note 49 OR-116).
    """
    condition = _find(getattr(result, "conditions", ()) or (), "Flap loads in")
    if condition is None:
        return None
    u = Units(system)
    sf = condition.safety_factor
    rows = []
    for value in convert_results([condition], system)[0].values:
        is_load = value.units.startswith("lb") or value.units.startswith("N")
        rows.append([value.label,
                     u.load(value.value, "force", sf) if is_load
                     else format_value(value.value, value.units),
                     (u.ult_label("force") if is_load else value.units),
                     sf_cell(sf) if is_load else ""])
    return Table(
        title="Flap loads in the propeller slipstream (LIMIT)",
        columns=["Quantity", "Value", "Units", "SF"], rows=rows,
        note=("The 14 CFR 23.457(b) slipstream condition. The load inside the "
              "slipstream is the flap load raised by the stated factor, over "
              "the span between the two butt lines given. Loads are LIMIT and "
              "state the factor the condition does not apply; the factor and "
              "the velocity are not loads and carry none."))


def _flap_loads(project: Project,
                results: Mapping[str, Optional[ModuleResult]], *,
                system: UnitSystem,
                plan: Sequence[SectionPlan]) -> Section:
    """Section 8 -- the critical flap load and the pressure to apply."""
    from ..modules.flap import slipstream_is_available

    records = _control_records(project, "flap")
    inputs = project.flap_loads
    result = results.get("flap_loads")
    if not records or inputs is None:
        return Section("", absent_reason=_absence(
            "the flap loads were not produced for this project: the flap "
            "geometry, the design speeds or the flaps-extended lift "
            "coefficients they are computed from are not entered.",
            _control_refusal(project, "flap")))
    geometry_ref = section_ref(plan, "configuration_layout")
    conditions = list(getattr(result, "conditions", ()) or ())
    critical = conditions[0] if conditions else None
    entered_area = float(inputs.flap_area_one_side_sqft or 0.0)
    tables = [t for t in (_flap_candidate_table(critical, system),
                          _control_case_table(
                              records, system,
                              title="Critical flap loads (LIMIT)",
                              note=("The load applied to the flap on one side "
                                    "of the airplane, and the profile it is "
                                    "applied as, at fractions of the flap's "
                                    "local chord: the trailing-edge pressure "
                                    "is half the leading-edge pressure. Every "
                                    "load is LIMIT and states the factor its "
                                    "condition does not apply.")),
                          _flap_slipstream_table(result, system))
              if t is not None]
    body = [
        f"The flap is sized for the flaps-extended conditions of 14 CFR "
        f"23.345: the critical load is the largest of a 1G stall, a 2G stall, "
        f"2G at the design flap speed VF and the flaps-extended gust at VF, "
        f"with the flap's section lift built from the wing angle of attack and "
        f"the flap deflection. The flap's area, deflection and chord ratio are "
        f"stated in {geometry_ref} and are not repeated here.",
        _control_sign_convention("flap", "wing"),
        _SPANWISE_RULE,
        "The chordwise profile tapers from the leading edge of the flap to half "
        "that pressure at its trailing edge, so the mean pressure is three "
        "quarters of the leading-edge value and the load is that mean over the "
        "flap's area.",
    ]
    if slipstream_is_available(project):
        body.append(
            "The propeller slipstream case of 23.457(b) applies: the load "
            "inside the slipstream is raised by the factor stated above, over "
            "the span the slipstream covers, and the gust-combined load of "
            "23.345(b)(1) is stated beside it.")
    else:
        body.append(
            "The propeller slipstream case of 14 CFR 23.457(b) is not analysed "
            "for this airplane: it exists only where an engine record supplies "
            "take-off power and a propeller diameter, and none does. The flap "
            "is therefore sized on the conditions above alone. Where a "
            "slipstream case does exist it raises the flap load materially -- "
            "on the suite's own light-twin example by about a fifth -- so this "
            "is an absence to close before the flap is sized, not a case that "
            "was found not to govern.")
    discrepancy = _area_discrepancy(project, "flap", entered_area, system)
    if discrepancy:
        body.append(discrepancy)
    body.append(_HINGE_MOMENT_ABSENCE)
    figures = flap_figures(project, system=system)
    return Section("", body=body, tables=tables, figures=figures)


# --- Section 9 -- the tabs --------------------------------------------------- #
def _tab_rectangle(project: Project, spec, host: str,
                   scale: float) -> Tuple[List[Series], str]:
    """The tab drawn as the rectangle of its entered area at its station (OR-155).

    A tab has no entered outline anywhere in the schema: it is placed by
    ``station_in`` and sized by ``mac_in`` and ``area_sqft``. The rectangle is
    the entered area at the entered station, of chord ``MACTAB`` and span
    ``STAB/MACTAB``, with its trailing edge on the host's -- and the caption
    says so in as many words, because a shape a reader could mistake for
    entered geometry is exactly what this document must not draw silently.
    """
    from ..tail_geometry import resolved_control_surface

    # Through the D-54.1 resolver: a control host entered without its own TE
    # (it derives from the parent's) still has a trailing edge to draw on.
    surface = (resolved_control_surface(project.geometry, host)
               if project.geometry else None)
    mac = float(getattr(spec, "mac_in", 0.0) or 0.0)
    area_sqin = float(getattr(spec, "area_sqft", 0.0) or 0.0) * IN2_PER_FT2
    if surface is None or mac <= 0 or area_sqin <= 0:
        return [], ""
    edge = sorted(((float(v[0]), float(v[1])) for v in surface.trailing_edge),
                  key=lambda point: point[1])
    if len(edge) < 2:
        return [], ""

    def station_at(y: float) -> float:
        """The host's trailing-edge station at butt line ``y``, clamped."""
        if y <= edge[0][1]:
            return edge[0][0]
        if y >= edge[-1][1]:
            return edge[-1][0]
        for first, second in zip(edge, edge[1:]):
            if first[1] <= y <= second[1]:
                span = second[1] - first[1]
                if span <= 0:
                    return first[0]
                return first[0] + (second[0] - first[0]) * (y - first[1]) / span
        return edge[-1][0]

    span_in = area_sqin / mac
    centre = float(getattr(spec, "station_in", 0.0) or 0.0)
    y0, y1 = centre - span_in / 2.0, centre + span_in / 2.0
    corners = [(station_at(y0), y0), (station_at(y0) - mac, y0),
               (station_at(y1) - mac, y1), (station_at(y1), y1)]
    from .planform_tex import REGION_STYLES

    frame = _CONTROL_HOSTS.get(host, ("htail", "butt", "z"))[1]
    oriented = [_oriented(frame, x * scale, y * scale) for x, y in corners]
    note = (
        "The tab planform is not entered anywhere in the project: it is placed "
        "by the station of its MAC and sized by its MAC and its area. The "
        "rectangle drawn here is that entered area at that entered station -- "
        "its chord is the entered MAC and its span is the area divided by it, "
        "with its trailing edge on the host surface's. It is a drawing, not "
        "geometry the analysis used.")
    return [Series("Tab (drawn from its entered area)",
                   [x for x, _y in oriented], [y for _x, y in oriented],
                   REGION_STYLES[1], closed=True)], note


def _tab_table(result: Optional[ModuleResult], project: Project,
               system: UnitSystem) -> Optional[Table]:
    """One row per tab: where it is, what it is, and the pressures to apply."""
    conditions = list(getattr(result, "conditions", ()) or ())
    specs = list(getattr(project.tab_loads, "tabs", ()) or ())
    if not conditions:
        return None
    u = Units(system)
    scale, length = _length_channel(system)
    area_scale, area_units = _scalar_channel("ft^2", system)
    p_scale, p_units = _scalar_channel("lb/in^2", system)
    rows = []
    for condition, spec in zip(conditions, specs + [None] * len(conditions)):
        values = _by_key(condition)
        sf = condition.safety_factor
        host = (getattr(spec, "surface", "") or "").strip().lower()
        station = _TAB_STATION_NAMES.get(host, "Station")
        rows.append([
            _REGION_NAMES.get(_TAB_HOSTS.get(host, host), host or "--"),
            f"{station} {format_value((getattr(spec, 'station_in', 0.0) or 0.0) * scale, 'in')} {length}"
            if spec is not None else "--",
            _scalar_cell(getattr(spec, "area_sqft", None), area_scale, "ft^2")
            if spec is not None else "--",
            _scalar_cell(getattr(spec, "mac_in", None), scale, "in")
            if spec is not None else "--",
            format_value(values["tab_chord_ratio_e"].value)
            if "tab_chord_ratio_e" in values else "--",
            u.load(values["tab_load"].value, "force", sf)
            if "tab_load" in values else "--",
            _scalar_cell(values["tab_le_pressure"].value, p_scale, "lb/in^2")
            if "tab_le_pressure" in values else "--",
            _scalar_cell(values["tab_te_pressure"].value, p_scale, "lb/in^2")
            if "tab_te_pressure" in values else "--",
            sf_cell(sf),
        ])
    return Table(
        title="Tab loads at full deflection at VC (LIMIT)",
        columns=["Tab in", "Station of the MAC", f"Area ({area_units})",
                 f"MAC ({length})", "Chord ratio E",
                 f"Load ({u.ult_label('force')})",
                 f"LE pressure ({p_units})", f"TE pressure ({p_units})", "SF"],
        rows=rows,
        note=("One row per tab. The station column names which station it is: a "
              "butt line for a tab in a wing or horizontal-tail control "
              "surface, a waterline for one in a rudder, never a bare number. "
              "Every load is LIMIT and states the factor its condition does "
              "not apply."))


def _tab_loads(project: Project,
               results: Mapping[str, Optional[ModuleResult]], *,
               system: UnitSystem,
               plan: Sequence[SectionPlan]) -> Section:
    """Section 9 -- the control-surface tabs."""
    records = _control_records(project, "tab")
    specs = list(getattr(project.tab_loads, "tabs", ()) or ())
    if not records or not specs:
        return Section("", absent_reason=_absence(
            "no control-surface tab is entered for this project, so there is "
            "no tab load to state.",
            _control_refusal(project, "tab")))
    geometry_ref = section_ref(plan, "configuration_layout")
    result = results.get("tab_loads")
    scale, _length = _length_channel(system)
    # The convention is one statement, and every tab in a project is cut into a
    # control surface whose normal is read the same way; the first tab names
    # which host that is, and G-OR-100 holds the sentence to it.
    _first_tab_host = _TAB_HOSTS.get(
        (specs[0].surface or "").strip().lower(), "elevator")
    body = [
        f"Tabs are designed for full deflection at the design cruising speed "
        f"VC, per 14 CFR 23.409. The tab's lift is built from its chord as a "
        f"fraction of the host airfoil's, and the lift the tab carries from the "
        f"host surface's own lift is neglected. Each tab's geometry -- its MAC, "
        f"its area, the station of its MAC and the host airfoil chord there -- "
        f"is stated in {geometry_ref} and is not repeated here.",
        "A tab is cut into a control surface, not into the fixed surface it "
        "hangs from, so the figures below draw it on the elevator, the rudder "
        "or the aileron rather than on the horizontal tail, the fin or the "
        "wing.",
        _control_sign_convention(_first_tab_host,
                                 _CONTROL_HOSTS[_first_tab_host][0],
                                 label="tab"),
        _SPANWISE_RULE,
        "The chordwise profile is trapezoidal per CAM 3.224-1(b): the pressure "
        "at the leading edge is twice the pressure at the trailing edge, so the "
        "mean is one and a half times the trailing-edge value and the load is "
        "that mean over the tab's area.",
        _HINGE_MOMENT_ABSENCE,
    ]
    figures = []
    for index, (record, spec) in enumerate(zip(records, specs)):
        host = _TAB_HOSTS.get((spec.surface or "").strip().lower(), "elevator")
        printed = _REGION_NAMES.get(host, host).lower()
        # The tab figures are the one control-surface pair that is a *run* --
        # a project may carry several tabs -- so unlike the aileron's and the
        # flap's their keys carry an index and their family has to be said
        # (note 60 D-60.2). Stated at the call site rather than inside the two
        # shared builders because it is this section, not the builder, that
        # knows it is emitting a run: the same builder emits ``chordwise_flap``
        # exactly once, where key and family coincide.
        figures.append(replace(_control_chord_figure(
            [record], key=f"chordwise_tab_{index}",
            title=f"Tab chordwise pressure, {printed} (LIMIT)",
            surface=host, host=_CONTROL_HOSTS.get(host, ("htail", "butt", "z"))[0],
            system=system, label="tab"), family="chordwise_tab"))
        extra, note = _tab_rectangle(project, spec, host, scale)
        figures.append(replace(_control_locator_figure(
            project, key=f"locator_tab_{index}",
            title=f"The tab on the {printed}",
            surface=host,
            host=_CONTROL_HOSTS.get(host, ("htail", "butt", "z"))[0],
            system=system, extra=extra, extra_note=note, label="tab"),
            family="locator_tab"))
    return Section("", body=body,
                   tables=[t for t in (_tab_table(result, project, system),)
                           if t is not None],
                   figures=figures)


# --------------------------------------------------------------------------- #
# Section 10 -- engine mount loads (note 44 §20)
# --------------------------------------------------------------------------- #
#: ``(frame, figure key, title, what the view is)`` for the three views OR-168
#: asks for. The frame keys are :data:`_PLANFORM_AXES`' own, so a figure asks for
#: the view it plots and the axis labels come from the one owner of them.
_ENGINE_VIEWS: Tuple[Tuple[str, str, str, str], ...] = (
    ("water", "engine_side_view", "The engine installation in side view",
     "Looking at the left-hand side of the airplane"),
    ("front", "engine_front_view", "The engine installation in front view",
     "Looking aft, from ahead of the airplane"),
    ("butt", "engine_plan_view", "The engine installation in plan view",
     "Looking down on the airplane"),
)

#: The two panels of :func:`sloads.modules.configuration.tail_planform` this
#: section draws. The elevator and rudder bands it also returns belong to
#: sections 7-9, and drawing them here would put a control surface on a figure
#: whose subject is an engine.
_ENGINE_TAIL_PANELS = (("h_tail", "Horizontal tail"), ("v_tail", "Vertical tail"))

#: ``_ENGINE_VIEWS`` frame -> the view key ``tail_planform`` returns it under.
_TAIL_VIEW_OF_FRAME = {"butt": "top", "water": "side", "front": "front"}

#: ``(attribute, unit string, printed name)`` of every engine input 10.1 prints.
#:
#: A row every engine leaves blank is dropped, which is how a reciprocating
#: installation prints no turbopropeller rows and a turbopropeller one prints no
#: cylinder count. That is *not* OR-140's zero-column rule read backwards: OR-140
#: is about a delivered load component, where a zero is a result; this is an
#: input nobody entered because the condition it feeds does not exist.
_ENGINE_INPUT_FIELDS: Tuple[Tuple[str, str, str], ...] = (
    ("engine_designation", "", "Engine designation"),
    ("prop_designation", "", "Propeller designation"),
    ("engine_type", "", "Engine type"),
    ("mounted_on", "", "Reacted into"),
    ("limit_load_factor", "", "Limit manoeuvre load factor n"),
    ("engine_weight_lb", "lb", "Engine weight"),
    ("prop_weight_lb", "lb", "Propeller weight"),
    ("hub_weight_lb", "lb", "Hub weight"),
    ("prop_diameter_in", "in", "Propeller diameter"),
    ("prop_blades", "", "Number of propeller blades"),
    ("takeoff_rpm", "", "Propeller take-off RPM"),
    ("max_cont_rpm", "", "Propeller max continuous RPM"),
    ("takeoff_hp", "", "Take-off horsepower"),
    ("max_cont_hp", "", "Max continuous horsepower"),
    ("cylinders", "", "Number of cylinders"),
    ("max_engine_torque", "ft-lb", "Max engine torque"),
    ("cruise_torque", "ft-lb", "Cruise torque"),
    ("stop_time_s", "", "Time to sudden stoppage (s)"),
)

#: The printed name of each engine type, so a schema code never reaches a table.
_ENGINE_TYPE_NAMES = {"R": "Reciprocating", "T": "Turbopropeller"}


class _EngineCase(NamedTuple):
    """One printed engine-mount case: its identity and its two published forms.

    ``force``/``moment`` are the OR-160 set -- what the engine applies to the
    airframe, in airplane axes, at ``point``. ``torque``/``thrust`` are the two
    scalars about the engine's own thrust line that ``force``/``moment`` were
    resolved from, and they are carried rather than re-derived so **G-OR-104**
    can compare the two forms without either side re-computing the other.
    """
    engine: int
    case_id: str
    far: str
    condition: str
    #: The factor the condition states, or ``None`` where it prescribes none
    #: (#154). Optional because it is stated and applied nowhere (OR-116), so
    #: there is no arithmetic here to protect with a fabricated 1.5 (#180).
    sf: Optional[float]
    point: Tuple[float, float, float]
    force: Tuple[float, float, float]
    moment: Tuple[float, float, float]
    torque: float
    thrust: float
    #: Whether the condition's load type is ULTIMATE (``safety_factors.is_ultimate``).
    ultimate: bool


class _EngineRecord(NamedTuple):
    """One engine, its thrust axis and the conditions the module ran for it.

    ``number`` rather than ``index`` because a ``NamedTuple`` is a tuple and
    ``index`` is one of the two methods a tuple already has.
    """
    number: int
    engine: EngineInput
    axis: Tuple[float, float, float]
    axis_assumed: bool
    cases: List[_EngineCase]


def _engine_number(value) -> float:
    """A ``LoadValue`` cell as a float, with the model's "not applicable" empties.

    ``_gyro_subcases`` yields ``""`` for a component a sub-case does not carry,
    and a condition simply omits a key it has no value for. Both mean zero *for
    the purpose of assembling a six-component set*, which is exactly OR-140's
    reading: a component that does not apply is a zero in an applied set, and it
    is printed rather than left blank so nobody reads the gap as an omission.
    """
    if value is None or value == "":
        return 0.0
    return float(value)


def _engine_value(values: Mapping[str, LoadValue], key: str) -> float:
    """One published component of a condition, or zero where it has none."""
    found = values.get(key)
    return _engine_number(found.value) if found is not None else 0.0


def _engine_cases(number: int, eng: EngineInput, axis: Tuple[float, float, float],
                  conditions: Sequence[ConditionResult]) -> List[_EngineCase]:
    """Every printed case for one engine, resolved onto the airplane axes.

    Nothing is resolved here: :func:`sloads.export.coordinates.engine_applied_load`
    is asked, on OR-161's reasoning that an axis resolution has one owner and the
    report is not it. The gyroscopic sign combinations are fanned out through
    ``render._gyro_subcases`` and identified with ``render._gyro_subcase_id``,
    the owners that already mint those a/b/c/d ids for the CSV (OR-165).
    """
    from ..export.coordinates import engine_applied_load
    from ..load_keys import FY_SIDE, FZ_VERTICAL, MX_MOUNT_TORQUE
    from ..modules.engine import combined_cg
    from .render import _gyro_subcases, _has_gyro_subcases

    point = combined_cg(eng)
    out: List[_EngineCase] = []
    for condition in conditions:
        sf = condition.safety_factor
        base = condition.case_ref.case_id if condition.case_ref else ""
        if _has_gyro_subcases(condition):
            for desc, myy, mzz, thrust, vertical, case_id in _gyro_subcases(condition):
                force, moment = engine_applied_load(
                    axis, thrust=_engine_number(thrust),
                    vertical_down=_engine_number(vertical),
                    myy=_engine_number(myy), mzz=_engine_number(mzz))
                out.append(_EngineCase(
                    number, case_id or base, stated_paragraph(condition),
                    _engine_condition_name(desc), sf, point, force, moment,
                    0.0, _engine_number(thrust), is_ultimate(condition)))
            continue
        values = _by_key(condition)
        torque = _engine_value(values, MX_MOUNT_TORQUE)
        force, moment = engine_applied_load(
            axis, torque=torque,
            vertical_down=_engine_value(values, FZ_VERTICAL),
            side=_engine_value(values, FY_SIDE))
        out.append(_EngineCase(
            number, base, condition.far_reference,
            _engine_condition_name(condition.title), sf, point, force, moment,
            torque, 0.0, is_ultimate(condition)))
    return out


def _engine_condition_name(title: str) -> str:
    """A condition's name with the module's multi-engine ``[designation]`` tag off.

    The tag exists so a concatenated ``ModuleResult`` keeps its per-engine groups
    distinct; here the engine is a column of its own, and repeating a
    designation on every row of a two-engine airplane would push the name that
    actually varies off the page.
    """
    if title.startswith("[") and "] " in title:
        return title.split("] ", 1)[1]
    return title


#: FAR reference -> the short name 10.2's tables print for that condition.
#:
#: A second name for a condition, and deliberately so, on the same reasoning that
#: gives this document its own section headings rather than the workflow's step
#: titles: the module's title is a full sentence written for a results page, and
#: ten of them down a ten-column table push the numbers off the page. 10.1's case
#: list prints the module's own title against the same case ID, so both names are
#: in the document and the mapping between them is visible rather than implied.
#: **G-OR-112** holds every reference the module can produce to an entry here, so
#: a condition added later cannot print a blank.
_ENGINE_SHORT_NAMES = {
    "23.361(a)(1)": "Take-off torque, 75 % n",
    "23.361(a)(2)": "Max continuous torque, 100 % n",
    "23.361(a)(3)": "Propeller control malfunction",
    "23.361(b)(1)": "Sudden stoppage",
    "23.363(a)&(b)": "Side load",
    "23.371(b)": "Gyroscopic",
    "25.361(a)(3)(i)": "Sudden deceleration with 1 g",
    "25.361(a)(3)(ii)": "Max accelerating torque",
    "25.371": "Gyroscopic",
}

#: The sign-combination tag inside a gyro sub-case description ("(+Myy, -Mzz)").
#:
#: Matched on the exact shape ``_gyro_subcases`` builds rather than on "a
#: parenthesis containing an M": a condition title is prose, and
#: 23.361(a)(1)'s own reads "(factor x mean)". A loose pattern would print that
#: as a sub-case tag.
_GYRO_COMBINATION = re.compile(r"\(([+-]M(?:yy|zz),\s*[+-]M(?:yy|zz))\)")


def _engine_short_name(far: str, description: str) -> str:
    """The short condition name a load table prints, with its sub-case tag."""
    name = _ENGINE_SHORT_NAMES.get(far, _engine_condition_name(description))
    found = _GYRO_COMBINATION.search(description)
    return f"{name} ({found.group(1)})" if found else name


def _engine_records(project: Project,
                    results: Mapping[str, Optional[ModuleResult]],
                    ) -> List[_EngineRecord]:
    """Each engine with its axis and its own slice of the module's conditions.

    The module concatenates every engine's conditions into one ``ModuleResult``
    and ties them to an engine only by a title prefix, which two engines of the
    same designation share (``baron_58``). So the grouping is rebuilt by asking
    the module how many conditions *this* engine produces and taking that many in
    order -- the order ``engine.run`` itself allocates case ids in. It is checked,
    not assumed: a slice that does not consume every condition exactly returns
    nothing, and the section states its absence rather than printing rows against
    the wrong engine.
    """
    from ..export.coordinates import ThrustLineError, engine_thrust_axis
    from ..modules.engine import mount_conditions, resolved_engines

    result = results.get("engine_mount")
    if result is None or not project.engines:
        return []
    conditions = list(result.conditions)
    try:
        engines = resolved_engines(project)
    except MissingInputError:
        return []
    records: List[_EngineRecord] = []
    taken = 0
    for number, eng in enumerate(engines, start=1):
        try:
            count = len(mount_conditions(eng, part25=project.is_part25))
        except MissingInputError:
            return []
        mine = conditions[taken:taken + count]
        if len(mine) != count:
            return []
        taken += count
        try:
            axis, assumed = engine_thrust_axis(eng)
        except ThrustLineError:
            # A half-entered thrust line is refused by its owner, by name. The
            # document states the section absent rather than resolving the
            # torque about a line nobody finished entering (G-OR-7: a
            # half-filled project still builds a complete document).
            return []
        records.append(_EngineRecord(
            number, eng, axis, assumed, _engine_cases(number, eng, axis, mine)))
    return records if taken == len(conditions) else []


# --- 10.1 -- the inputs, the stations and the cases -------------------------- #
def _engine_input_cell(value, units: str, system: UnitSystem) -> str:
    """One entered engine quantity in the document's units, or an empty cell."""
    if value is None or value == "":
        return ""
    if isinstance(value, str):
        return _ENGINE_TYPE_NAMES.get(value, value)
    if not units:
        return format_value(value)
    scale, _label = _scalar_channel(units, system)
    return format_value(float(value) * scale, units)


def _engine_entered(value) -> bool:
    """Whether an optional engine input was entered at all.

    A blank *and* a zero both mean "not entered" for these fields -- the schema
    defaults every optional number to ``0.0`` and the module reads a zero
    propeller diameter as no propeller -- so a turbofan entered with no
    propeller prints no propeller rows instead of eight zeros. This is the
    opposite of OR-140's rule for a *delivered* component, where a zero is the
    result and is printed: an input nobody typed is not a measurement.
    """
    if value is None or value == "":
        return False
    if isinstance(value, str):
        return True
    try:
        return float(value) != 0.0
    except (TypeError, ValueError):
        return True


def _engine_input_table(records: Sequence[_EngineRecord],
                        system: UnitSystem) -> Optional[Table]:
    """The entered engine and propeller data, one column per engine."""
    if not records:
        return None
    rows = []
    for attr, units, label in _ENGINE_INPUT_FIELDS:
        cells, entered = [], False
        for record in records:
            raw = getattr(record.engine, attr, None)
            raw = getattr(raw, "value", raw)
            entered = entered or _engine_entered(raw)
            cells.append(_engine_input_cell(raw, units, system))
        if not entered:
            continue
        printed = label
        if units:
            _scale, label_units = _scalar_channel(units, system)
            printed = f"{label} ({label_units})"
        rows.append([printed] + cells)
    if not rows:
        return None
    return Table(
        title="Engine and propeller data as entered",
        columns=["Quantity"] + [f"Engine {r.number}" for r in records],
        rows=rows,
        note=("Every value is the project's own input, reproduced unconverted "
              "except into this document's units. A row no engine fills is not "
              "printed: a reciprocating installation states no cruise torque and "
              "a turbopropeller states no cylinder count, because the conditions "
              "those feed do not exist for it."))


def _engine_point_cell(point: Sequence[float], scale: float) -> str:
    """An ``(x, y, z)`` station as the one cell the oracle prints it as."""
    return ", ".join(format_value(v * scale, "in") for v in point)


def _engine_station_table(records: Sequence[_EngineRecord],
                          system: UnitSystem) -> Optional[Table]:
    """Where each engine sits, and the axis its torque and thrust act about."""
    if not records:
        return None
    scale, length = _length_channel(system)
    rows = []
    for record in records:
        eng = record.engine
        rows.append([
            str(record.number),
            eng.engine_designation or "--",
            _engine_point_cell(eng.engine_cg, scale),
            _engine_point_cell(eng.prop_cg, scale),
            _engine_point_cell(record.cases[0].point if record.cases
                               else (0.0, 0.0, 0.0), scale),
            ", ".join(format_value(c) for c in record.axis)
            + (" (ASSUMED)" if record.axis_assumed else ""),
        ])
    return Table(
        title="Where the loads act",
        columns=["Engine", "Designation",
                 f"Mount node X, Y, Z ({length})",
                 f"Hub node X, Y, Z ({length})",
                 f"Application point X, Y, Z ({length})",
                 "Thrust axis l, m, n"],
        rows=rows,
        note=("Three stations, and the loads are quoted about exactly one of "
              "them. The application point is the combined engine and "
              "propeller CG -- the point the oracle prints as APPLIED AT X,Y,Z "
              "-- and every component in the next section acts there. The mount "
              "and hub nodes are the beam model's own and are printed because "
              "a reader transferring this set to a mount plane needs the "
              "offsets; no load is quoted about them. The thrust axis is the "
              "engine's own entered thrust line -- two points, of which the "
              "forward one is stated and never inferred, so a pusher "
              "installation needs no special case. An engine that states no "
              "thrust line is resolved about the airplane's forward axis and "
              "marked ASSUMED. It is never derived from the mount and hub "
              "nodes: that is a line between two mass stations, and it would "
              "carry any error in either straight into the axis these loads "
              "are quoted about."))


#: The FAR references under which the gyroscopic sign combinations are minted.
_GYRO_FARS = ("23.371(b)", "25.371")


def _gyro_cases_present(records: Sequence[_EngineRecord]) -> bool:
    """Whether any printed case is a gyroscopic sign combination.

    Read off the case set the section actually prints, not off the engine
    type: the prose below describes the tables beside it, and conditioning it
    on anything but their contents is how the boilerplate came to promise
    a/b/c/d cases a reciprocating installation never runs (#228).
    """
    return any(case.far in _GYRO_FARS
               for record in records for case in record.cases)


def _engine_case_list_table(records: Sequence[_EngineRecord]) -> Optional[Table]:
    """Every case the module ran, by regulation, with the factor it prescribes."""
    rows = [[str(case.engine), case.case_id or "--", case.far, case.condition,
             sf_cell(case.sf)]
            for record in records for case in record.cases]
    if not rows:
        return None
    from .applied import gyro_sentence

    gyro = gyro_sentence([case.case_id for record in records
                          for case in record.cases
                          if case.far in _GYRO_FARS and case.case_id])
    gyro = gyro + " " if gyro else ""
    return Table(
        title="Load cases assessed",
        columns=["Engine", "Case ID", "FAR", "Condition", "SF"],
        rows=rows,
        note=("The conditions are enumerated by the regulation, not selected "
              "from a sweep: every one listed is assessed and every one is "
              f"reported in the next section. {gyro}Every case is "
              "LIMIT and states the factor 14 CFR 23.303 prescribes for it, "
              "which is applied to none of them."))


_ENGINE_SIGN_CONVENTION = (
    "The loads in this section are what the engine applies to the airframe. "
    "That is the sense every other applied load set in this document is "
    "published in, and it is what a mount is sized for. It is stated plainly "
    "because the oracle's own output, and the load-case file the Engine Mount "
    "page writes, print the same load under the heading ENG MOUNT TORQUE as a "
    "single negative number about the thrust line, and a reader who takes one "
    "for the other will size a mount backwards."
)

_ENGINE_AXES = (
    "Components are airplane axes throughout: X positive aft, Y positive to "
    "starboard, Z positive up, and moments right-handed about them. About the "
    "engine's own thrust line the positive sense is clockwise seen from the "
    "pilot's seat, which is the right-hand sense about that line because the "
    "pilot looks along it. The thrust line points forward, so the two sign "
    "conventions run opposite ways along the fore-and-aft axis: a conventional "
    "propeller turning clockwise from the seat delivers a counter-clockwise, "
    "negative torque to the airframe about its thrust line, and that same load "
    "about the aft-positive X axis is a positive Mx, which rolls the airplane "
    "to the left. Both numbers are printed, in the two tables of the next "
    "subsection, and they are one load."
)

_ENGINE_THRUST_ABSENCE = (
    "Thrust appears in the gyroscopic case and in no other. 14 CFR 23.361 and "
    "23.363 prescribe a torque, a vertical load factor and a side load, and no "
    "thrust at all; 23.371(b) prescribes the max continuous thrust explicitly, "
    "acting with the gyroscopic moments. The zeros in the other rows are "
    "therefore results and not omissions. They are not filled from the engine's "
    "entered design thrust, which is a flight input applied at the hub in the "
    "assembled balanced cases and is not a component of any engine-mount "
    "condition."
)

_ENGINE_THRUST_ABSENCE_NO_GYRO = (
    "Thrust appears in no condition of this section. 14 CFR 23.361 and 23.363 "
    "prescribe a torque, a vertical load factor and a side load, and no thrust "
    "at all, so the thrust zeros are results and not omissions. They are not "
    "filled from the engine's entered design thrust, which is a flight input "
    "applied at the hub in the assembled balanced cases and is not a component "
    "of any engine-mount condition."
)

def _engine_rotation_sentence(records: Sequence["_EngineRecord"]) -> str:
    """Which way each propeller turns, and what that does to the sign (D-53.7).

    Stated per engine rather than once for the airplane, because a
    counter-rotating twin is the configuration the input exists for and a single
    sentence could not describe it.
    """
    from ..models.enums import RotorDirection

    named = {RotorDirection.CLOCKWISE: "clockwise", RotorDirection.COUNTERCLOCKWISE:
             "counter-clockwise"}
    parts = [f"engine {r.number} turns "
             f"{named.get(r.engine.prop_direction, 'clockwise')}"
             for r in records]
    listed = (", ".join(parts[:-1]) + " and " + parts[-1]) if len(parts) > 1 else parts[0]
    senses = {r.engine.prop_direction for r in records}
    tail = (" The two turn opposite ways, so their torques carry opposite signs "
            "and neither is the mirror of the other."
            if len(senses) > 1 else "")
    return (
        f"Rotation is stated per engine and seen from the pilot's seat: "
        f"{listed}. It sets the sign of every torque the engine delivers to the "
        f"airframe -- a propeller turning clockwise from that seat delivers a "
        f"counter-clockwise torque to the structure -- and the sense of its "
        f"gyroscopic couples at each of the airplane's rates, and nothing "
        f"else.{tail}")


_ENGINE_GYRO_EXEMPTION = (
    "The gyroscopic condition reads the rotation differently. 14 CFR 23.371(b) "
    "is assessed for every sign combination of the airplane's yaw and pitch "
    "rates, all four of which are printed below, and each couple is the rate "
    "times the engine's spinning angular momentum, whose sense is its "
    "rotation: an engine turning the other way carries both couples of a "
    "combination reversed. The set of four the mount is checked against is "
    "the same either way; what the rotation decides is which engines' "
    "couples add, and which cancel, when the whole airplane turns at one rate."
)

_ENGINE_GYRO_ABSENCE = (
    "No gyroscopic case appears in this section, and none is missing: "
    "14 CFR 23.371(b) prescribes gyroscopic loads for turbopropeller "
    "installations, and every engine on this airplane is a reciprocating "
    "installation, so the condition does not apply and the case set is "
    "complete without it."
)

_ENGINE_SIDE_LOAD_SENSE = (
    "The 23.363 side load acts in either direction and the analysis publishes "
    "one signed value, so it is printed as acting to starboard and the mount is "
    "to be checked for both senses. It is not printed twice: the gyroscopic "
    "combinations are four cases because the analysis ran four, and a second "
    "side-load row would be this document inventing a case that was not run."
)

_ENGINE_SIDE_LOAD_SENSE_NO_GYRO = (
    "The 23.363 side load acts in either direction and the analysis publishes "
    "one signed value, so it is printed as acting to starboard and the mount is "
    "to be checked for both senses. It is not printed twice: a second "
    "side-load row would be this document inventing a case that was not run."
)


def _engine_inputs(records: Sequence[_EngineRecord], *,
                   system: UnitSystem, plan: Sequence[SectionPlan]) -> Section:
    """10.1 -- what the analysis was run from, and where its loads act."""
    geometry_ref = section_ref(plan, "configuration_layout")
    assumed = [r for r in records if r.axis_assumed]
    body = [
        f"The engine mount loads are the conditions of 14 CFR 23.361, 23.363 "
        f"and, for a turbopropeller installation, 23.371(b). They are computed "
        f"per engine from the engine and propeller weights, their stations and "
        f"the engine's rated powers or torques; the airplane geometry they sit "
        f"in is stated in {geometry_ref} and is not repeated here.",
        _ENGINE_SIGN_CONVENTION,
        _ENGINE_AXES,
        _engine_rotation_sentence(records),
        # The gyroscopic prose is conditioned on a gyroscopic case being in
        # the printed set (#228): a reciprocating installation runs none, and
        # the document states its own not-applicable rather than promising
        # a/b/c/d cases the tables do not carry.
        _ENGINE_GYRO_EXEMPTION if _gyro_cases_present(records)
        else _ENGINE_GYRO_ABSENCE,
        _ENGINE_THRUST_ABSENCE if _gyro_cases_present(records)
        else _ENGINE_THRUST_ABSENCE_NO_GYRO,
        _ENGINE_SIDE_LOAD_SENSE if _gyro_cases_present(records)
        else _ENGINE_SIDE_LOAD_SENSE_NO_GYRO,
    ]
    if assumed:
        which = ", ".join(str(r.number) for r in assumed)
        plural = "s" if len(assumed) > 1 else ""
        body.append(
            f"The thrust axis of engine{plural} {which} is ASSUMED: the "
            f"project states no thrust line, so the airplane's forward axis is "
            f"used. Enter the thrust line's two points to state it. Nothing "
            f"else in this section changes -- the torque and thrust magnitudes "
            f"are the analysis's own -- but the axis they are resolved onto is "
            f"this document's assumption and is marked as one wherever it "
            f"appears.")
    tables = [t for t in (_engine_input_table(records, system),
                          _engine_station_table(records, system),
                          _engine_case_list_table(records)) if t is not None]
    return Section("", body=body, tables=tables)


# --- 10.2 -- the loads ------------------------------------------------------- #
def _engine_moment_channel(records: Sequence[_EngineRecord],
                           system: UnitSystem) -> Tuple[float, str]:
    """``(scale, label)`` for the moment columns, marked ULT only if every case is.

    Every engine-mount condition classifies ``flight`` in the governing
    safety-factor table, so in practice the label is plain and each row states
    its 1.5 in the SF column. The check is written anyway, because a column
    header that cannot become ``-ULT`` is a header that will be wrong the day a
    condition prescribing an already-ultimate load joins the set.

    The module states its moments in ft-lb, as ENGLOADS prints them; the
    document states every other moment in lb-in, so these are taken there too
    (#240 R13) -- one moment unit per document, and the SI channel follows.
    """
    to_lb_in = IN_PER_FT  # the module's ft-lb into the document's lb-in
    scale, label = _scalar_channel("lb-in", system)
    scale *= to_lb_in
    return scale, (ultimate_units(label) if _every_engine_case_ultimate(records)
                   else label)


def _every_engine_case_ultimate(records: Sequence[_EngineRecord]) -> bool:
    """Whether every printed engine-mount case is of an ULTIMATE load type: the
    one test the force and moment column headers share (#516)."""
    every = [case for record in records for case in record.cases]
    return bool(every) and all(case.ultimate for case in every)


def _engine_components_table(records: Sequence[_EngineRecord],
                             system: UnitSystem) -> Optional[Table]:
    """OR-163's first table: the six components, in airplane axes, per case."""
    if not records:
        return None
    u = Units(system)
    scale, moment_label = _engine_moment_channel(records, system)
    rows = []
    for record in records:
        for case in record.cases:
            rows.append(
                [str(case.engine), case.case_id or "--",
                 _engine_short_name(case.far, case.condition)]
                + [u.load(component, "force", case.sf) for component in case.force]
                + [format_value(component * scale, "lb-in") for component in case.moment]
                + [sf_cell(case.sf)])
    force_label = u.ult_label("force", _every_engine_case_ultimate(records))
    return Table(
        title="Engine mount loads in airplane axes (LIMIT)",
        columns=["Engine", "Case ID", "Condition",
                 f"Fx ({force_label})", f"Fy ({force_label})",
                 f"Fz ({force_label})",
                 f"Mx ({moment_label})", f"My ({moment_label})",
                 f"Mz ({moment_label})", "SF"],
        rows=rows,
        note=("All six components of the load the engine applies to the "
              "airframe, at the application point stated in the previous "
              "subsection and about no other point. Every one is LIMIT and "
              "states the factor 14 CFR 23.303 prescribes, which is applied to "
              "none of them. A zero is a component the condition does not "
              "prescribe, and it is printed as one. The regulation each case is "
              "drawn from, and the condition's full name, are in the case list "
              "of the previous subsection against the same case ID."))


def _engine_thrust_line_table(records: Sequence[_EngineRecord],
                              system: UnitSystem) -> Optional[Table]:
    """OR-163's second table: the two scalars the six components resolve from."""
    if not records:
        return None
    u = Units(system)
    scale, moment_label = _engine_moment_channel(records, system)
    rows = [[str(case.engine), case.case_id or "--",
             _engine_short_name(case.far, case.condition),
             format_value(case.torque * scale, "lb-in"),
             u.load(case.thrust, "force", case.sf),
             sf_cell(case.sf)]
            for record in records for case in record.cases]
    return Table(
        title="Engine torque and thrust about the thrust line (LIMIT)",
        columns=["Engine", "Case ID", "Condition",
                 f"Torque about thrust line ({moment_label})",
                 f"Thrust along thrust line ({u.ult_label('force')})", "SF"],
        rows=rows,
        note=("The same cases in the engine's own axis: the torque about the "
              "thrust line and the thrust along it, thrust positive forward and "
              "torque positive clockwise from the pilot's seat. These are the "
              "two scalars the table above was resolved from, printed so the "
              "resolution can be repeated with the direction cosines of the "
              "previous subsection rather than taken on trust. The torque is "
              "the oracle's own number in this document's moment unit"
              # Named only in the Imperial issue: an SI document states no
              # Imperial unit, its prose included (#338).
              + (": the original analysis prints it in ft-lb, twelve times "
                 "smaller. " if system is UnitSystem.IMPERIAL else ". ")
              + "A conventional "
              "propeller's torque on the airframe is counter-clockwise from the "
              "seat, so this column is negative where the Mx beside it is "
              "positive: the same load, once about a forward-pointing axis and "
              "once about the aft-positive X axis."))


def _engine_cases_section(records: Sequence[_EngineRecord], *,
                          system: UnitSystem) -> Section:
    """10.2 -- the critical cases, in both forms."""
    body = [
        "Every case of every engine is printed: the conditions are prescribed "
        "by regulation rather than selected, so there is no case that was "
        "assessed and not reported. Each engine carries its own rows at its own "
        "butt line -- two mounts are two structures, and neither is the mirror "
        "of the other for the purpose of sizing one.",
        "The first table is the load the engine applies to the airframe, "
        "resolved onto the airplane axes; the second is the same load as the "
        "torque and thrust about the engine's own thrust line, which is what "
        "the first was resolved from.",
    ]
    tables = [t for t in (_engine_components_table(records, system),
                          _engine_thrust_line_table(records, system))
              if t is not None]
    return Section("", body=body, tables=tables)


# --- 10's figures -- three views, with whatever airframe is entered ---------- #
#: The barb length and half-angle of a drawn arrow head, as a fraction of the
#: shaft and in radians. An arrow is a polyline here because a figure carries no
#: arrow primitive, and it must stay legible in greyscale like every other line
#: (§4.3).
_ARROW_BARB = 0.22
_ARROW_ANGLE = 0.42


def _arrow(x0: float, y0: float, dx: float, dy: float,
           ) -> Tuple[List[float], List[float]]:
    """One arrow from ``(x0, y0)`` along ``(dx, dy)``, as a single polyline."""
    tip_x, tip_y = x0 + dx, y0 + dy
    length = math.hypot(dx, dy)
    if length <= 0:
        return [x0], [y0]
    ux, uy = dx / length, dy / length
    barb = _ARROW_BARB * length
    cos_a, sin_a = math.cos(_ARROW_ANGLE), math.sin(_ARROW_ANGLE)
    left = (-ux * cos_a + uy * sin_a, -uy * cos_a - ux * sin_a)
    right = (-ux * cos_a - uy * sin_a, -uy * cos_a + ux * sin_a)
    return (
        [x0, tip_x, tip_x + barb * left[0], tip_x, tip_x + barb * right[0]],
        [y0, tip_y, tip_y + barb * left[1], tip_y, tip_y + barb * right[1]],
    )


def _edge_points(edge) -> List[Tuple[float, float]]:
    """One entered edge polyline as ``(station, butt line)`` pairs.

    The schema stores a point as a pair, and a future named type would store it
    as attributes; both are read, so this section does not have to be revisited
    to keep drawing a wing.
    """
    points = []
    for point in edge or ():
        x = getattr(point, "x", None)
        y = getattr(point, "y", None)
        if x is None or y is None:
            try:
                x, y = point[0], point[1]
            except (TypeError, IndexError, KeyError):
                continue
        points.append((float(x), float(y)))
    return points


def _wing_view_series(project: Project, frame: str, scale: float) -> List[Series]:
    """The wing in one view: its entered planform, or the line the view sees.

    A planform is a shape in one view and a line in the other two, and the two
    lines are not the planform rotated -- they are the wing reference plane,
    which is geometry the entered polylines do not carry. Both come from
    :func:`sloads.derived_geometry.wing_reference`, the owner of the reference
    plane's waterline and dihedral, so this figure and Section 2 place the same
    wing.
    """
    from .planform_tex import OUTLINE_STYLE

    if frame == "butt":
        return _outline_series(project, "wing", OUTLINE_STYLE, True, "butt", scale)
    surface = project.geometry.by_name("wing") if project.geometry else None
    reference = wing_reference(project)
    if surface is None or reference is None:
        return []
    leading, trailing = _edge_points(surface.leading_edge), _edge_points(surface.trailing_edge)
    if not leading or not trailing:
        return []
    wrp = reference.wrp_waterline
    if frame == "water":
        # The innermost point of each edge, through the tie owner: an edge
        # polyline that repeats its root butt line is the state the curve editor
        # persists mid-row, and the two would otherwise be picked differently.
        root_le = extreme(leading, key=lambda p: abs(p[1]), largest=False)[0]
        root_te = extreme(trailing, key=lambda p: abs(p[1]), largest=False)[0]
        points = [_oriented(frame, root_le * scale, wrp * scale),
                  _oriented(frame, root_te * scale, wrp * scale)]
        return [Series("Wing root chord", [p[0] for p in points],
                       [p[1] for p in points], OUTLINE_STYLE)]
    tip = max(abs(p[1]) for p in leading + trailing)
    rise = tip * math.tan(math.radians(reference.dihedral_deg))
    points = [_oriented(frame, -tip * scale, (wrp + rise) * scale),
              _oriented(frame, 0.0, wrp * scale),
              _oriented(frame, tip * scale, (wrp + rise) * scale)]
    return [Series("Wing reference plane", [p[0] for p in points],
                   [p[1] for p in points], OUTLINE_STYLE)]


def _tail_view_series(project: Project, frame: str, scale: float) -> List[Series]:
    """Both empennage surfaces in one view, through the three-view's own owner.

    :func:`sloads.modules.configuration.tail_planform` already returns each panel
    in all three views and already reads ``tail_geometry.vtail_root_waterline`` for
    where the fin's root sits, so asking it is what stops this figure putting the
    fin at a second waterline (``CONVENTIONS.md`` §7 rule 2).
    """
    from ..modules.configuration import tail_planform
    from .planform_tex import OUTLINE_STYLE

    geometry = project.geometry
    layout = geometry.parametric if geometry is not None else None
    if layout is None or geometry is None:
        return []
    try:
        panels = tail_planform(layout, geometry.empennage, project)
    # refusal: an unresolvable empennage is not drawn; the caption names what is
    except (ValueError, TypeError, ZeroDivisionError, AttributeError):
        return []
    view = _TAIL_VIEW_OF_FRAME[frame]
    series = []
    for key, label in _ENGINE_TAIL_PANELS:
        polyline = (panels.get(key) or {}).get(view) or []
        if len(polyline) < 2:
            continue
        points = [_oriented(frame, a * scale, b * scale) for a, b in polyline]
        series.append(Series(label, [p[0] for p in points], [p[1] for p in points],
                             OUTLINE_STYLE, closed=len(points) > 2))
    return series


def _tail_entered_series(project: Project, frame: str,
                         scale: float) -> Tuple[List[Series], List[str]]:
    """Both tails from their **entered** polylines, and the names of those drawn.

    The airplane three-view's empennage (design note 69 D-69.15): the
    horizontal tail is a shape in plan and the vertical tail a shape in side
    view, each the closed outline Section 2's planform figures draw through
    :func:`_outline_series`; in the other two frames each is the line that
    view sees -- the horizontal tail's root chord or span at the waterline
    :func:`sloads.tail_geometry.h_tail_waterline` owns, the fin's root chord
    on the centre plane or its height, read off its own polyline whose second
    coordinate is a waterline. The ``configuration.tail_planform`` rectangle
    the Engine Mount views draw is **not** a source here: a tail with no
    polylines is not drawn and the caption names it.
    """
    from ..tail_geometry import h_tail_waterline
    from .planform_tex import OUTLINE_STYLE

    geometry = project.geometry
    series: List[Series] = []
    drawn: List[str] = []
    if geometry is None:
        return series, drawn

    htail = geometry.by_name("htail")
    if htail is not None:
        if frame == "butt":
            panel = _outline_series(project, "htail", OUTLINE_STYLE,
                                    bool(htail.symmetric), frame, scale)
        else:
            panel = []
            leading = _edge_points(htail.leading_edge)
            trailing = _edge_points(htail.trailing_edge)
            try:
                waterline = h_tail_waterline(project).z if leading and trailing else None
            # refusal: a tail the owner cannot place is not drawn; the caption names it
            except (ValueError, TypeError, ZeroDivisionError, AttributeError):
                waterline = None
            if waterline is not None:
                if frame == "water":
                    root_le = extreme(leading, key=lambda p: abs(p[1]), largest=False)[0]
                    root_te = extreme(trailing, key=lambda p: abs(p[1]), largest=False)[0]
                    pairs = [(root_le, waterline), (root_te, waterline)]
                else:
                    tip = max(abs(p[1]) for p in leading + trailing)
                    pairs = [(-tip, waterline), (tip, waterline)]
                points = [_oriented(frame, a * scale, b * scale) for a, b in pairs]
                panel = [Series("Horizontal tail", [p[0] for p in points],
                                [p[1] for p in points], OUTLINE_STYLE)]
        if panel:
            series += panel
            drawn.append("the horizontal tail")

    vtail = geometry.by_name("vtail")
    if vtail is not None:
        if frame == "water":
            panel = _outline_series(project, "vtail", OUTLINE_STYLE, False,
                                    frame, scale)
        else:
            panel = []
            leading = _edge_points(vtail.leading_edge)
            trailing = _edge_points(vtail.trailing_edge)
            if leading and trailing:
                if frame == "butt":
                    # The root chord, on the centre plane: the lowest-waterline
                    # point of each edge, through the tie owner.
                    root_le = extreme(leading, key=lambda p: p[1], largest=False)[0]
                    root_te = extreme(trailing, key=lambda p: p[1], largest=False)[0]
                    pairs = [(root_le, 0.0), (root_te, 0.0)]
                else:
                    waterlines = [p[1] for p in leading + trailing]
                    pairs = [(0.0, min(waterlines)), (0.0, max(waterlines))]
                points = [_oriented(frame, a * scale, b * scale) for a, b in pairs]
                panel = [Series("Vertical tail", [p[0] for p in points],
                                [p[1] for p in points], OUTLINE_STYLE)]
        if panel:
            series += panel
            drawn.append("the vertical tail")
    return series, drawn


def _airframe_series(project: Project, frame: str, scale: float, *,
                     entered_tails: bool = False,
                     ) -> Tuple[List[Series], List[str]]:
    """Every airframe outline this view can draw, and the names of the ones drawn.

    ``entered_tails`` chooses the empennage's source: the Engine Mount views
    (default) draw ``configuration.tail_planform``'s panels, the airplane
    three-view draws the entered tail polylines and nothing else
    (:func:`_tail_entered_series`, note 69 D-69.15).
    """
    from ..derived_geometry import fuselage_outline
    from .planform_tex import OUTLINE_STYLE

    series: List[Series] = []
    drawn: List[str] = []
    body = fuselage_outline(project, frame)
    if body:
        points = [_oriented(frame, a * scale, b * scale) for a, b in body]
        series.append(Series("Fuselage", [p[0] for p in points],
                             [p[1] for p in points], OUTLINE_STYLE, closed=True))
        drawn.append("the fuselage")
    wing = _wing_view_series(project, frame, scale)
    if wing:
        series += wing
        drawn.append("the wing")
    if entered_tails:
        tails, tail_names = _tail_entered_series(project, frame, scale)
        series += tails
        drawn += tail_names
        return series, drawn
    tails = _tail_view_series(project, frame, scale)
    if tails:
        series += tails
        drawn.append("the empennage")
    return series, drawn


def _extent(series: Sequence[Series]) -> float:
    """The larger side of the drawn bounding box, for sizing what is drawn on it."""
    xs = [v for s in series for v in s.x]
    ys = [v for s in series for v in s.y]
    if not xs or not ys:
        return 0.0
    return max(max(xs) - min(xs), max(ys) - min(ys))


def _axis_key_series(series: Sequence[Series],
                     points: Sequence[Tuple[str, float, float]]) -> List[Series]:
    """Two arrows in a free corner, showing the view's positive axes.

    OR-168 asks each view to draw the positive senses that lie in its plane, and
    a figure carries no arrow primitive, so they are polylines like everything
    else. Named from :data:`_PLANFORM_AXES` rather than spelled out here: the
    axis a view plots and the axis its key labels cannot then be two answers.
    """
    xs = [v for s in series for v in s.x] + [x for _l, x, _y in points]
    ys = [v for s in series for v in s.y] + [y for _l, _x, y in points]
    if not xs or not ys:
        return []
    width, height = max(xs) - min(xs), max(ys) - min(ys)
    reach = 0.10 * min(width or height, height or width)
    if reach <= 0:
        return []
    x0, y0 = min(xs) + 0.02 * width, min(ys) + 0.02 * height
    out: List[Series] = []
    for index, (dx, dy) in enumerate(((reach, 0.0), (0.0, reach))):
        arrow_x, arrow_y = _arrow(x0, y0, dx, dy)
        out.append(Series("Positive axes" if index == 0 else "",
                          arrow_x, arrow_y, "solid"))
    return out


def _engine_view_figure(project: Project, records: Sequence[_EngineRecord], *,
                        frame: str, key: str, title: str, view: str,
                        system: UnitSystem) -> Figure:
    """One of the three views: the airframe as entered, and the engines on it."""
    if not records:
        return Figure(key=key, title=title, absent_reason=(
            "the project enters no engine, so there is no installation to draw."))
    from ..derived_geometry import engine_thrust_segments

    scale, length_units = _length_channel(system)
    series, drawn = _airframe_series(project, frame, scale)
    points: List[Tuple[str, float, float]] = []
    # What to draw is ``engine_thrust_segments``' -- the same owner the
    # Configuration & Layout sketch asks, so the two cannot disagree about where
    # an engine's thrust line runs or how long an assumed one is (D-53.9). This
    # only projects it onto the view.
    segments = engine_thrust_segments(project)
    assumed_any = any(segment.assumed for segment in segments)
    for segment in segments:
        start = _oriented(frame, *_projected(frame, segment.start, scale))
        end = _oriented(frame, *_projected(frame, segment.end, scale))
        arrow_x, arrow_y = _arrow(start[0], start[1], end[0] - start[0],
                                  end[1] - start[1])
        series.append(Series(segment.label, arrow_x, arrow_y, "dashed"))
    for record in records:
        applied = _oriented(frame, *_projected(
            frame, record.cases[0].point if record.cases else record.engine.engine_cg,
            scale))
        points.append((f"{record.number}", applied[0], applied[1]))
    series += _axis_key_series(series, points)
    x_label, y_label = _PLANFORM_AXES[frame]
    outlines = (", ".join(drawn[:-1]) + " and " + drawn[-1]) if len(drawn) > 1 else (
        drawn[0] if drawn else "")
    caption = [
        f"{view}, to scale on equal axes."
        + (f" The airplane is drawn from {outlines} as the project enters them, "
           f"through the owners Section 2 and the configuration three-view draw "
           f"them with, so no shape here is this figure's own."
           if drawn else
           " The project enters no airframe outline this view can draw, so the "
           "engines are drawn alone; the loads and the stations above are "
           "unaffected, since neither is read from a drawn shape."),
        "Each arrow is the thrust line the torque and the thrust act about, "
        "pointing forward: an entered line is drawn between its two entered "
        "points, and an ASSUMED one from the propeller hub forward. Each "
        "numbered marker is that engine's application point -- the "
        "combined engine and propeller CG -- which is where every component in "
        "the table above acts; engines whose points coincide in this view share "
        "one marker, labelled with both numbers.",
        # The legend names each engine by number (#256); its designation is
        # stated here once rather than in every legend row.
        "; ".join(f"Engine {record.number} is the "
                  f"{record.engine.engine_designation or 'undesignated engine'}"
                  for record in records) + ".",
        f"The two arrows in the corner are the positive senses of this view's "
        f"axes, {x_label} and {y_label}, both in {length_units}. A moment is "
        "positive right-handed about its axis, so a positive torque about a "
        "thrust line is clockwise to somebody looking along it -- which is what "
        "the pilot does, and why the engine's own torque is signed that way.",
    ]
    if assumed_any:
        caption.append(
            "A thrust line marked ASSUMED is not entered geometry: its "
            "direction is the airplane's forward axis and its length is drawn, "
            "not stated. Enter the thrust line's two points to replace it.")
    caption.append("Nothing here is a load: no value is scaled and none carries "
                   "a safety factor.")
    return Figure(
        key=key, title=title,
        data=PlotData(f"{x_label} ({length_units})",
                      f"{y_label} ({length_units})", series,
                      points=points, points_label="Application points",
                      to_scale=True),
        caption=" ".join(caption))


def _projected(frame: str, point: Sequence[float],
               scale: float) -> Tuple[float, float]:
    """An airplane ``(x, y, z)`` point as the entered pair this frame plots."""
    x, y, z = (float(v) * scale for v in point)
    if frame == "water":
        return x, z
    if frame == "front":
        return y, z
    return x, y


# --------------------------------------------------------------------------- #
# The airplane three-view -- 2.1's pre-run views (design note 69 D-69.15)
# --------------------------------------------------------------------------- #
#: ``(frame, figure key, title, what the view is)`` in page order. The frames
#: are :data:`_PLANFORM_AXES`' own, as the Engine Mount views' are, so the two
#: drawings of the airplane in this document share their axes and their
#: outlines.
_AIRPLANE_VIEWS: Tuple[Tuple[str, str, str, str], ...] = (
    ("butt", "airplane_plan_view", "The airplane in plan view",
     "Looking down on the airplane"),
    ("water", "airplane_side_view", "The airplane in side view",
     "Looking at the left-hand side of the airplane"),
    ("front", "airplane_front_view", "The airplane in front view",
     "Looking aft, from ahead of the airplane"),
)

#: The control surfaces shaded in each frame: the frame their parent is a
#: shape in (D-69.15). In front view every parent is a line, so nothing is.
_CONTROLS_IN_FRAME: Dict[str, Tuple[str, ...]] = {
    "butt": ("aileron", "flap", "elevator"),
    "water": ("rudder",),
    "front": (),
}

#: Which of :data:`planform_tex.REGION_STYLES` each control takes. The two
#: fills tell the two controls of one parent apart (the aileron from the flap);
#: a control on another parent reuses the first, told apart by where it sits.
_CONTROL_FILL: Dict[str, int] = {"aileron": 0, "flap": 1, "elevator": 0,
                                 "rudder": 0}

def _view_point(frame: str, point: Sequence[float], scale: float,
                ) -> Tuple[float, float]:
    """An airplane ``(x, y, z)`` point on the frame's plotted axes."""
    return _oriented(frame, *_projected(frame, point, scale))


def _diameter_series(frame: str, label: str, centre: Sequence[float],
                     radius_in: float, scale: float, style: str,
                     *, edge_on_axis: str) -> Series:
    """A circle of ``radius_in`` about ``centre`` as this frame sees it.

    Face-on it is the circle; edge-on it is a line of the diameter through the
    centre along ``edge_on_axis`` (``"y"`` lateral, ``"z"`` vertical, ``"x"``
    along the airplane). A propeller disc lies across the thrust axis, so it
    is face-on in front view and a line elsewhere; a wheel lies in the plane
    of symmetry, so it is face-on in side view. The circle is the ground
    attitudes' own :func:`_circle`, so a wheel is drawn one way in both.
    """
    x, y, z = (float(v) for v in centre)
    if edge_on_axis == "":
        cx, cy = _view_point(frame, centre, scale)
        xs, ys = _circle(cx, cy, radius_in * scale)
        return Series(label, xs, ys, style, closed=True)
    offset = {"x": (radius_in, 0.0, 0.0), "y": (0.0, radius_in, 0.0),
              "z": (0.0, 0.0, radius_in)}[edge_on_axis]
    ends = [(x - offset[0], y - offset[1], z - offset[2]),
            (x + offset[0], y + offset[1], z + offset[2])]
    points = [_view_point(frame, p, scale) for p in ends]
    return Series(label, [p[0] for p in points], [p[1] for p in points], style)


def _view_engines(project: Project) -> List[EngineInput]:
    """The engines as the mount loads resolve them, else as entered.

    ``resolved_engines`` fills ``prop_cg`` from the propeller's mass item where
    the engine names one (the collapsed override, D-69.13); a selector that
    cannot resolve, or a half-entered wing the load-factor derive refuses
    (#122), leaves the typed values, which is all a pre-run drawing can read.
    """
    from ..modules.engine import resolved_engines

    try:
        return resolved_engines(project)
    # refusal: a pre-run drawing falls back to the entered engine rows
    except REFUSALS:
        return list(project.engines or [])


def _engine_view_series(project: Project, frame: str, scale: float,
                        ) -> Tuple[List[Series], bool, List[str], bool]:
    """The thrust lines and propeller discs in one view.

    Returns ``(series, any engine entered, engines whose disc is not drawn,
    any thrust line ASSUMED)``. The thrust lines are
    :func:`sloads.derived_geometry.engine_thrust_segments`' as the Engine Mount
    views draw them; the disc is a circle of ``prop_diameter_in`` about the
    resolved ``prop_cg``, face-on in front view and a line of that diameter
    through the propeller CG in side and plan view. No diameter or no
    propeller CG: no disc, and the engine is named.
    """
    from ..derived_geometry import engine_thrust_segments

    series: List[Series] = []
    segments = engine_thrust_segments(project)
    for segment in segments:
        start = _view_point(frame, segment.start, scale)
        end = _view_point(frame, segment.end, scale)
        arrow_x, arrow_y = _arrow(start[0], start[1], end[0] - start[0],
                                  end[1] - start[1])
        series.append(Series(segment.label, arrow_x, arrow_y, "dashed"))
    engines = _view_engines(project)
    undrawn: List[str] = []
    for index, engine in enumerate(engines, start=1):
        diameter = float(engine.prop_diameter_in or 0.0)
        if diameter <= 0 or not any(engine.prop_cg):
            undrawn.append(f"engine {index}")
            continue
        series.append(_diameter_series(
            frame, f"Engine {index} propeller disc", engine.prop_cg,
            diameter / 2.0, scale, "thick",
            edge_on_axis={"front": "", "water": "z", "butt": "y"}[frame]))
    return (series, bool(engines), undrawn,
            any(segment.assumed for segment in segments))


def _gear_view_series(project: Project, frame: str, scale: float,
                      ) -> Tuple[List[Series], List[str], List[str]]:
    """Each landing-gear leg in one view: ``(series, legs drawn, legs not)``.

    From ``geometry.landing_gear``, the single stored home of the legs (Step
    G6b): a strut from ``attach`` to the static axle ``(x, z)``, the wheel a
    circle of ``rolling_radius_in`` at the axle in side view and a line of
    the tyre's diameter elsewhere. In front and plan view the main wheels sit
    at ``+-tread_in/2`` and the nose wheel at its attach butt line, each strut
    drawn from the attach point to its wheel so the figure shows both points
    (owner ruling, note 69 Q7). A leg whose static axle is ``(0, 0)`` is not
    entered and is not drawn.
    """
    from .planform_tex import OUTLINE_STYLE

    gear = project.geometry.landing_gear if project.geometry else None
    series: List[Series] = []
    drawn: List[str] = []
    if gear is None:
        return series, drawn, ["the landing gear"]
    absent: List[str] = []
    tread = float(gear.tread_in)
    legs = (
        ("main", gear.main_gear, sorted({0.5 * tread, -0.5 * tread})),
        ("nose", gear.nose_gear, [float(gear.nose_gear.attach[1])]),
    )
    for name, leg, butt_lines in legs:
        axle_x, axle_z = (float(v) for v in leg.axle_static)
        if not (axle_x or axle_z):
            absent.append(f"the {name} gear")
            continue
        attach = tuple(float(v) for v in leg.attach)
        radius = float(leg.rolling_radius_in)
        # In side view both main wheels project onto one; the leg is one
        # strut and one wheel there, drawn at the attach butt line.
        wheels = ([(axle_x, attach[1], axle_z)] if frame == "water"
                  else [(axle_x, b, axle_z) for b in butt_lines])
        label = f"{name.capitalize()} gear"
        for wheel in wheels:
            strut = [_view_point(frame, attach, scale),
                     _view_point(frame, wheel, scale)]
            series.append(Series(label, [p[0] for p in strut],
                                 [p[1] for p in strut], OUTLINE_STYLE))
            label = ""
            if radius > 0:
                series.append(_diameter_series(
                    frame, "", wheel, radius, scale, "thick",
                    edge_on_axis={"water": "", "front": "z", "butt": "x"}[frame]))
        drawn.append(f"the {name} gear")
    return series, drawn, absent


def _airplane_view_figure(project: Project, *, frame: str, key: str,
                          title: str, view: str, system: UnitSystem) -> Figure:
    """One of the three pre-run views of the airplane (note 69 D-69.15).

    Everything drawn comes from an owner Section 2 or Section 10 already
    reads -- the fuselage outline and centre line, the wing and tail
    polylines, the control-surface resolver, the thrust-line owner, the
    engine resolver and the gear slice -- so this figure and those sections
    cannot disagree about where the airplane is. What is not entered is left
    out and named in the caption; nothing is assumed in its place.
    """
    from ..derived_geometry import CENTRELINE_ENTERED, fuselage_centreline
    from ..tail_geometry import CONTROL_PARENT
    from .planform_tex import REGION_STYLES

    scale, length_units = _length_channel(system)
    series, drawn = _airframe_series(project, frame, scale, entered_tails=True)
    absent = [name for name in ("the fuselage", "the wing",
                                "the horizontal tail", "the vertical tail")
              if name not in drawn]

    # The fuselage centre line, side view only, and only where every section
    # enters its ``z_centre``: a defaulted line is the body-drag waterline
    # assumption, which this figure will not draw as geometry.
    if frame == "water" and "the fuselage" in drawn:
        centreline = fuselage_centreline(project)
        if centreline is not None and centreline.basis == CENTRELINE_ENTERED:
            points = [_oriented(frame, x * scale, z * scale)
                      for x, z in centreline.points]
            series.append(Series("Fuselage centre line", [p[0] for p in points],
                                 [p[1] for p in points], "dashed"))
            drawn.append("the fuselage centre line")
        else:
            absent.append("the fuselage centre line (no z_centre per section)")

    # The control surfaces, each in the frame its parent is a shape in, through
    # the D-54.1 resolver the planform figures read; the hinge line where one is
    # entered (D-69.16).
    controls: List[str] = []
    hinged: List[str] = []
    geometry = project.geometry
    for name in _CONTROLS_IN_FRAME[frame]:
        parent = geometry.by_name(CONTROL_PARENT[name]) if geometry else None
        mirror = frame == "butt" and bool(parent is not None and parent.symmetric)
        region = _outline_series(project, name, REGION_STYLES[_CONTROL_FILL[name]],
                                 mirror, frame, scale)
        if not region:
            # Named only where its parent is drawn: an absent parent is already
            # named, and its controls are not a second absence.
            if parent is not None:
                absent.append(f"the {_REGION_NAMES[name].lower()}")
            continue
        series += region
        controls.append(_REGION_NAMES[name].lower())
        hinge = _hinge_series(project, name, mirror, frame, scale)
        if hinge:
            series += hinge
            hinged.append(_REGION_NAMES[name].lower())

    engine_series, any_engine, discs_undrawn, assumed_any = _engine_view_series(
        project, frame, scale)
    series += engine_series
    if not any_engine:
        absent.append("the engines")
    gear_series, gear_drawn, gear_absent = _gear_view_series(project, frame, scale)
    series += gear_series
    absent += gear_absent

    if not series:
        return Figure(key=key, title=title, absent_reason=(
            "the project enters no geometry this view can draw: no fuselage "
            "outline, no wing or tail polylines, no engine and no landing gear."))
    series += _axis_key_series(series, [])
    x_label, y_label = _PLANFORM_AXES[frame]

    if any_engine:
        drawn.append("the engines")
    drawn += gear_drawn
    caption = [
        f"{view}, to scale on equal axes, drawn from what is entered -- "
        f"{_joined(drawn)} -- through the owners Section 2 and the Engine "
        "Mount views read them with, so no shape here is this figure's own.",
    ]
    if controls:
        caption.append(
            f"The {_joined(controls)} {'is' if len(controls) == 1 else 'are'} "
            "shaded on the parent surface.")
        if hinged:
            caption.append(f"The hinge line of the {_joined(hinged)} is entered "
                           "and drawn dashed.")
        unhinged = [c for c in controls if c not in hinged]
        if unhinged:
            caption.append(f"The hinge line of the {_joined(unhinged)} is not "
                           "entered, so none is drawn.")
    if any_engine:
        disc_where = {
            "front": "a circle of the entered propeller diameter about the "
                     "propeller CG",
            "water": "a vertical line of the entered propeller diameter "
                     "through the propeller CG",
            "butt": "a lateral line of the entered propeller diameter through "
                    "the propeller CG",
        }[frame]
        caption.append(
            "Each dashed arrow is an engine's thrust line, pointing forward; "
            f"each propeller disc is {disc_where}.")
        if discs_undrawn:
            caption.append(
                f"No propeller disc is drawn for {_joined(discs_undrawn)}: the "
                "propeller diameter or the propeller CG is not entered.")
        if assumed_any:
            caption.append(
                "A thrust line marked ASSUMED is not entered geometry: its "
                "direction is the airplane's forward axis and its length is "
                "drawn, not stated. Enter the thrust line's two points to "
                "replace it.")
    if gear_drawn:
        caption.append(
            "Each landing-gear leg is a strut from its attachment point to its "
            "static axle, with the wheel of its rolling radius there"
            + ("." if frame == "water" else
               "; the main wheels sit at half the tread either side of the "
               "centre plane and the nose wheel at its attachment butt line, "
               "so both the trunnion and the wheel are shown."))
    if absent:
        caption.append(f"Not entered, so not drawn: {_joined(absent)}.")
    caption.append(
        "The rectangular tail sketch of the configuration module is not a "
        "source of this figure: a tail is drawn from its entered leading- and "
        "trailing-edge polylines or not at all.")
    caption.append(
        f"The two arrows in the corner are the positive senses of this view's "
        f"axes, {x_label} and {y_label}, both in {length_units}.")
    caption.append("Nothing here is a load: no value is scaled and none carries "
                   "a safety factor.")
    return Figure(
        key=key, title=title,
        data=PlotData(f"{x_label} ({length_units})",
                      f"{y_label} ({length_units})", series, to_scale=True),
        caption=" ".join(caption))



#: The three frames of the mass three-view (#388), in the airplane three-view's
#: order: ``(frame, figure key, title, viewpoint)``.
_MASS_VIEWS: Tuple[Tuple[str, str, str, str], ...] = (
    ("butt", "mass_plan_view", "The mass in plan view",
     "Looking down on the airplane"),
    ("water", "mass_side_view", "The mass in side view",
     "Looking at the left-hand side of the airplane"),
    ("front", "mass_front_view", "The mass in front view",
     "Looking aft, from ahead of the airplane"),
)


#: The legend entry the loadings' CG markers are drawn under, in every frame.
_CG_POINTS_LABEL = "CG of each loading of record"


def _mass_view_figure(project: Project, *, frame: str, key: str,
                      title: str, view: str, system: UnitSystem) -> Figure:
    """One frame of the mass three-view (#388): every weight-data-base row as
    a bubble whose area is its weight, on the airframe the airplane three-view
    draws, with the CG of each loading of record (design note 70) marked and
    the structural CG limits shown where the station axis lies in the frame.

    Marker shape by loading kind (:data:`_ITEM_KINDS`, the rule the retired
    item-station figure carried): *when* a row is aboard is the first thing a
    mass at an extreme station has to be read against. The airframe is drawn
    through the same owners as the three-view, so a row outside the body
    (``mass_item_outside_body``) is something a reader sees. Engines and
    gear are not drawn as geometry here -- they are rows of the data base,
    and drawing them twice would put two marks where there is one mass.
    """
    from ..validation import wtenv_cg_limits
    from .content import _EXTRA_DIMENSIONS, _ITEM_KINDS

    faults = tank_faults(project, in_use=True)
    if faults:
        return Figure(key=key, title=title, absent_reason="; ".join(faults))
    items = list(weight_rows(project))
    if not items:
        return Figure(key=key, title=title, absent_reason=(
            "this airplane has no itemized weight data base, so there is no "
            "mass to place on the airframe"))
    scale, length_units = _length_channel(system)
    mass_units = "kg" if system is UnitSystem.SI else "lb"
    mass_f = 1.0 if system is UnitSystem.IMPERIAL else _EXTRA_DIMENSIONS["mass"][0]

    series, drawn = _airframe_series(project, frame, scale, entered_tails=True)
    airframe_named = list(drawn)

    kinds: List[str] = []
    for value, name, style in _ITEM_KINDS:
        rows = [i for i in items if str(getattr(i.kind, "value", i.kind)) == value]
        if not rows:
            continue
        pts = [_view_point(frame, (i.x, i.y, i.z), scale) for i in rows]
        series.append(Series(
            name, [p[0] for p in pts], [p[1] for p in pts], style=style, marker=True,
            labels=[f"{i.name}: {format_value(i.weight_lb * mass_f, mass_units)} {mass_units}"
                    + (f", {i.component.value}" if i.component is not None else "")
                    for i in rows],
            sizes=[i.weight_lb * mass_f for i in rows]))
        kinds.append(name.lower())

    # The CG of every loading of record, and the ceiling, flagged (note 70):
    # labelled markers in side view, where the station axis spreads them;
    # in plan and front view every case sits on the centre plane within a
    # few inches of the others, and twelve labels on one spot are a smudge,
    # so there the CGs are one unlabelled marker series under the same name.
    points: List[Tuple[str, float, float]] = []
    rows_cg = list(project.mass.cases) if project.mass is not None else []
    cg_marks = [("database ceiling" if row.ceiling else row.name,
                 *_view_point(frame, (row.cg_x, row.cg_y, row.cg_z), scale)) for row in rows_cg]
    if frame == "water":
        points = cg_marks
    elif cg_marks:
        series.append(Series(_CG_POINTS_LABEL, [m[1] for m in cg_marks], [m[2] for m in cg_marks],
                             "mark=diamond*", marker=True, labels=[m[0] for m in cg_marks]))

    # The structural CG limits, where the station axis lies in this frame: a
    # pair of reference lines in side view, a band across the span in plan.
    vlines: List[Tuple[str, float]] = []
    limits = wtenv_cg_limits(project)
    limits_drawn = False
    if limits is not None and frame in ("water", "butt"):
        fwd, aft = (v * scale for v in limits)
        if frame == "water":
            vlines = [("fwd CG limit", fwd), ("aft CG limit", aft)]
        else:
            xs = [v for s in series for v in s.x]
            lo, hi = (min(xs), max(xs)) if xs else (-1.0, 1.0)
            series.append(Series("Structural CG limits", [lo, hi, hi, lo], [fwd, fwd, aft, aft],
                                 "densely dotted", closed=True))
        limits_drawn = True

    x_label, y_label = _PLANFORM_AXES[frame]
    caption = [
        f"{view}, to scale on equal axes: every row of the weight data base at "
        "its entered station, butt line and waterline, drawn as a bubble whose "
        f"area is its weight ({mass_units}), with the marker shape saying when "
        f"the row is aboard ({_joined(kinds)}).",
    ]
    if airframe_named:
        caption.append(f"The airframe behind it -- {_joined(airframe_named)} -- is "
                       "drawn through the owners the airplane three-view reads, so "
                       "a mass outside the body is seen here, not only warned.")
    else:
        caption.append("No airframe is drawn: the project enters no fuselage "
                       "outline, wing or tail polylines.")
    if cg_marks:
        caption.append("Each diamond is the centre of gravity of one loading of "
                       "record (one per weight and centre-of-gravity case); the "
                       "database ceiling -- every row aboard at once, a loading only "
                       "when the data base sums to one -- is among them"
                       + (", labelled." if frame == "water" else
                          ", unlabelled here: the cases are named in the side view, "
                          "where the station axis spreads them."))
    if limits_drawn:
        caption.append("The structural forward and aft CG limits are "
                       + ("the two dotted reference lines." if frame == "water"
                          else "the dotted band across the span."))
    caption.append("Nothing here is a load: no value is scaled and none carries "
                   "a safety factor.")
    return Figure(
        key=key, title=title,
        data=PlotData(f"{x_label} ({length_units})", f"{y_label} ({length_units})",
                      series, points=points, vlines=vlines, to_scale=True,
                      points_label=_CG_POINTS_LABEL),
        caption=" ".join(caption))

# --- the section ------------------------------------------------------------- #
def _engine_mount(project: Project, results: Mapping[str, Optional[ModuleResult]],
                  *, system: UnitSystem, plan: Sequence[SectionPlan]) -> Section:
    """Section 10 -- Engine Mount Loads, in its two subsections (note 44 §20)."""
    records = _engine_records(project, results)
    if not records:
        return Section("", absent_reason=(
            "the engine mount loads were not produced for this project: no "
            "engine is entered, or the powers and torques the conditions are "
            "computed from are missing."))
    figures = engine_view_figures(project, system=system, results=results)
    inputs = _engine_inputs(records, system=system, plan=plan)
    return Section("", body=[
        "This section states the engine mount loads: what they were computed "
        "from, where they act, and all six components of each at its point of "
        "application. Every case is LIMIT with its safety factor stated and "
        "applied nowhere.",
    ], subsections=[
        replace(inputs, title="Input data", figures=figures),
        replace(_engine_cases_section(records, system=system),
                title="Critical cases"),
    ])


# --------------------------------------------------------------------------- #
# Section 11 -- One Engine Inoperative (note 44 §21)
# --------------------------------------------------------------------------- #
#: The 23.367(b) delay, quoted rather than recomputed: the regulation allows no
#: corrective action earlier than two seconds after the failure, and every figure
#: in 11.3 marks it because a transient plotted without its events is a curve
#: rather than a result (OR-177).
_OEI_DELAY_S = CORRECTIVE_DELAY_S

_OEI_SIGN = (
    "A fin is one surface, and failing the port engine loads it the opposite way "
    "to failing the starboard one. Every case below is therefore signed: the load "
    "is positive to starboard, so an engine at positive butt line produces a "
    "negative fin load and the reverse. The original analysis marched one engine "
    "and reported a magnitude, which is why the sign is stated here rather than "
    "assumed -- an envelope that saw one sense only would size the fin for half "
    "the cases it has to carry."
)

_OEI_TRANSIENT = (
    "This is the only time-marching analysis in this document. Every other "
    "condition is a state of the airplane; this one is an event, integrated from "
    "the failure through the delay the regulation allows the pilot, the rudder "
    "travel and the recovery. The loads reported are the peak of that march and "
    "the instant they occur at is stated with them."
)


def _oei_cases(project: Project) -> List["VtailCase"]:
    """Every 23.367 case the module produces, recovered or not.

    Read from the module's own enumeration rather than from its ``ModuleResult``:
    the section states the march's *events* -- when corrective action began, when
    the peak fell -- and a published scalar cannot carry them. OR-6 is not
    strained by this, because nothing here is derived: the peak instant is the
    module's own pick, and the loads printed are the module's own values.
    """
    from ..modules.one_engine_out import _vtail_cases

    try:
        return list(_vtail_cases(project))
    # refusal: no OEI cases; the section states ONENGOUT's refusal
    except (MissingInputError, ValueError, ZeroDivisionError, KeyError, IndexError):
        return []


def _oei_refusal(project: Project) -> str:
    """The module's own words for why it will not march this airplane.

    Printed instead of a generic absence, because the refusals are not
    interchangeable: a turbofan installation is refused on coverage grounds --
    the thrust and windmill terms are propeller relations and a fan's asymmetry
    would be *understated*, not approximated -- and telling that reader their
    inputs were incomplete would send them to fix something that is not wrong.
    """
    from ..modules.one_engine_out import _vtail_cases

    try:
        _vtail_cases(project)
    except MissingInputError as exc:
        return str(exc).replace("one_engine_out: ", "").replace(
            "one_engine_out ", "the analysis ")
    except (ValueError, ZeroDivisionError, KeyError, IndexError) as exc:
        return str(exc)
    return ""


def _oei_engine_number(index: int) -> str:
    """The engine number this document prints for position ``index`` (#231).

    One engine, one number: section 10's input table heads its columns
    "Engine 1 / Engine 2" from the same entered order, and the module's own
    case labels mint " (engine 1)" from it, so every use is 1-based and the
    0-based position never reaches the page.
    """
    return str(index + 1)


def _oei_input_table(project: Project, cases: Sequence["VtailCase"],
                     system: UnitSystem) -> Optional[Table]:
    """What the simulation was run from, one row per failed engine."""
    u = Units(system)
    seen: Dict[int, "VtailCase"] = {}
    for fc in cases:
        seen.setdefault(fc.engine_index, fc)
    engines = project.engines or []
    rows = []
    for index, fc in sorted(seen.items()):
        name = ""
        if 0 <= index < len(engines):
            name = engines[index].engine_designation or ""
        c = fc.inputs
        rows.append([
            f"{_oei_engine_number(index)}{(' — ' + name) if name else ''}",
            # The march runs on the magnitude and publishes the side through
            # ``sense`` (+1 for a starboard engine since design note 66), so
            # the entered, signed butt line is recovered from the module's own
            # side owner rather than printed unsigned -- two rows that differ
            # only in the sign of this cell are inputs producing opposite-sign
            # fin loads (#231).
            u.plain(fc.sense * c.bleng, "length"),
            format_value(c.maxhp, "hp"),
            u.plain(c.dia_ft * 12.0, "length"),
        ])
    if not rows:
        return None
    return Table(
        title="One-engine-inoperative input data",
        columns=["Failed engine", f"Butt line ({u.label('length')})", "Max SHP",
                 f"Propeller diameter ({u.label('length')})"],
        rows=rows,
        note=("Every entered engine whose failure produces a yawing moment is "
              "marched in turn (design note 44 OR-173); an engine on the "
              "centreline has no arm and is not. The butt line is signed, "
              "positive to starboard, because which side the failed engine "
              "sits on sets the sign of its fin loads. "
              "Max SHP is the take-off or max-continuous shaft "
              "power, per the input slice's selector."))


def _oei_state_table(project: Project, cases: Sequence["VtailCase"],
                     system: UnitSystem) -> Optional[Table]:
    """The airplane each delivered march was flown with: its loading, CG and inertia."""
    if not cases:
        return None
    u = Units(system)
    i_scale, i_units = _scalar_channel("slug-ft^2", system)
    marched = max(fc.loadings_marched for fc in cases)
    sources = "; ".join(dict.fromkeys(fc.inertia for fc in cases))
    lost = [f"{fc.case_id} at {', '.join(fc.not_recovered_at)}" for fc in cases
            if fc.recovered and fc.not_recovered_at]
    entered = bool(project.one_engine_out and project.one_engine_out.xcg_in)
    from ..modules.one_engine_out import substitutes

    subs = substitutes(cases)
    held = {fc.case_id for fc, _ in subs}
    bare = [fc.case_id for fc in cases
            if fc.recovered and not fc.derivable and fc.case_id not in held]
    if subs or bare:
        deck = ("The exported deck assembles each case at the same loading, except "
                "where the itemized weights cannot produce it: there "
                + ", ".join([f"{alt.case_id} stands in for {fc.case_id}" for fc, alt in subs]
                            + ([f"no case of the deck covers {', '.join(bare)}"] if bare else []))
                + ".")
    elif any(not fc.mass_case for fc in cases):
        deck = "The exported deck assembles each case at the heaviest FLIGHT loading."
    else:
        deck = "The exported deck assembles each case at the same loading."
    if entered:
        deck += " It does so at that loading's own CG, not the entered one."
    return Table(
        title="Airplane state of each case",
        columns=["Case ID", "Loading", f"CG station ({u.label('length')})", f"IZZ ({i_units})"],
        rows=[[fc.case_id, fc.mass_case or "entered", u.plain(fc.inputs.xcg, "length"),
               _scalar_cell(fc.inputs.izz, i_scale, "slug-ft^2")] for fc in cases],
        note=((f"Each case is marched at every one of the {marched} FLIGHT loadings, with that "
               f"loading's own yaw inertia and {'the entered CG' if entered else 'CG'}, and the "
               "loading with the largest fin load is "
               "delivered. " if marched > 1 else "")
              + f"The yaw inertia is from {sources}. "
              + ("It differs from the item-by-item value under Weight and Mass Properties, "
                 "which takes a wing or body row as a point with its entered inertia. "
                 if marched > 1 else "")
              + deck
              + (f" The yaw did not recover in {'; '.join(lost)}: that loading sets no load "
                 "and is referred to stability and control." if lost else "")))


def _oei_substitute_table(cases: Sequence["VtailCase"], system: UnitSystem) -> Optional[Table]:
    """The engine-out substitutes against the cases they stand in for (note 88 D-88.5)."""
    from ..modules.one_engine_out import substitutes

    u = Units(system)
    rows = []
    for fc, alt in substitutes(cases):
        sf = fc.load_case.safety_factor
        was, now = (c.sense * c.summary.max_tail_load_lb for c in (fc, alt))
        rows.append([fc.case_id, fc.mass_case, alt.case_id, alt.mass_case,
                     *(u.load(v, "force", sf) for v in (was, now, now - was)), sf_cell(sf)])
    if not rows:
        return None
    return Table(
        title="Substitute one-engine-out cases (LIMIT)",
        columns=["For case", "Its loading", "Substitute", "Substitute's loading",
                 f"Fin load ({u.ult_label('force')})", "Substitute value", "Difference", "SF"],
        rows=rows,
        note=("The itemized weights cannot produce the loading of the cases in the first column, "
              "so no balanced airplane case can carry them. The substitute is the largest fin "
              "load over the loadings they can produce, and stands in for it in the solver deck."))


def _oei_timing_table(cases: Sequence["VtailCase"]) -> Optional[Table]:
    """The transient's own constants -- the schedule the march is run on. The
    fuel-flow cases' schedule leads; the 23.367(a)(2) case's own decay and step,
    and a pilot feather when one is entered, follow (design note 74)."""
    if not cases:
        return None
    c = next((fc.inputs for fc in cases if not fc.load_case.mech_failure), cases[0].inputs)
    mech = next((fc.inputs for fc in cases if fc.load_case.mech_failure), None)
    rows = [
        ["Corrective action delay", format_value(_OEI_DELAY_S, "s"), "s",
         "14 CFR 23.367(b): no earlier than 2 s after the failure."],
        ["Thrust decay time", format_value(c.time2decay, "s"), "s",
         "The failed engine's thrust ramps to zero over this time."],
        ["Windmill drag build-up", format_value(c.time2drag, "s"), "s",
         "Windmilling drag reaches full value by this time and holds, until "
         "the pilot feathers."],
        ["Rudder travel time", format_value(c.inctimerud, "s"), "s",
         "Full rudder is reached this long after corrective action begins."],
        ["Maximum rudder deflection", format_value(c.defl_rud_max, "deg"), "deg",
         "The rudder throw the recovery is flown with."],
        ["Integration step", format_value(c.dt, "s"), "s",
         "Time step of the march."],
        ["Simulation bound", format_value(60.0, "s"), "s",
         "A case that has not recovered by here is reported uncontrollable."],
    ]
    if c.feather_travel_s is not None:
        rows.append(["Feather travel time", format_value(c.feather_travel_s, "s"), "s",
                     "The pilot starts the feather at the 2 s delay (an assumption); "
                     "the drag falls to the feathered propeller's (Torenbeek G-83) "
                     "over this time. Not on the 23.367(a)(2) case."])
    if mech is not None:
        rows.append(["23.367(a)(2) thrust decay", format_value(mech.time2decay, "s"), "s",
                     "The mechanical failure's own decay (Lomax p151, 0.02-0.10 s), "
                     "marched at a step of at most half of it."])
    return Table(
        title="Yaw transient schedule",
        columns=["Quantity", "Value", "Units", "Basis"],
        rows=rows,
        note=("The schedule is the fuel-flow cases'; the 23.367(a)(2) case "
              "differs only by its own decay and step, and takes no feather. "
              "Each case is swept over its speed range and delivered at the "
              "speed with the largest fin load, which its basis states."))


def _oei_case_list_table(cases: Sequence["VtailCase"]) -> Optional[Table]:
    """Every case assessed, with its regulation, its factor and its outcome."""
    rows = []
    for fc in cases:
        rows.append([
            fc.case_id,
            _oei_engine_number(fc.engine_index),
            fc.case_label,
            stated_paragraph(fc.load_case),
            format_value(fc.inputs.v_kt, "kt(EAS)"),
            format_value(fc.inputs.alt_ft, "ft"),
            format_value(fc.load_case.safety_factor),
            "recovered" if fc.recovered else "NOT recovered",
        ])
    if not rows:
        return None
    return Table(
        title="Load cases assessed",
        columns=["Case ID", "Engine", "Case", "FAR", "V (kt EAS)", "Altitude (ft)",
                 "SF", "Outcome"],
        rows=rows,
        status_column="Outcome",
        note=("Each case is considered over a speed range and evaluated at its "
              "critical (high) end, because the tail load grows with dynamic "
              "pressure. VC and VD are flown at the shoulder altitude unless another is entered; the low "
              "end -- the minimum control speed, or the stall speed standing in "
              "for it where none is entered -- at the take-off altitude, because "
              "minimum control is a take-off condition. "
              "The factor is the one stated for the case's load type, not for "
              "the speed: 23.367(a)(2) classifies its loads as ULTIMATE, with no "
              "further factor prescribed, while every case beside it is LIMIT "
              "(design note 44 OR-176). The SF column states each. No load in "
              "this section has been multiplied by a factor. A case marked NOT recovered "
              "is reported in full and is excluded from the design envelope -- "
              "see the note below the load table."))


def _oei_load_table(cases: Sequence["VtailCase"], system: UnitSystem) -> Optional[Table]:
    """The peak fin load of every case, with the state that produced it."""
    u = Units(system)
    rows = []
    for fc in cases:
        s = fc.summary
        rows.append([
            fc.case_id,
            _oei_engine_number(fc.engine_index),
            fc.case_label,
            u.plain(fc.sense * s.lt25_at_peak_lb, "force"),
            u.plain(fc.sense * s.lt50_at_peak_lb, "force"),
            u.plain(fc.sense * s.max_tail_load_lb, "force"),
            format_value(fc.peak.time, "s"),
            format_value(fc.load_case.safety_factor),
        ])
    if not rows:
        return None
    force = u.label("force")
    # Eight columns, and the thrust, the windmill drag and the yaw rate are not
    # among them: they are the transient's own outputs and are tabulated with it
    # in the next subsection. Eleven columns here would not set upright and the
    # renderer turned the page -- the same trade OR-163 made one section back,
    # and the same conclusion: this table is the *loads*, and the forcing that
    # produced them belongs beside the march that applied it.
    return Table(
        title="Critical one-engine-inoperative fin loads (LIMIT)",
        columns=["Case ID", "Engine", "Case",
                 f"LT25 ({force})", f"LT50 ({force})", f"Total ({force})",
                 "t at peak (s)", "SF"],
        rows=rows,
        note=("Every load is LIMIT and states the safety factor 14 CFR 23.303 "
              "prescribes for its condition, which is applied to none of them. "
              "LT25 is the angle-of-attack load at the 25 % MAC station and LT50 "
              "the camber and rudder load at the 50 % MAC station; the two are "
              "read at the single instant of greatest total load, stated beside "
              "them, rather than each at its own maximum -- which would combine "
              "two instants the airplane never occupies. " + _OEI_SIGN))


def _oei_response_table(cases: Sequence["VtailCase"], system: UnitSystem) -> Optional[Table]:
    """What the march produced: the forcing, the yaw it made and the recovery.

    Split out of the load table, which could not carry eleven columns upright.
    These are the transient's outputs rather than the fin's loads, so they read
    better beside the figures than beside the loads in any case.
    """
    u = Units(system)
    force = u.label("force")
    rows = []
    for fc in cases:
        s = fc.summary
        rows.append([
            fc.case_id,
            fc.case_label,
            format_value(fc.inputs.v_kt, "kt(EAS)"),
            u.plain(s.thrust_lb, "force"),
            u.plain(s.windmill_drag_lb, "force"),
            format_value(s.max_yaw_rate_deg_s, "deg/s"),
            format_value(s.time_to_recovery_s, "s") if s.recovered else "not recovered",
        ])
    if not rows:
        return None
    return Table(
        title="Yaw transient response",
        columns=["Case ID", "Case", "V (kt EAS)", f"Live-engine thrust ({force})",
                 f"Windmill drag ({force})", "Max yaw rate (deg/s)",
                 "Time to recovery (s)"],
        rows=rows,
        status_column="Time to recovery (s)",
        note=("The live engine's thrust and the failed engine's windmilling drag "
              "are the two terms of the yawing moment, acting about the failed "
              "engine's butt line. The yaw rate is the peak of the march. A case "
              "that states 'not recovered' reached the 60 s simulation bound "
              "with the yaw still building; see the note in the previous "
              "subsection for what follows from that. The thrust and the drag "
              "are LIMIT; the safety factor of each case is stated in the fin "
              "load table of the previous subsection and is applied to "
              "neither."))


def _oei_figures(cases: Sequence["VtailCase"], system: UnitSystem
                 ) -> Tuple[List[Figure], List["VtailCase"]]:
    """Two figures per case: the yaw response, and the loads that recovered it."""
    from ..modules.one_engine_out import simulate

    u = Units(system)
    out: List[Figure] = []
    # One engine's marches are plotted, not every engine's. On a symmetric
    # installation the second engine's transient is the first's mirrored, and six
    # more axes carrying the same curves with the signs flipped is six pages that
    # tell the reader nothing new. The *loads* are not deduplicated -- both
    # engines' cases are in the table above and in the fin's envelope, with their
    # own IDs and their own senses (OR-173) -- because a load is a deliverable and
    # a figure is an illustration of one. Where an installation is **not**
    # symmetric the marches differ, the magnitude test below fails, and that
    # engine is plotted too: the saving is claimed only where it is real.
    plotted: List["VtailCase"] = []
    mirrored = 0
    for fc in cases:
        twin = next((q for q in plotted
                     if q.load_case.label == fc.load_case.label
                     and math.isclose(q.summary.max_tail_load_lb,
                                      fc.summary.max_tail_load_lb, rel_tol=1e-9)
                     and math.isclose(q.summary.time_to_recovery_s,
                                      fc.summary.time_to_recovery_s, rel_tol=1e-9)), None)
        if twin is None:
            plotted.append(fc)
        else:
            mirrored += 1
    for fc in plotted:
        rows, _ = simulate(fc.inputs)
        if not rows:
            continue
        t = [r.time for r in rows]
        tag = f"{fc.case_label}, engine {_oei_engine_number(fc.engine_index)}"
        key = f"oei-{fc.case_id.lower()}"
        marks = [("23.367(b) delay", _OEI_DELAY_S),
                 ("Peak load", fc.peak.time)]
        out.append(Figure(
            key=f"{key}-yaw", family="oei_yaw",
            title=f"Yaw response — {tag} ({fc.case_id})",
            data=PlotData(
                x_label="Time (s)", y_label="Yaw angle (deg), rate (deg/s), rudder (deg)",
                # Signed in the airplane's frame, as the fin load beside it is
                # (#321): the march's own angles are magnitudes toward the
                # failed engine. Yaw reads in SELECT's beta sense (nose to port
                # positive, ``beta_deg = -sense * theta``), the rudder in its
                # own (+ loads the fin +y, CONVENTIONS.md §1).
                series=[Series("Yaw angle", t, [-fc.sense * r.theta for r in rows]),
                        Series("Yaw rate", t, [-fc.sense * r.theta_dot for r in rows],
                               style="dashed"),
                        Series("Rudder deflection", t,
                               [fc.sense * r.rudder_deg for r in rows],
                               style="dotted")],
                vlines=marks),
            caption=("The airplane yaws under the asymmetry until the rudder "
                     "takes effect. Yaw angle and rate are positive nose to "
                     "port; the rudder is positive in the sense that loads the "
                     "fin to starboard, the sense of the fin load in the next "
                     "figure. " + ("The march reached the 60 s bound "
                     "without the yaw returning through zero: this case did not "
                     "recover." if not fc.recovered else
                     f"Recovery is complete at {format_value(fc.summary.time_to_recovery_s, 's')} s."))))
        out.append(Figure(
            key=f"{key}-load", family="oei_load",
            title=f"Fin load — {tag} ({fc.case_id})",
            data=PlotData(
                x_label="Time (s)", y_label=f"Fin load ({u.label('force')}, LIMIT)",
                series=[Series("LT25 (angle of attack)", t,
                               [u.plain_value(fc.sense * r.lt25, "force") for r in rows]),
                        Series("LT50 (camber and rudder)", t,
                               [u.plain_value(fc.sense * r.lt50, "force") for r in rows],
                               style="dashed"),
                        Series("Total", t,
                               [u.plain_value(fc.sense * r.lt, "force") for r in rows],
                               style="thick")],
                vlines=marks),
            caption=(f"The peak total load falls at "
                     f"t = {format_value(fc.peak.time, 's')} s. "
                     + (f"{stated_paragraph(fc.load_case)} classifies this case's "
                        "loads as ULTIMATE; it states SF "
                        f"{format_value(fc.load_case.safety_factor)}, applied nowhere."
                        if load_types.get(fc.load_case.load_type).load_class
                        == load_types.ULTIMATE else
                        "This case is LIMIT at SF "
                        f"{format_value(fc.load_case.safety_factor)}, stated and "
                        "applied nowhere."))))
    return out, plotted


def _one_engine_out(project: Project,
                    results: Mapping[str, Optional[ModuleResult]],  # noqa: ARG001
                    *, system: UnitSystem, plan: Sequence[SectionPlan]) -> Section:
    """Section 11 -- One Engine Inoperative, in its three subsections (note 44 §21)."""
    cases = _oei_cases(project)
    if not cases:
        refusal = _oei_refusal(project)
        return Section("", absent_reason=(
            f"the one-engine-inoperative transient was not produced for this "
            f"project — {refusal}" if refusal else
            "the one-engine-inoperative transient was not produced for this "
            "project: the engine, vertical-tail or speed data the march is run "
            "from are incomplete."))
    excluded = [fc for fc in cases if not fc.recovered]
    vtail_ref = section_ref(plan, "vtail_loads")

    envelope = [
        f"The cases below are fin design conditions and are carried as such: "
        f"every recovered case joins the vertical tail's critical set in "
        f"{vtail_ref}, is distributed along the chord and the span with the other "
        f"fin conditions, appears station by station in "
        f"{appendix_ref(VTAIL_LOAD_STATIONS)}, and is written into the exported "
        f"deck. This section is where the transient that produced them is "
        f"stated; it is not a separate set of loads.",
    ]
    if excluded:
        names = ", ".join(f"{fc.case_id} ({fc.load_case.label}, engine "
                          f"{_oei_engine_number(fc.engine_index)})"
                          for fc in excluded)
        envelope.append(
            f"{len(excluded)} case(s) are EXCLUDED from that envelope: "
            f"{names}. The march bounds itself at 60 s and these did not "
            f"recover within it, so the load reported is where the integration "
            f"stopped rather than a peak the airplane reached and came back "
            f"from. A number at the simulation bound is not a design load. These "
            f"cases are referred to the stability and control discipline for "
            f"assessment — whether the finding is the model, the speed, or a "
            f"real minimum-control-speed limit is not a question this analysis "
            f"answers — and until it is settled they reach no envelope, no load "
            f"distribution, no appendix and no exported deck. They are printed "
            f"here in full because suppressing them would hide that the case ran.")
    envelope.append(
        "The fin's own lateral inertia is not applied to these cases. A 23.367 "
        "condition is a transient and names no point on the manoeuvre envelope, "
        "so it carries no case weight, and the lateral load factor the fin's mass "
        "would be accelerated by is zero. That inertia *relieves* the air load — "
        "by 0.7 to 1.8 per cent on the shipped examples — so its absence is "
        "conservative, and it is stated here rather than obtained by inventing a "
        "weight the condition does not have.")

    inputs = Section("", body=[
        _OEI_TRANSIENT,
        "The analysis fails one engine at a time and integrates the yaw that "
        "follows: the live engine's thrust and the failed engine's windmilling "
        "drag act about the failed engine's butt line, the pilot applies rudder "
        "no earlier than the two seconds 23.367(b) allows, and the fin carries "
        "what it takes to stop the yaw. What is entered, and the schedule the "
        "march runs on, are below.",
    ], tables=[t for t in (_oei_input_table(project, cases, system),
                           _oei_timing_table(cases),
                           _oei_case_list_table(cases),
                           _oei_state_table(project, cases, system)) if t is not None])

    critical = Section("", body=envelope,
                       tables=[t for t in (_oei_load_table(cases, system),
                                           _oei_substitute_table(cases, system))
                               if t is not None])

    figures, plotted = _oei_figures(cases, system)
    shown = {fc.case_id for fc in plotted}
    unplotted = [fc for fc in cases if fc.case_id not in shown]
    transient_body = [
        "One pair of figures per case: the airplane's yaw response, and the fin "
        "load that recovered it. The two-second mark is 23.367(b)'s limit on how "
        "soon the pilot may act, and the second marker is the instant of peak "
        "total load — the instant the chordwise split in the previous subsection "
        "is taken at.",
    ]
    if unplotted:
        names = ", ".join(fc.case_id for fc in unplotted)
        transient_body.append(
            f"{names} are not plotted separately. They are the same marches with "
            f"the fin load in the opposite sense — the installation is symmetric, "
            f"so failing one engine mirrors failing the other — and their loads "
            f"are tabulated above and carried in the fin's envelope in their own "
            f"right. Only the figures are shared.")
    transient = Section(
        "", body=transient_body, figures=figures,
        tables=[t for t in (_oei_response_table(cases, system),) if t is not None])

    return Section("", body=[
        "This section states the loads an engine failure puts on the vertical "
        "tail: what the transient was run from, the peak load of each case, and "
        "the march itself. Every load delivered here is LIMIT, states the safety "
        "factor 14 CFR 23.303 prescribes for its condition, and has been "
        "multiplied by nothing.",
    ], subsections=[
        replace(inputs, title="Input data"),
        replace(critical, title="Critical cases"),
        replace(transient, title="Yaw transient"),
    ])


# =========================================================================== #
# Section 12 -- Landing Gear Loads (note 44 §22)
# =========================================================================== #
#: The three ground attitudes LANDLOAD computes in, and what each is.
#:
#: ``(title, strut state, ground-angle index, the axle state in words)``. The
#: **case list** of each is not written here: it is read from
#: :func:`sloads.modules.landing.attitude_of`, which is the owner, so a figure
#: cannot come to claim cases the reactions were not computed in its geometry
#: (OR-189, rule 3).
_GROUND_ATTITUDES: Tuple[Tuple[str, str, int], ...] = (
    ("Level landing", "compressed", 0),
    ("Tail-down landing", "compressed", 2),
    ("Ground roll and handling", "static", 1),
)

#: What this analysis does **not** state about a gear leg, in the section's own
#: words -- the same sentence the Landing Loads page carries, because a scope
#: boundary stated two ways is two boundaries.
_GEAR_SCOPE = (
    "This analysis has no gear kinematic model. It states the reaction, the "
    "point it acts at, the attitude and strut state it was computed in, and "
    "what arrives at the gear reference point. It does not state drag-brace, "
    "side-brace, trunnion or axle-bending loads, and must not be read as doing "
    "so: with the contact patch, the components, the ground angle, the stroke "
    "and the reference-point reaction, a gear engineer builds those."
)


class _GroundCase(NamedTuple):
    """One LANDLOAD case with everything the section prints about it."""

    reaction: "GearReactionCase"
    attitude: str
    strut_state: str
    point_name: str
    #: The factor of the case's load type, from the governing table (#528): the
    #: reaction record carries none, and the notes below state this one.
    sf: float


def _ground_cases(project: Project) -> List[_GroundCase]:
    """Every LANDLOAD case, with its attitude and its point of load.

    Both read from their owners -- :func:`~sloads.modules.landing.attitude_of`
    and :func:`~sloads.gear_loads.application_point_of` -- rather than reproduced
    from the family ranges here, so the document, the reactions and the exported
    rows cannot come to disagree about which geometry a case was computed in.
    """
    from ..gear_loads import application_point_of
    from ..modules.landing import attitude_of, build_landing
    from ..safety_factors import table_for

    table = table_for(project)
    _lf, reactions = build_landing(project)
    # ``attitude_of`` returns the **ground-angle index** (0=level, 1=ground
    # roll, 2=tail down); ``_GROUND_ATTITUDES`` is deliberately not in that
    # order and carries the gra-index in its own third element, so the title
    # is matched on it -- never taken by tuple position.
    title_of = {gra: title for title, _state, gra in _GROUND_ATTITUDES}
    out: List[_GroundCase] = []
    for c in reactions:
        state, index = attitude_of(c.case)
        out.append(_GroundCase(reaction=c, attitude=title_of[index],
                               strut_state=state,
                               point_name=application_point_of(c.case),
                               sf=table.required_factor_for(c)))
    return out


def _landing_geometry_table(project: Project, system: UnitSystem) -> Optional[Table]:
    """The p230 lever-arm table: K, GAMMA, the ground angles, BETA and AP/BP/DP/CP.

    Appendix A's own printed intermediates, and one of this module's two oracles.
    Read from :func:`~sloads.modules.landing.landing_geometry` -- the function the
    reactions themselves are computed from (OR-190) -- so these are the arms the
    table above was built with rather than a second construction of them.
    """
    from ..cg_cases import landing_role_cases, max_landing_weight
    from ..modules.landing import (
        build_landing,
        gear_geometry,
        governing_load_factors,
        landing_geometry,
    )

    inp = project.landing
    if inp is None:
        return None
    lf, _reactions = build_landing(project)
    _n, nlg = governing_load_factors(inp, lf)
    cgs = landing_role_cases(project)
    geo = landing_geometry(inp, gear_geometry(project), nlg, cgs,
                           max_landing_weight(project))
    u = Units(system)
    length = u.label("length")
    rows: List[List[str]] = []
    for index, (title, _state, gra_index) in enumerate(_GROUND_ATTITUDES):
        del index
        for cg_index, cg in enumerate(cgs):
            rows.append([
                title, cg.name,
                format_value(geo.gra[gra_index], "deg"),
                format_value(geo.beta[gra_index], "deg"),
                u.plain(geo.ap[gra_index][cg_index], "length"),
                u.plain(geo.bp[gra_index][cg_index], "length"),
                u.plain(geo.dp[gra_index][cg_index], "length"),
                u.plain(geo.cp[gra_index][cg_index], "length"),
            ])
    return Table(
        title="Ground angles and lever arms, by attitude and loading",
        columns=["Attitude", "Loading", "Ground angle (deg)", "BETA (deg)",
                 f"AP ({length})", f"BP ({length})", f"DP ({length})",
                 f"CP ({length})"],
        rows=rows, small=True,
        note=(f"K = {format_value(geo.k)} and GAMMA = arctan K = "
              f"{format_value(geo.gamma_deg, 'deg')} deg; BETA is GAMMA less the ground "
              "angle in the level attitude and the negative of the ground angle "
              "in the other two, whose reaction is normal to the ground. AP, BP "
              "and DP are the lever arms about the CG and the axles; CP is the "
              "ground-roll vertical offset and exists in that attitude alone. A "
              "zero arm is an arm the attitude does not use, not a missing "
              "value. These are geometry: none is a load, none is scaled, and "
              "none carries a safety factor."))


def _landing_factor_table(project: Project,
                          system: UnitSystem) -> Optional[Table]:
    """LGFACTOR: the drop-test estimate and the pair the reactions ran at (OR-187)."""
    from ..modules.landing import build_landing, governing_load_factors

    inp = project.landing
    if inp is None:
        return None
    lf, _reactions = build_landing(project)
    n_gov, nlg_gov = governing_load_factors(inp, lf)
    entered = inp.airplane_load_factor is not None
    # The value converts; the basis keeps the regulation's own Imperial-form
    # formula and bounds, because 23.473(d) is written in ft/s and a translated
    # quotation is no longer a quotation (#232).
    v_scale, v_units = _scalar_channel("ft/s", system)
    rows = [
        ["Limit descent velocity", _scalar_cell(lf.sink_rate_fps, v_scale, "ft/s"),
         v_units, "23.473(d): 4.4 (W/S)^0.25, held between 7 and 10 ft/s."],
        ["Airplane load factor N (energy)", format_value(lf.airplane_load_factor, "g"),
         "", "NLG + L (23.473(e)): the inertia factor at peak gear force. "
         "Appendix A p236 prints NLG - L here, the wing lift subtracted twice "
         "(approved deviation #401, design note 72)."],
        ["Gear load factor NLG (energy)", format_value(lf.gear_load_factor, "g"), "",
         "LGFACTOR's drop-test work-energy ratio: the peak gear force over the "
         "weight, the ground reaction factor of 23.473(e). p236 prints this "
         "value as N."],
        ["Airplane load factor N (governing)", format_value(n_gov, "g"), "",
         "Entered on the project." if entered
         else "The energy value: no N is entered."],
        ["Gear load factor NLG (governing)", format_value(nlg_gov, "g"), "",
         "N - L, always derived: the lift factor moves the reaction."],
    ]
    return Table(
        title="Landing load factor (LGFACTOR, FAR 23.473)",
        columns=["Quantity", "Value", "Units", "Basis"], rows=rows,
        note=("The governing pair is what the 33 reaction cases below were "
              "computed at. Load factors are dimensionless and are never scaled: "
              "they carry no safety factor and no unit. The energy pair deviates "
              "from the source manual's labels: LGFACTOR.BAS prints the energy "
              "ratio as N and N - L as NLG; the ratio is the gear factor "
              "(02_approved_corrections.md, #401)."))


def _landing_case_table(cases: Sequence[_GroundCase]) -> Optional[Table]:
    """Every case: what it is, which loading, and the geometry it was computed in."""
    if not cases:
        return None
    rows = [[str(g.reaction.case), g.reaction.description, g.reaction.far_reference,
             g.reaction.cg_name, g.attitude, g.strut_state, g.point_name]
            for g in cases]
    return Table(
        title="Ground load conditions", small=True,
        columns=["Case", "Condition", "FAR", "Loading", "Attitude",
                 "Strut state", "Point of load"],
        rows=rows,
        note=("All 33 conditions, in LANDLOAD's own numbering. Cases 25-33 are "
              "the FAR 23.499 supplementary nose-wheel family: gear design "
              "conditions with no airplane in equilibrium, which is why the "
              "assembled ground deck carries cases 1-24 and this list carries "
              "all of them. The point of load is the point that case's reaction "
              "acts at, and it is not the same point for every case."))


def _landing_reaction_table(cases: Sequence[_GroundCase],
                            system: UnitSystem) -> Optional[Table]:
    """The per-wheel reactions, in the ground-line frame the manual prints."""
    from ..modules.landing import GROUND_SIDE_CASES

    if not cases:
        return None
    u = Units(system)
    force = u.ult_label("force")
    rows = []
    for g in cases:
        c = g.reaction
        rows.append([str(c.case)]
                    + [u.load(v, "force", g.sf) for v in
                       (c.vmp, c.dmp, c.smp, c.vnp, c.dnp, c.snp)])
    return Table(
        title="Gear reactions per wheel (ground line, LIMIT)", small=True,
        columns=["Case", f"VMP ({force})", f"DMP ({force})", f"SMP ({force})",
                 f"VNP ({force})", f"DNP ({force})", f"SNP ({force})"],
        rows=rows,
        note=("Vertical, drag and side, per wheel: MP the main gear, NP the "
              "nose. Stated in the ground-line frame, which is the frame the "
              "original analysis prints and a gear engineer reads; the airplane "
              "datum set a structures model applies is in the appendix. A zero "
              "is a wheel this case lifts clear, not a missing value. Every "
              f"reaction is LIMIT and carries {_stated_factor_phrase(g.sf for g in cases)}, "
              "which is applied to none of them."
              + (_SIDE_PAIR_NOTE if any(g.reaction.case in GROUND_SIDE_CASES
                                        for g in cases) else "")))


#: The 23.485 pairs print one SMP per case, though the two mains of one airplane
#: carry different side loads (#240 R14): the row names one wheel, and which.
_SIDE_PAIR_NOTE = (
    " The side-load conditions of 23.485 are printed as pairs (cases 19 and 20, "
    "21 and 22, 23 and 24), one row per main wheel, because the two mains carry "
    "different side loads: 0.5 W on the wheel loaded inboard, the odd case, and "
    "0.33 W on the wheel loaded outboard, the even case. A row's SMP is that "
    "wheel's alone; the other wheel's is its partner's, and the appendix states "
    "both wheels of each case at once.")


def _landing_moment_table(cases: Sequence[_GroundCase],
                          system: UnitSystem) -> Optional[Table]:
    """The unbalanced moments and the datum load factors (p232 and p233)."""
    rows = []
    u = Units(system)
    moment = u.ult_label("moment")
    for g in cases:
        c = g.reaction
        if c.case > 24:
            continue
        rows.append([str(c.case),
                     u.load(c.pitch, "moment", g.sf),
                     u.load(c.roll, "moment", g.sf),
                     u.load(c.yaw, "moment", g.sf),
                     format_value(c.nr, "g"), format_value(c.nv, "g"), format_value(c.nd, "g")])
    if not rows:
        return None
    return Table(
        title="Unbalanced moments and load factors (airplane datum, LIMIT)",
        small=True,
        columns=["Case", f"Pitch ({moment})", f"Roll ({moment})",
                 f"Yaw ({moment})", "NR", "NV", "ND"],
        rows=rows,
        note=("The moment the ground reaction leaves unbalanced about the CG, "
              "and the resultant, vertical and drag load factors of the same "
              "condition. Cases 25-33 are absent from this table and not "
              "omitted from it: the supplementary nose-wheel family has no "
              "airplane in equilibrium, so it has no unbalanced moment and no "
              "airplane load factor to state. The moments are loads: every one "
              f"is LIMIT and carries {_stated_factor_phrase(g.sf for g in cases)}, "
              "which is applied to none of them. The load factors are "
              "dimensionless and carry none."))


def _landing_summary_table(project: Project,
                           system: UnitSystem) -> Optional[Table]:
    """The largest reaction on each gear, per family -- a reading aid (OR-184/185)."""
    from ..modules.landing import (
        GEARS,
        build_landing,
        critical_reaction,
        gear_reaction_magnitude,
    )

    _lf, reactions = build_landing(project)
    # The factor of each case, from the owner the two tables above read (#528).
    factor = {g.reaction.case: g.sf for g in _ground_cases(project)}
    stated = []
    u = Units(system)
    force = u.ult_label("force")
    rows = []
    for far, title in (("23.479(a)", "Level landing"),
                       ("23.481", "Tail-down landing"),
                       ("23.483", "One-wheel landing"), ("23.485", "Side load"),
                       ("23.493", "Braked roll"),
                       ("23.499", "Supplementary nose wheel")):
        for gear, gear_label in GEARS:
            c = critical_reaction(reactions, far, gear)
            if c is None:
                continue
            stated.append(factor[c.case])
            rows.append([title, far, gear_label, str(c.case), c.cg_name,
                         u.load(gear_reaction_magnitude(c, gear), "force",
                                factor[c.case])])
    if not rows:
        return None
    return Table(
        title="Largest reaction on each gear, by condition family",
        columns=["Family", "FAR", "Gear", "Case", "Loading",
                 f"Resultant ({force})"],
        rows=rows,
        note=("A reading aid, and not a down-select: every one of the 33 "
              "conditions is delivered. A ground case sizes a gear member "
              "through a load path this analysis does not model, so the case "
              "that governs one member is not the case that governs another, "
              "and ranking the set on a single number would remove the case a "
              "reader needs. Each gear is ranked on its own three-component "
              "resultant; a family that lifts one gear clear appears once. A "
              "family is listed for both gears because the largest main-wheel "
              "case and the largest nose-wheel case are two different "
              "questions -- on this airplane the 23.479(a) nose row is a "
              "three-wheel level landing and its main row is a two-wheel one. "
              "Every resultant is LIMIT and carries "
              f"{_stated_factor_phrase(stated)}, which is applied to none of them."))


def _landing_free_body_table(project: Project,
                             system: UnitSystem) -> Optional[Table]:
    """Where each leg is, in each attitude: strut state, ground angle and stroke."""
    from ..gear_loads import gear_case_loads

    try:
        cases = gear_case_loads(project)
    except MissingInputError:
        return None
    u = Units(system)
    length = u.label("length")
    seen: Dict[Tuple[str, str, float, float], List[int]] = {}
    for case in cases:
        for leg in case.legs:
            key = (leg.leg, leg.strut_state, round(leg.ground_angle_deg, 4),  # note 65 exempt: a key,
                   round(leg.stroke_in, 4))                                    # never printed
            seen.setdefault(key, []).append(case.case)
    if not seen:
        return None
    rows: List[List[str]] = []
    for (leg_name, state, angle, stroke), numbers in seen.items():
        rows.append([leg_name, state, format_value(angle, "deg"),
                     u.plain(stroke, "length"),
                     _case_range_words(sorted(numbers))])
    return Table(
        title="Gear attitude and strut state, by case",
        columns=["Leg", "Strut state", "Ground angle (deg)",
                 f"Stroke from extended ({length})", "Cases"],
        rows=rows,
        note=("The landing families are computed near the top of the stroke and "
              "the handling families near the bottom -- impact against sitting. "
              "The gear reference point does not move between attitudes: a "
              "trunnion is fixed to the airframe, so the difference lands in the "
              "lever arm rather than in the node."))


def _circle(cx: float, cy: float, r: float, n: int = 48
            ) -> Tuple[List[float], List[float]]:
    """One wheel, as a closed polyline: a figure carries no circle primitive."""
    xs = [cx + r * math.cos(2.0 * math.pi * i / n) for i in range(n + 1)]
    ys = [cy + r * math.sin(2.0 * math.pi * i / n) for i in range(n + 1)]
    return xs, ys


def _attitude_case_numbers(index: int) -> List[int]:
    """The LANDLOAD cases computed in attitude ``index``, from the owner.

    Asked of :func:`~sloads.modules.landing.attitude_of` case by case rather than
    restated as a range here. A figure that named its own cases could come to
    claim geometry the reactions were not computed in, and the reader would have
    no way to see it (OR-189).
    """
    from ..modules.landing import attitude_of

    return [case for case in range(1, 34) if attitude_of(case)[1] == index]


def _case_range_words(numbers: Sequence[int]) -> str:
    """``"1-6 and 10-12"`` -- a case list as the runs it actually is."""
    if not numbers:
        return "no cases"
    runs: List[List[int]] = [[numbers[0], numbers[0]]]
    for case in numbers[1:]:
        if case == runs[-1][1] + 1:
            runs[-1][1] = case
        else:
            runs.append([case, case])
    parts = [str(a) if a == b else f"{a}-{b}" for a, b in runs]
    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def _attitude_figure(project: Project, index: int, *,
                     system: UnitSystem) -> Figure:
    """One ground attitude: the airplane, the ground line and the angle between.

    Appendix A's p234 and p235 drawn for all three attitudes rather than the two
    the manual prints (OR-189). The airframe is the side view Section 2 already
    draws, through its own owner; what this figure adds is the ground line at the
    attitude's computed ground angle, the wheels at the axle state the attitude
    is computed in, and the CG the lever arms are taken about.

    Drawn in the airplane's own axes, so the fuselage station line is horizontal
    and the **ground** is what tilts -- which is the same picture the manual
    draws and the same sign: a positive ground angle is nose-up.
    """
    from ..cg_cases import landing_role_cases
    from ..gear_loads import gear_case_loads
    from ..modules.landing import gear_geometry, ground_angles

    title, state, gra_index = _GROUND_ATTITUDES[index]
    key = f"ground_attitude_{gra_index}"
    numbers = _attitude_case_numbers(gra_index)
    inp = project.landing
    if inp is None:
        return Figure(key=key, family="ground_attitude", title=f"{title} attitude", absent_reason=(
            "the project enters no landing inputs, so there is no attitude to "
            "draw."))
    try:
        gear = gear_geometry(project)
        angles = ground_angles(inp, gear)
        cgs = landing_role_cases(project)
        by_case = {case.case: case for case in gear_case_loads(project)}
    except (MissingInputError, ValueError) as exc:
        return Figure(key=key, family="ground_attitude", title=f"{title} attitude",
                      absent_reason=f"the attitude could not be drawn: {exc}")

    angle = angles[gra_index]
    scale, length_units = _length_channel(system)
    series, drawn = _airframe_series(project, "water", scale)

    # The contact patch is **not** constructed here. It is read off the free
    # body of a case computed in this attitude, whose legs already carry the
    # patch from the one owner (``gear_loads.contact_patch``, design note 39
    # AP-2). A figure that built its own would be a second construction of the
    # point the loads act at, and the two would be free to drift -- which is what
    # ``test_gear_report`` exists to catch, and did.
    sample = by_case.get(numbers[0]) if numbers else None
    if sample is None:
        return Figure(key=key, family="ground_attitude", title=f"{title} attitude", absent_reason=(
            "no ground case is computed in this attitude for this project."))
    legs = {"main": ("Main gear", gear.main_gear),
            "nose": ("Nose gear", gear.nose_gear)}
    patches: List[Tuple[float, float]] = []
    for leg_load in sorted(sample.legs, key=lambda le: le.leg != "nose"):
        name, leg = legs[leg_load.leg]
        ax, az = (leg.axle_compressed if state == "compressed"
                  else leg.axle_static)
        px, _py, pz = leg_load.patch
        patches.append((px * scale, pz * scale))
        wheel_x, wheel_y = _circle(ax * scale, az * scale,
                                   leg.rolling_radius_in * scale)
        series.append(Series(name, wheel_x, wheel_y, "solid", closed=True))
        series.append(Series("", [ax * scale, px * scale],
                             [az * scale, pz * scale], "dotted"))

    # The ground line. In the level and ground-roll attitudes it runs through
    # both contact patches -- which is what the ground angle *is*, the slope of
    # that line against the fuselage station axis. Tail-down is the entered bump
    # angle with the nose wheel clear, so the line is struck through the main
    # patch alone at that angle, and the figure shows the nose wheel above it.
    xs = [v for s in series for v in s.x] or [0.0]
    x0, x1 = min(xs), max(xs)
    span = (x1 - x0) or 1.0
    x0, x1 = x0 - 0.05 * span, x1 + 0.05 * span
    slope = math.tan(math.radians(angle))
    ref_x, ref_z = patches[-1]
    series.append(Series(
        f"Ground line ({format_value(angle, 'deg')} deg)", [x0, x1],
        [ref_z + (x0 - ref_x) * slope, ref_z + (x1 - ref_x) * slope], "dashed"))

    points = [(cg.name, cg.xcg * scale, cg.zcg * scale) for cg in cgs]
    x_label, y_label = _PLANFORM_AXES["water"]
    outlines = ", ".join(drawn) if drawn else ""
    caption = [
        f"The airplane in the {title.lower()} attitude, to scale on equal axes, "
        f"drawn in the airplane's own axes so the fuselage station line is "
        f"horizontal and the ground is what tilts. The ground angle is "
        f"{format_value(angle, 'deg')} deg, positive nose-up.",
        f"The wheels are drawn at the {state} axle positions with their "
        f"entered rolling radii, and the dotted line from each axle is the "
        f"radius to the contact patch the reaction acts through.",
        f"This geometry computes LANDLOAD cases "
        f"{_case_range_words(numbers)} — every case in the tables above that "
        f"names this attitude, and no other.",
    ]
    if gra_index == 2:
        caption.append(
            "The nose wheel is clear of the ground in this attitude: the ground "
            "angle is the entered tail-down bump angle rather than the slope of "
            "the axle line, so the line is struck through the main-wheel contact "
            "alone and the nose wheel is drawn where it sits, above it.")
    if outlines:
        caption.append(
            f"The airframe is {outlines} as the project enters them, through the "
            f"owners Section 2 draws them with, so no shape here is this "
            f"figure's own.")
    caption.append(
        "The markers are the three landing loadings the lever arms are taken "
        "about. Nothing in this figure is a load: no value is scaled and none "
        "carries a safety factor.")
    return Figure(
        key=key, family="ground_attitude",
        title=f"{title} attitude ({state} axle)",
        data=PlotData(f"{x_label} ({length_units})",
                      f"{y_label} ({length_units})", series,
                      points=points, points_label="Landing CG loadings",
                      to_scale=True),
        caption=" ".join(caption))


def _landing_loads(project: Project,
                   results: Mapping[str, Optional[ModuleResult]],  # noqa: ARG001
                   *, system: UnitSystem, plan: Sequence[SectionPlan]) -> Section:
    """Section 12 -- Landing Gear Loads, in its three subsections (note 44 §22)."""
    try:
        cases = _ground_cases(project)
    except (MissingInputError, ValueError) as exc:
        return Section("", absent_reason=(
            f"the ground load conditions were not produced for this project: "
            f"{exc}"))
    if not cases:
        return Section("", absent_reason=(
            "the ground load conditions were not produced for this project."))

    fuselage_ref = section_ref(plan, "fuselage_loads")
    inputs = Section("", body=[
        "The ground conditions are computed from the gear geometry, the three "
        "landing loadings and the design weights. The gear geometry is the axle "
        "position at each strut state, the rolling radius and the tread, entered "
        "once on the configuration and read here; the loadings are the aft "
        "maximum landing, forward maximum landing and forward light cases of the "
        "one shared weight and CG list, which is why a change to either reaches "
        "this section without being retyped into it.",
        "The three attitudes below are what the geometry produces, and every "
        "case in this section is computed in one of them. Which cases use which "
        "geometry is stated on each figure.",
    ], tables=[t for t in (_landing_free_body_table(project, system),
                           _landing_geometry_table(project, system))
               if t is not None],
        figures=attitude_figures(project, system=system))

    factor_body = [
        "The landing load factor is the drop-test work-energy balance of FAR "
        "23.473(d)-(g): the airplane arrives at the limit descent velocity and "
        "the tyre and strut absorb that energy over their deflections at their "
        "efficiencies. It is the input the whole of the next subsection runs at. "
        "The balance yields the ground reaction factor NLG -- the peak gear force "
        "over the weight -- and the airplane inertia factor is N = NLG + L "
        "(23.473(e)). The source program prints the ratio as N and subtracts the "
        "lift a second time; sloads deviates, under the approved-corrections "
        "register (#401, design note 72).",
    ]
    inp = project.landing
    if inp is not None and inp.airplane_load_factor is not None:
        from ..modules.landing import below_energy_caution

        factor_body.append(
            "This project enters an airplane load factor rather than taking "
            "the computed one, and the reactions run at the entered value. Both "
            "are printed below so the difference is visible: an entered design "
            "load factor is a legitimate decision and a common one, but a "
            "section that presented it as the output of the drop-test "
            "calculation would describe an analysis nobody ran.")
        caution = below_energy_caution(project)
        if caution:
            factor_body.append(caution)
    if project.is_concept:
        factor_body.append(
            "This airplane is outside the FAR 23 band, so this is an unverified "
            "extrapolation and the FAR 23.473(g) floors are stated rather than "
            "enforced: the regulation requires N of at least 2.67 and NLG of at "
            "least 2.0, and in this category a shortfall is reported, not "
            "refused.")
    factor = Section("", body=factor_body,
                     tables=[t for t in (_landing_factor_table(project, system),)
                             if t is not None])

    conditions = Section("", body=[
        "Every one of the 33 ground conditions is delivered. No critical-case "
        "down-select has been applied and none can be: a ground case sizes a "
        "gear member through a load path this analysis does not model, so the "
        "case that governs a drag brace is not the case that governs a trunnion, "
        "and a set ranked on one number would have removed the case a reader "
        "needs. The summary below names the largest reaction on each gear as a "
        "reading aid and nothing more.",
        "Every load in this section is LIMIT and states the factor 14 CFR 23.303 "
        "prescribes for its condition — 1.5 throughout, ground loads being limit "
        "loads under 23.471 — and has been multiplied by nothing.",
        f"The three-wheel and two-wheel level landings are also the conditions "
        f"{fuselage_ref} sends a reader here for: the forward fuselage is "
        f"critical for up bending in the first and may be critical for down "
        f"bending in the second. Both appear below by name.",
        _GEAR_SCOPE,
    ], tables=[t for t in (_landing_summary_table(project, system),
                           _landing_case_table(cases),
                           _landing_reaction_table(cases, system),
                           _landing_moment_table(cases, system))
               if t is not None])

    return Section("", body=[
        "This section states the loads the ground puts on the airplane: the "
        "landing load factor the gear is designed to absorb, and the wheel "
        "reactions of every FAR Part 23 ground condition — level, tail-down, "
        "one-wheel, side, braked roll and the supplementary nose-wheel family. "
        f"The applied set, leg by leg and case by case, is "
        f"{appendix_ref(GEAR_LOAD_CASES)}.",
    ], subsections=[
        replace(inputs, title="Input data and gear geometry"),
        replace(factor, title="Landing load factor"),
        replace(conditions, title="Ground load conditions"),
    ])


def _gear_appendix(project: Project, *, system: UnitSystem,
                   plan: Sequence[SectionPlan]) -> Section:
    """Appendix F -- the gear's applied load set, all 33 cases (OR-188)."""
    del plan
    from .applied import applied_loads

    try:
        rows = applied_loads("landing_gear", None, project)
    except (MissingInputError, ValueError) as exc:
        return Section("", absent_reason=(
            f"the ground load conditions were not produced for this project, so "
            f"there are no gear loads to list: {exc}"), page_break=True)
    table = applied_load_table(
        rows, system=system, component="landing_gear",
        title="Applied landing gear loads by case (LIMIT)",
        note=("One row per case per loaded wheel, all 33 conditions, at the point "
              "that case's reaction acts at — the axle or the ground contact "
              "point, named in the Station column because it is not the same "
              "point for every case. Forces are in airplane axes, the frame a "
              "structures model applies. Mx, My and Mz are zero for every row "
              "and are printed rather than blanked: a wheel reaction is a pure "
              "force at the point stated here, and the couple that carries it "
              "to the gear reference point is stated with the free body in the "
              "section. GID is blank throughout: the exported ground deck "
              "applies the reaction at the gear reference node, so naming a grid "
              "at these coordinates would point a consumer at a node they are "
              "not. Every row is LIMIT and states the 14 CFR 23.303 factor, "
              "which is applied to none of them."))
    if table is None:
        return Section("", absent_reason=(
            "no leg carries load in any ground condition for this project."),
            page_break=True)
    return Section("", body=[
        "The landing gear's applied load set: what to apply, where, for which "
        "case, at what factor.",
        "No critical-case down-select has been applied. Cases 25-33 are the FAR "
        "23.499 supplementary nose-wheel family: gear design conditions with no "
        "airplane in equilibrium, which is why the assembled ground deck carries "
        "cases 1-24 and this appendix carries all 33.",
        _GEAR_SCOPE,
    ], tables=[table], page_break=True)


# --------------------------------------------------------------------------- #
# Appendix G -- what the beam mesh costs the distribution (note 56 D-56.10)
# --------------------------------------------------------------------------- #
#: The span coordinate each member's comparison is drawn against.
_LUMPING_AXIS = {
    "wing": ("Butt line, right wing", "length"),
    "fuselage": ("Fuselage station", "length"),
    "htail": ("Butt line, right horizontal tail", "length"),
    "vtail": ("Waterline, fin", "length"),
}

#: The surface each comparison is titled by.
_LUMPING_NAMES = {"wing": "wing", "fuselage": "fuselage",
                  "htail": "horizontal tail", "vtail": "vertical tail"}

#: One line style per channel, in :data:`~sloads.report.lumping.CHANNEL_NAMES`
#: order. Three, not six: see :func:`_lumping_figure`.
_LUMPING_STYLES = ("solid", "dashed", "dotted")


def _lumping_comparisons(project: Project) -> List["ComponentComparison"]:
    """The four comparisons this project can state, in the report's order."""
    from ..export.lra_model import build_lra_model
    from . import lumping

    results = {"wing": _wing_net(project), "fuselage": _body_net(project),
               "htail": _tail_spanwise(project, "htail"),
               "vtail": _tail_spanwise(project, "vtail")}
    out: List["ComponentComparison"] = []
    try:
        # One beam for the four comparisons, not one each.
        model = build_lra_model(project)
    # refusal: no beam; ``compare`` asks again and states the absence itself
    except ValueError:
        model = None
    for component in lumping.COMPONENTS:
        if component == "vtail" and _vtail_withheld(project, component):
            # OR-133 withholds the fin's spanwise loads on a non-conventional
            # layout, and a comparison of a set that is not published would
            # publish it sideways.
            continue
        made = lumping.compare(project, component, results[component], model)
        if made is not None:
            out.append(made)
    return out


def _lumping_figure(comparison: "ComponentComparison",
                    system: UnitSystem) -> Figure:
    """One component's deviation figure: three channels, as a share of the peak.

    **The deviation is plotted, not the two curves**, which amends D-56.10 as
    first written, and the reason is the axis. Six curves -- shear, bending and
    torsion, each in two versions -- carry three different dimensions and cannot
    share one y-axis honestly; normalising them to share one turns six black
    lines into a figure a greyscale reader cannot separate, and the report's
    figures carry no colour by rule (ORACLE_REPORT §4.3). Nothing is lost by it:
    **both sets are already printed in full**, the station set station by
    station in the cumulative appendix (B.2, C.2) and the delivered set grid by
    grid in the applied one (B.1, C.1, D, E). What was missing, and what this
    figure is, is the difference between them.

    The share is of each channel's **own peak along the member**, so the three
    are comparable on one axis and a tip value near zero cannot report a large
    fraction of nothing.
    """
    from . import lumping

    component = comparison.component
    name = _LUMPING_NAMES[component]
    key = f"lumping_{component}"
    title = f"{name.capitalize()} lumping deviation"
    case = lumping.critical_case(comparison)
    entry = comparison.case(case)
    if entry is None:
        return Figure(key=key, title=title, absent_reason=(
            f"the {name} produced no case to compare."))
    u = Units(system)
    axis_label, axis_dim = _LUMPING_AXIS[component]
    series = []
    for (channel, letter), style in zip(lumping.CHANNEL_NAMES, _LUMPING_STYLES):
        reference = max((abs(v) for v in entry.station.channel(channel)),
                        default=0.0)
        if reference == 0.0:
            # A channel with no producer on this surface -- a fuselage carries
            # no torsion in this analysis -- is a flat zero, and a legend entry
            # for it invites the reader to look for a line that is under the
            # axis.
            continue
        symbol = getattr(comparison.channels, f"{channel}_symbol")
        series.append(Series(
            f"{letter} ({symbol})",
            [u.plain_value(s, axis_dim) for s in entry.station.s],
            [100.0 * d / reference for d in entry.deviation(channel)],
            style))
    if not series:
        return Figure(key=key, title=title, absent_reason=(
            f"the {name} carries no internal load in any channel for {case}, "
            "so there is nothing for the lumping to move."))
    return Figure(
        key=key, title=title,
        data=PlotData(f"{axis_label} ({u.label(axis_dim)})",
                      "Deviation (% of the channel's own peak)", series),
        caption=(
            f"What summing the applied {name} loads onto the beam's grids moves, "
            f"for case {case} -- the case that bends this member hardest. Each "
            "curve is the internal load computed from the delivered set at the "
            "grids, minus the same quantity computed from the load stations, at "
            "the same cuts, as a percentage of that channel's own largest value "
            "along the member. Zero means the two sets say the same thing at "
            "that cut. No solver is involved: both sides are computed here, so "
            "the figure shows the lumping and nothing else. The worst deviation "
            "over every case, not only this one, is given in this appendix's table."))


def _lumping_table(comparisons: Sequence["ComponentComparison"],
                   system: UnitSystem) -> Optional[Table]:
    """The number beside the figures: the widest gap in each channel, all cases."""
    from . import lumping

    u = Units(system)
    rows: List[List[str]] = []
    for comparison in comparisons:
        for channel, letter in lumping.CHANNEL_NAMES:
            case, gap, s, reference = comparison.worst(channel)
            if reference == 0.0 and gap == 0.0:
                continue
            dim = "force" if channel == "shear" else "moment"
            entry = comparison.case(case)
            sf = entry.safety_factor if entry is not None else 0.0
            symbol = getattr(comparison.channels, f"{channel}_symbol")
            share = "" if reference == 0.0 else format_value(
                100.0 * abs(gap) / reference, "%")
            rows.append([
                _LUMPING_NAMES[comparison.component].capitalize(),
                f"{letter} ({symbol})", case,
                u.plain(s, "length"),
                u.load(reference, dim, sf), u.load(gap, dim, sf), share,
                format_value(sf)])
    if not rows:
        return None
    length = u.label("length")
    return Table(
        title="Worst effect of the lumping, over every case (LIMIT)",
        columns=["Component", "Channel", "Case", f"Cut ({length})",
                 f"Peak carried ({u.label('force')} / {u.label('moment')})",
                 f"Deviation ({u.label('force')} / {u.label('moment')})",
                 "% of peak", "SF"],
        rows=rows, small=True,
        note=("One row per member per channel: the cut where the delivered set "
              "and the load stations disagree most, over every case the "
              "component runs -- not only the case the figures are drawn for. "
              "Peak carried is that case's largest internal load of that "
              "channel anywhere along the member, which is what the percentage "
              "is taken against. A shear is a force and a bending or torsion a "
              "moment, so the two unit labels in a column heading each apply to "
              "the rows of their own kind. Every value is LIMIT: a deviation is "
              "the difference of two LIMIT loads, and the factor its condition "
              "prescribes is stated here and applied to nothing. There is no "
              "pass mark. The size of these numbers is a function of the grid "
              "counts the project sets, so a fixed tolerance would fail a "
              "coarse mesh that is doing exactly what it was asked to."))


def _lumping_appendix(project: Project, *, system: UnitSystem,
                      plan: Sequence[SectionPlan]) -> Section:
    """Appendix G -- what the re-aggregation costs the distribution (D-56.10)."""
    del plan
    comparisons = _lumping_comparisons(project)
    if not comparisons:
        return Section("", absent_reason=(
            "no distributed load set and beam model could both be built for "
            "this project, so there is no re-aggregation to state the effect "
            "of."), page_break=True)
    table = _lumping_table(comparisons, system)
    return Section(
        "", page_break=True,
        body=[
            "Every applied load this report delivers is stated at a grid of the "
            "beam model, and the beam's grids are not the load stations. The "
            "mesh is decided from the geometry alone, so that the model sloads "
            "generates is one instance of the contract a user's own imported "
            "model obeys rather than a special case welded to the load "
            "stations. Several stations, and several concentrated masses, "
            "therefore sum onto one grid.",
            "Each load moves to its grid with the exact lever-arm couple, so "
            "the RESULTANT of the set is unchanged -- per case, per "
            "component, to the last bit. That identity is asserted in the test "
            "suite and is not a matter of tolerance. What the move does change "
            "is the DISTRIBUTION: a load that crosses a cut on its way to "
            "its grid takes its contribution to the internal shear, bending and "
            "torsion at that cut with it. This appendix states how much.",
            "Both sides are computed here and no solver is involved. The "
            "internal load at a cut is the static resultant of everything "
            "outboard of it, transferred to the cut; it is evaluated twice, "
            "once from the load stations and once from the delivered set at the "
            "grids, about the same cuts. A reader comparing against a solved "
            "model would be looking at that model's idealisation as well as at "
            "this, and could not tell the two apart.",
            "There is no acceptance criterion here, and that is deliberate. The "
            "size of the difference is a function of the grid counts the "
            "project sets: refine the mesh and it falls, coarsen it and it "
            "rises, and both are the tool doing what it was asked. An analyst "
            "who needs it smaller than it is should raise the counts for the "
            "member in question and rerun.",
            "The model itself is drawn first, in the four views that follow: "
            "the grids, the elements between them and the rigid ties, exactly "
            "as the delivered deck states them. It is the beam every applied "
            "load in this report is stated on.",
        ],
        tables=[t for t in [table] if t is not None],
        figures=(beam_model_figures(project, system=system)
                 + lumping_figures(project, system=system)))


# --------------------------------------------------------------------------- #
# Appendix A -- the balanced V-n conditions (note 44 §23, OR-194 ... OR-201)
# --------------------------------------------------------------------------- #
#: What the appendix says about thrust, once, in its own body (OR-198).
#:
#: The question the table provokes and the manual never answers. FLTLOADS
#: balances Z-force and pitch and writes no X-equation; the drag is carried out
#: of the balance as ``NX = -DX/W`` and into WINGINER, so the airplane *is*
#: longitudinally in equilibrium -- by d'Alembert, not by thrust. Stated rather
#: than left to be inferred, because a reader who finds DX with nothing opposing
#: it will otherwise conclude the balance is incomplete.
_VN_THRUST_NOTE = (
    "Thrust is not modelled, and every condition here is thrust-off. The "
    "balance solves the normal force and the pitching moment about the centre "
    "of gravity; it writes no longitudinal force equation. The drag is not "
    "discarded by that: DX leaves the balance as the inertia drag factor "
    "NX = -DX/W in the column beside it, and is applied to the mass "
    "distribution as a longitudinal load factor, so the airplane is in "
    "longitudinal equilibrium as a decelerating body. Modelling power would "
    "reduce NX and add a thrust-line pitching moment about the centre of "
    "gravity; neither is included."
)

#: The component columns Appendix A carries, and the prefix each matches.
#:
#: Four, not five. Engine-mount and landing-gear cases are minted from engine
#: geometry and ground attitudes and **never reference a V-n point** (OR-197), so
#: an ``EM``/``LG`` column would be structurally empty on every project that could
#: exist. The absence is stated in the body instead of printed as a blank column.
_VN_COMPONENTS: Tuple[Tuple[str, str], ...] = (
    ("W", "wing"),
    ("F", "fuselage"),
    ("HT", "htail"),
    ("VT", "vtail"),
)


def _vn_envelope(project: Project) -> Optional["EnvelopeResult"]:
    """The V-n matrix with its case ids stamped, or ``None`` if none can be built.

    Resolved and then handed to :func:`default_critical`, which is what stamps
    the ids onto the points. Threaded rather than resolved twice: the selection
    must run against **this** instance, or the ids would land on a matrix that is
    then thrown away, which is what made the ids invisible before OR-200.
    """
    from ..modules.select import default_critical, default_envelope

    try:
        env = default_envelope(project)
        default_critical(project, env)
    # refusal: no V-n matrix; Appendix A and its CSV state the absence
    except (MissingInputError, ValueError):
        return None
    return env if env.vn else None


def _vn_refusal(project: Project) -> Optional[str]:
    """Why :func:`_vn_envelope` has no matrix, naming which owner refused (#361).

    The envelope and the critical-condition selection that stamps its ids are
    two owners. Appendix A used to blame "the flight envelope" for either, so a
    refusal of ``default_critical`` alone read as an envelope that was never
    produced.
    """
    from ..modules.select import default_critical, default_envelope

    env_refused = _refusal(lambda: default_envelope(project))
    if env_refused is not None:
        return f"the flight envelope refused its inputs ({env_refused})"
    critical_refused = _refusal(lambda: default_critical(project))
    if critical_refused is not None:
        return ("the flight envelope was balanced, and the critical-condition "
                f"selection that stamps its case identities refused ({critical_refused})")
    return None


def _vn_mass_case_table(project: Project, u: Units) -> Optional[Table]:
    """The mass cases the matrix is balanced over -- the manual's p179 block.

    The one thing Appendix A repeats from another section (OR-195), because the
    condition table's CG column is unreadable without it. It is the **key**, not
    the copy: id, name and the three p179 quantities, where section 2.2 carries
    the fuller table with roles, %MAC and analyses.
    """
    ids = flight_case_ids(project)
    cases = flight_cases(project)
    if not cases:
        return None
    length, mass = u.label("length"), u.label("mass")
    return Table(
        title="Mass cases balanced over the envelope",
        columns=["CG", "Case", f"Weight ({mass})", f"XCG ({length})",
                 f"ZCG ({length})"],
        rows=[[ids[c.name], c.name, u.plain(c.weight_lb, "mass"),
               u.plain(c.xcg, "length"), u.plain(c.zcg, "length")]
              for c in cases],
        note="The CG column is a positional id over the flight cases in entry "
             "order, so that the conditions below can name a loading in one "
             "column; the Case column is the name the rest of this report, the "
             "exported decks and the project file use. Section 2.2 carries the "
             "same cases with their roles, their centres of gravity as a "
             "percentage of MAC, and the analyses each is run for.",
    )


#: The two column groups Appendix A's conditions are printed in (note 44 OR-196).
#:
#: One row per V-n point in both, in the manual's own order, keyed by CG and case
#: -- the split is by **column group**, never by row: no ``FOR CG1 FS=`` block
#: heading returns, and neither table drops or reorders a point. Nineteen columns
#: do not fit A4 landscape at any size the renderer sets (measured 2026-09-07:
#: 662.7pt of content against 424.9pt of page, the column separators alone taking
#: 228pt of 652.85), and the alternatives all cost more than a second heading --
#: merging the four component columns into one loses which structure selected the
#: point, and rounding the loads to the manual's fixed precision replaces the
#: house formatter for one table. Split, both fit with room to spare.
_VN_STATE_COLUMNS = ("CG", "Config", "Altitude (ft)", "Case", "Condition",
                     "V (kt(EAS))", "NZ", "Alpha (deg)", "G corr", "CL")


def _vn_rows(project: Project, env: "EnvelopeResult", u: Units
             ) -> List[Tuple[List[str], List[str]]]:
    """``(state cells, load cells)`` per V-n point, in the envelope's own order.

    Built once and dealt into the two tables, so the split is a presentation of
    one row set rather than two traversals that could fall out of step.
    """
    ids = flight_case_ids(project)
    weights = {c.name: c.weight_lb for c in flight_cases(project)}
    powered = _vn_powered(env)
    out: List[Tuple[List[str], List[str]]] = []
    for p in env.vn:
        # The same derivation ``select`` and ``wing_inertia`` use, read from the
        # owner rather than restated -- a second spelling of ``-dx/W`` here would
        # be a second answer to the question of where the drag went. Every row
        # names a CG case the project carries: ``default_envelope`` refuses a
        # matrix that does not, so the weight lookup cannot come up empty.
        nx = inertia_drag_factor(p.dx, weights.get(p.cg, 0.0), p.thrust_fx)
        cg, case = ids.get(p.cg, p.cg), str(p.case)
        state = [cg, p.config, format_value(p.altitude_ft, "ft"), case, p.condition,
                 format_value(p.v_eas_kt, "kt(EAS)"), format_value(p.nz, "g"),
                 format_value(p.alpha_deg, "deg"), format_value(p.g_corr),
                 format_value(p.cl)]
        loads = [cg, case, p.condition,
                 u.load(p.m_wf, "moment", 0.0), u.load(p.lzw, "force", 0.0),
                 u.load(p.lt, "force", 0.0), u.load(p.dx, "force", 0.0),
                 format_value(nx, "g")]
        if powered:  # the thrust NX is net of (design note 21 §10)
            loads.append(u.load(p.thrust_lb, "force", 0.0))
        loads += [", ".join(r.case_id for r in p.case_refs
                            if r.component == component)
                  for _prefix, component in _VN_COMPONENTS]
        out.append((state, loads))
    return out


def _vn_state_table(project: Project, rows: Sequence[Tuple[List[str], List[str]]]
                    ) -> Optional[Table]:
    """Where and how each point was flown: the first column group of p180-185."""
    if not rows:
        return None
    flaps = flaps_by_config_name(project)
    flapped = sorted(name for name, down in flaps.items() if down)
    flap_state = ("flaps are down in " + ", ".join(flapped) if flapped else
                  "no flaps-down coefficient set is entered for this project, "
                  "so every point here is flaps-up")
    return Table(
        title="Balanced flight conditions: the flight state",
        columns=list(_VN_STATE_COLUMNS),
        rows=[state for state, _loads in rows],
        small=True, data_file=VN_CONDITIONS_CSV,
        note=("One row per balanced point, in the order the envelope produces "
              "them. Config is the aerodynamic coefficient set the point was "
              f"balanced with; {flap_state}. CG is the positional id of the "
              # No "above"/"below": these same words are the header block of
              # ``vn_conditions_csv``, which joins the two tables into one row
              # and has no page to point along (#242).
              "mass case the balanced conditions are listed against. The "
              "balancing loads for these same points, and the case ids they "
              "were selected as, are given against the same CG and case "
              "number. Load factors, angles and "
              "coefficients are dimensionless or in degrees and are not "
              "converted; airspeed is KEAS and altitude feet in both unit "
              "systems."),
    )


def _vn_powered(env: "EnvelopeResult") -> bool:
    """Whether the matrix carries power-on twins (design note 21 §10)."""
    return any(p.power_state == "on" for p in env.vn)


def _vn_factors(project: Project, env: "EnvelopeResult") -> List[float]:
    """The governing table's factor for every case a V-n point is selected as
    (#528): what the load table's note states, since it has no ``SF`` column."""
    from ..safety_factors import table_for

    table = table_for(project)
    return [table.row(ref.load_type).factor
            for point in env.vn for ref in point.case_refs]


def _vn_load_table(rows: Sequence[Tuple[List[str], List[str]]],
                   u: Units, powered: bool = False,
                   factors: Sequence[float] = ()) -> Optional[Table]:
    """What balanced each point, and what it was selected as (OR-196/OR-197).

    With power on, a ``T`` column follows ``NX``: the rated thrust a ``-P``
    point was balanced with, zero on its power-off original."""
    if not rows:
        return None
    force, moment = u.label("force"), u.label("moment")
    thrust_note = (" T is the rated maximum-continuous thrust a '-P' (power-on) "
                   "point is balanced with (design note 21 P-14), and NX is then "
                   "-(DX - T)/W; a power-off point carries none." if powered else "")
    return Table(
        data_file=VN_CONDITIONS_CSV,
        title="Balanced flight conditions: balancing loads and selection (LIMIT)",
        columns=["CG", "Case", "Condition", f"M(W+F) ({moment})",
                 f"LZW ({force})", f"LT ({force})", f"DX ({force})", "NX"]
              + ([f"T ({force})"] if powered else [])
              + [prefix for prefix, _ in _VN_COMPONENTS],
        rows=[loads for _state, loads in rows],
        small=True,
        note=("M(W+F) is the pitching moment of the airplane less its "
              "horizontal tail about the centre of gravity, LZW the lift less "
              "tail normal to the reference, LT the balancing tail load and DX "
              "the drag. All four are LIMIT. A point selected as a case carries "
              f"{_stated_factor_phrase(factors)}, which is applied to none of "
              "them. NX is the inertia drag factor "
              "-DX/W the drag leaves the balance as, which is what carries it "
              "into the mass distribution. The last four columns name the case "
              "ids this point was selected as: blank is the common case, and a "
              "point selected for more than one condition lists all of them."
              + thrust_note),
    )


def applied_set_source(project: Project, component: str):
    """The results one component's applied set is written from (#245).

    The **document's own** producers, named in one place so the issue package's
    ``data/`` builds its ``*_applied_loads.csv`` from exactly what the applied
    appendix prints. Each is the pair the section builder above already calls --
    ``_wing_net`` for B.1, ``_body_net`` for C.1, ``_tail_spanwise`` for D and E
    -- and the gear and the engine take the project itself, their producers
    reading the ground and engine slices directly.

    Returns ``[]``, not a raise, for a component this project has no loads for:
    the file is then absent from the package and its manifest, which is how an
    unproduced artifact has always been stated. G-OR-7's rule, one level out.
    """
    if component == "wing":
        return _wing_net(project)
    if component == "fuselage":
        return _body_net(project)
    if component in ("htail", "vtail"):
        return _tail_spanwise(project, component)
    return project


#: The name Appendix A's file carries in the issue package's ``data/`` (#245).
#:
#: Here rather than in the package's own emitter because the appendix's tables
#: point at it (``Table.data_file``) and the function below *is* it: a name
#: written in two modules is a name that can come to mean two files.
VN_CONDITIONS_CSV = "vn_conditions.csv"

#: The file's column that names the weight and CG case a row was balanced at.
VN_MASS_CASE_COLUMN = "Mass case"


def vn_conditions_csv(project: Project, header_comment: str = "", *,
                      system: UnitSystem = UnitSystem.IMPERIAL) -> str:
    """The balanced V-n conditions as a file (note 44 OR-201).

    Built from :func:`_vn_rows`, the **same row builder** the appendix prints
    from, on the project it is given: G-OR-136 asserts that one project gives one
    set of rows. The package gives it the project as entered, like the deck, and
    the page is built on the FAR 23 reduction (design note 87 D-87.5).

    It carries them in **one** flat row of nineteen columns -- the
    single table OR-196 asked for -- because a file has no page to overrun: the
    page splits those columns into two tables only to be typesettable, and the
    split is presentation, not data.

    Not an applied-load file, and deliberately not on the ``AppliedLoad`` spine
    OR-186 gave the six structural elements. A V-n point is a balanced flight
    *state* -- a speed, a load factor, an attitude and the four loads that
    balance it -- not a load at a point, and forcing it into a six-component row
    is the defect the load-case index measures from the other side. It is
    written in the **human** channel for the same reason: it is a companion to
    the report, not to a deck.

    Empty text when the project has no envelope, which is how every other
    optional bundle member states the same thing.
    """
    env = _vn_envelope(project)
    if env is None:
        return ""
    u = Units(system)
    rows = _vn_rows(project, env, u)
    state, loads = _vn_state_table(project, rows), _vn_load_table(rows, u, _vn_powered(env), _vn_factors(project, env))
    if state is None or loads is None:
        return ""
    # The loads half repeats CG, Case and Condition so that each printed table
    # reads alone; joined back into one row here, they would be three duplicate
    # columns, so the first three are dropped rather than renamed.
    # The page reads the CG id against the mass-case table printed above it; a
    # file has no such table, so it states the mass case's name beside the id
    # (design note 92: a row is looked up by its Case number and must then say
    # what defines the run).
    names = {cg_id: name for name, cg_id in flight_case_ids(project).items()}
    buf = _io.StringIO()
    writer = csv_text.writer(buf)
    writer.writerow([state.columns[0], VN_MASS_CASE_COLUMN, *state.columns[1:],
                     *loads.columns[3:]])
    for s_row, l_row in zip(state.rows, loads.rows):
        writer.writerow([s_row[0], names.get(s_row[0], s_row[0]), *s_row[1:], *l_row[3:]])
    # The two tables' own notes, in band (#242, 2026-09-08 review C4). They are
    # what define M(W+F), LZW, LT, DX and NX and state that all five are LIMIT;
    # on the page they sit under the tables, and a file forwarded on its own had
    # nineteen columns and no definition of five of them. Read off the Table
    # objects this function already built rather than restated here, so the file
    # and the page cannot come to say different things about one column.
    from .tables import VN_CASE_COLUMN

    key = (f"Case is the key of a row: unique in this file, and the number the "
           f"case index states under '{VN_CASE_COLUMN}' for every case taken "
           f"from a balanced condition. It holds within this package; across "
           f"revisions of a project a run is matched on Condition, Config, "
           f"{VN_MASS_CASE_COLUMN} and Altitude. {VN_MASS_CASE_COLUMN} is the name "
           "of the weight and CG case the CG id stands for.")
    return (header_comment + csv_text.note_block(state.note) + csv_text.note_block(loads.note)
            + csv_text.note_block(key) + buf.getvalue())


def _vn_appendix(project: Project, *, system: UnitSystem,
                 plan: Sequence[SectionPlan]) -> Section:
    """Appendix A -- the balanced V-n conditions every section selects from."""
    del plan
    env = _vn_envelope(project)
    if env is None:
        return Section("", absent_reason=_absence(
            "the flight envelope was not produced for this project, so there "
            "are no balanced conditions to list.", _vn_refusal(project)), page_break=True)
    u = Units(system)
    rows = _vn_rows(project, env, u)
    tables = [t for t in (_vn_mass_case_table(project, u),
                          _vn_state_table(project, rows),
                          _vn_load_table(rows, u, _vn_powered(env), _vn_factors(project, env))) if t is not None]
    if not tables:
        return Section("", absent_reason=(
            "the flight envelope produced no balanced conditions for this "
            "project."), page_break=True)
    selected = sum(1 for p in env.vn if p.case_refs)
    return Section("", body=[
        f"Every balanced flight condition the envelope produces: "
        f"{len(env.vn)} points, over the mass cases, configurations and "
        f"altitudes below. This is the set the wing, fuselage and empennage "
        f"conditions are selected from: {selected} of these rows are "
        f"named as a critical condition somewhere in this report, and the "
        f"remainder are the candidates they were chosen against. A selection "
        f"whose candidate set is not published is a claim rather than a "
        f"result, which is why the whole matrix is here.",
        "Engine mount and landing gear cases do not appear. They are minted "
        "from engine geometry and from ground attitudes at prescribed load "
        "factors, not from the flight envelope, so no V-n point is their "
        "source and there is no column for them; their conditions are listed "
        "in their own sections.",
        _VN_THRUST_NOTE,
        "The inputs this matrix was balanced from are not echoed here: the "
        "project file the analysis was run from is the record of them, exact "
        "and complete, and a table transcribing it could only disagree with it.",
        # The single nineteen-column set OR-196 asked for is split here only to
        # be typesettable, and the page says so (#240 R23).
        "The matrix is one set of nineteen columns, printed as two tables "
        "because it does not fit the page as one: the flight state, then the "
        "balancing loads, row for row in the same order. The data file "
        "vn_conditions.csv carries all nineteen in one flat row.",
    ], tables=tables, page_break=True, landscape=True)


# --------------------------------------------------------------------------- #
# Dispatch
# --------------------------------------------------------------------------- #
#: Step key -> the builder that produces its section body.
#:
#: A step with no entry renders as its plan state, which is how a not-yet-built
#: section stays a stated placeholder rather than an empty heading.
#:
#: The builders share one signature so that this stays a table of callables
#: rather than four shapes and a dispatch that knows which is which. ``plan`` is
#: unused by three of them today -- hence the ARG001 waivers -- because only a
#: builder that cross-references another section needs it, and section 2.4 is
#: the first that does.
BUILDERS = {
    "configuration_layout": _geometry,
    "weight_mass": _weights,
    "structural_speeds": _speeds,
    "flight_envelope": _envelope,
    "wing_loads": _wing_loads,
    "fuselage_loads": _fuselage_loads,
    # *Split* section keys, not step keys (OR-129).
    "htail_loads": _htail_loads,
    "vtail_loads": _vtail_loads,
    # Sections 7-9: a pressure over a surface Section 2 already draws, and no
    # appendix of their own (note 44 §19, OR-147).
    "aileron_loads": _aileron_loads,
    "flap_loads": _flap_loads,
    "tab_loads": _tab_loads,
    # Section 10: six components at one point, and no appendix either -- an
    # engine mount takes a point load, not a distribution (note 44 §20).
    "engine_mount": _engine_mount,
    # Section 11: the suite's only time-marching analysis, and the only section
    # whose loads are carried by *another* section's appendix -- the recovered
    # cases are fin design conditions and travel with them (note 44 §21, OR-172).
    "one_engine_out": _one_engine_out,
    # Section 12: the ground loads, and the last analysis-body section. The only
    # one whose appendix is indexed by case rather than by station -- a gear leg
    # is a point and 33 conditions act at it (note 44 §22, OR-188).
    "landing_loads": _landing_loads,
}

#: Appendix title -> the builder that produces its body.
#:
#: Separate from :data:`BUILDERS` because an appendix is not a step: it is keyed
#: by the slot it occupies, and a reserved slot has no builder at all -- which is
#: what makes "reserved" renderable rather than a special case in the loop.
APPENDIX_BUILDERS = {
    VN_CONDITIONS: _vn_appendix,
    WING_LOAD_STATIONS: _station_appendix,
    BODY_LOAD_STATIONS: _body_station_appendix,
    HTAIL_LOAD_STATIONS: _htail_station_appendix,
    VTAIL_LOAD_STATIONS: _vtail_station_appendix,
    GEAR_LOAD_CASES: _gear_appendix,
    LUMPING_COMPARISON: _lumping_appendix,
}


def build_section(project: Project, entry: SectionPlan,
                  results: Mapping[str, Optional[ModuleResult]], *,
                  system: UnitSystem,
                  plan: Sequence[SectionPlan]) -> Section:
    """One analysis section, headed and either built or stated as absent.

    A section that is not included carries its state's lead and reason and no
    content -- the states are :mod:`.oracle_content`'s to decide, and this
    module only renders what it was told.
    """
    from .oracle_content import heading

    title = heading(entry.number, entry.title)
    builder = BUILDERS.get(entry.step_key)
    if not entry.included or builder is None:
        return Section(title,
                       absent_reason=entry.reason,
                       absent_lead=entry.lead or "Not analysed")
    section = builder(project, results, system=system, plan=plan)
    if section.absent_reason and not section.body and not section.tables:
        # A builder can only discover an absence the plan could not: the plan
        # tests that a step's *slices* are populated, and a module can still
        # decline to produce a result from populated ones. It renders as the
        # ABSENT state, through that state's own lead, so a builder cannot word
        # absence a second way (found while building Section 10; the same hole
        # was under every builder that returns one).
        from .oracle_content import STATE_TEXT, SectionState

        return Section(title, absent_reason=section.absent_reason,
                       absent_lead=STATE_TEXT[SectionState.ABSENT][0])
    return Section(title, body=section.body, tables=section.tables,
                   figures=section.figures,
                   subsections=_numbered(entry.number, section.subsections))


def _numbered(parent: str, subsections: Sequence[Section]) -> List[Section]:
    """A builder's own subsections, numbered under ``parent``.

    A step that renders as subsections (section 3) titles them and does not
    number them, exactly as a *group* of steps does not number its members --
    :func:`sloads.report.oracle_content.subsection_number` is the one owner of
    the child form, and a builder that wrote "3.1" into a title would be a
    second numbering scheme that cannot renumber itself when a section is
    inserted above it.
    """
    from .oracle_content import heading, subsection_number

    return [replace(child, title=heading(subsection_number(parent, index),
                                         child.title))
            for index, child in enumerate(subsections)]


def _load_file_note(section: Section) -> List[str]:
    """The sentence an appendix with a named load file prints (note 87 D-87.7).

    Fixed wording, whatever the project: a page may not move on a field outside
    the FAR 23 inputs (G-OR-6), so it cannot say whether its rows and the file's
    differ here -- only that they can, and which one goes with the deck.
    """
    def names(s: Section) -> List[str]:
        own = [t.data_file for t in s.tables if t.data_file]
        return own + [n for child in s.subsections for n in names(child)]

    files = list(dict.fromkeys(names(section)))
    if not files:
        return []
    listed = ", ".join(f"``data/{name}``" for name in files)
    return [f"The package file {listed} is built on the project as entered, as the "
            "exported deck is, and the package's own list of files says so if it "
            "could not be built. This appendix is built on the FAR 23 programs' "
            "inputs only, so the file can hold more cases, and different loads "
            "for the same case. Beside the deck, use the file and not this appendix."]


def build_appendix(project: Project, entry: SectionPlan,
                   results: Mapping[str, Optional[ModuleResult]], *,  # noqa: ARG001
                   system: UnitSystem,
                   plan: Sequence[SectionPlan]) -> Section:
    """One appendix, lettered and either built or stated as reserved (OR-50).

    The same shape as :func:`build_section` and deliberately not folded into it:
    an appendix is lettered rather than numbered, and its state comes from the
    slot and its step rather than from a plan row of its own.
    """
    from .oracle_content import appendix_heading, appendix_letter

    title = appendix_heading(entry.title)
    builder = APPENDIX_BUILDERS.get(entry.title)
    if not entry.included or builder is None:
        return Section(title, absent_reason=entry.reason,
                       absent_lead=entry.lead or "Not analysed",
                       page_break=True)
    section = builder(project, system=system, plan=plan)
    return Section(title, body=section.body + _load_file_note(section),
                   tables=section.tables,
                   figures=section.figures,
                   # An appendix' children are lettered from their parent by the
                   # same owner a section's are numbered from theirs, so "B.1"
                   # cannot be written down anywhere but here.
                   subsections=_numbered(appendix_letter(entry.title),
                                         section.subsections),
                   absent_reason=section.absent_reason,
                   absent_lead=section.absent_lead,
                   page_break=section.page_break,
                   landscape=section.landscape)



# --------------------------------------------------------------------------- #
# The figure catalogue's builders (design note 60, D-60.1 / D-60.3)
# --------------------------------------------------------------------------- #
# **One producer set, two renderers.** Everything below already existed: each
# function here is the figure expression that was written inline in a section
# builder, lifted out and given a name. The section builder now calls it, so
# there is exactly one construction of each figure and the document and the GUI
# cannot draw different pictures of the same quantity -- which is the whole of
# D-60.1, and the reason note 60 withdrew D-57.4's "written fresh".
#
# **Signature.** ``(project, *, system, results=None)``. ``results`` is the
# ``run_sections`` mapping and is accepted by every builder so the catalogue can
# call them uniformly; a builder that does not need it says so by ignoring it,
# which is also how ``sloads.report.figures`` states the pre-run tier. Where a
# section builder passed a cross-reference into a caption (``assessed``,
# ``critical``) the parameter is kept with an empty default: a GUI page has no
# section plan and no section numbers to point at, and an empty reference
# renders as no reference rather than as a dangling one.
#
# **Lists, not single figures.** A family is a kind of drawing and several of
# these emit a run of them (the V-n diagrams, the ground attitudes, the OEI
# marches), so every builder returns a list even where today it is always one.


def geometry_figures(project: Project, *, system: UnitSystem,
                     results: Optional[Mapping[str, Optional[ModuleResult]]] = None,
                     ) -> List[Figure]:
    """2.1's planforms -- one per main surface (OR-45).

    ``results`` supplies nothing but the wing area printed in the legend, which
    ``structural_speeds`` produces; without it the outline is drawn and the
    legend entry carries the surface's name alone. That is what keeps this
    figure in the pre-run tier: the drawing is the entered planform.
    """
    area = None
    if results is not None:
        speeds = _conditions(results.get("structural_speeds"), system)
        area = _by_key(_find(speeds, "Structural design speeds")).get("wing_area_s")
    areas = _region_areas(project, area, system)
    return [_planform_figure(project, key, parent, figure_title, children,
                             frame, areas, system)
            for key, parent, figure_title, children, frame in _PLANFORM_FIGURES]


def airplane_view_figures(project: Project, *, system: UnitSystem,
                          results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                          ) -> List[Figure]:
    """2.1's airplane three-view, after the planforms (design note 69 D-69.15).

    Pre-run: every element is entered geometry read through its owner, and
    ``results`` is not consulted -- the drawing is the configuration before
    any program has run on it.
    """
    return [_airplane_view_figure(project, frame=frame, key=key, title=title,
                                  view=view, system=system)
            for frame, key, title, view in _AIRPLANE_VIEWS]


def weight_cg_figures(project: Project, *, system: UnitSystem,
                      results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                      ) -> List[Figure]:
    """2.2's weight and centre-of-gravity envelope."""
    return [_weight_cg_figure(project, system)]


def mass_view_figures(project: Project, *, system: UnitSystem,
                      results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                      ) -> List[Figure]:
    """2.2's mass three-view (#388): the weight data base placed on the
    airplane, one bubble per row, in the three frames of the airplane
    three-view. Pre-run: entered data and the derived mass slice; ``results``
    is not consulted."""
    return [_mass_view_figure(project, frame=frame, key=key, title=title,
                              view=view, system=system)
            for frame, key, title, view in _MASS_VIEWS]


def speed_altitude_figures(project: Project, *, system: UnitSystem,  # noqa: ARG001
                           results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                           ) -> List[Figure]:
    """The speed and altitude envelope the V-n diagrams are slices of."""
    return [_speed_altitude_figure(project)]


def vn_figures(project: Project, *, system: UnitSystem,  # noqa: ARG001
               results: Optional[Mapping[str, Optional[ModuleResult]]] = None,
               ) -> List[Figure]:
    """One V-n diagram per loading and altitude analysed.

    The one family that genuinely needs the module results: the boundary is the
    set of balanced conditions ``flight_envelope`` produced, and the speed lines
    are ``structural_speeds``'. With no results it draws nothing and says so,
    rather than drawing an envelope from a second derivation of its own.
    """
    if not results:
        return [Figure(key="vn_0", family="vn", title="Flight envelope",
                       absent_reason=("the flight envelope has not been run "
                                      "for this project yet."))]
    conditions = _conditions(results.get("flight_envelope"), system)
    blocks = _blocks(conditions)
    speeds = _by_key(_find(_conditions(results.get("structural_speeds"), system),
                           "Structural design speeds"))

    def vlines(cases: Mapping[str, ConditionResult]) -> List[Tuple[str, float]]:
        lines = _FLAPS_DOWN_VLINES if _is_flaps_down_block(cases) else _ENVELOPE_VLINES
        return [(name, float(speeds[key].value)) for name, key in lines if key in speeds]

    return [_envelope_figure(block, cases, vlines(cases), index)
            for index, (block, cases) in enumerate(blocks)]


#: How many CG stations the trim sweep is evaluated at.
#:
#: Fifteen, which is the retiring page's own default and is enough for the
#: curvature the balance actually has. It is a **fixed** number here and not a
#: control: note 60 §9 defers the interactive sweep -- the reference loading, the
#: station range and the count as widgets -- and ports the two figures, so what
#: this produces is one determined drawing that a document can print and a page
#: can show, not a sweep a reader drives.
_TRIM_STATIONS = 15

#: The trim conditions plotted, in the order ``trim_sweep`` returns them.
_TRIM_STYLES = ("solid", "dashed", "dotted")


def _trim_reference(project: Project):
    """The loading the sweep holds fixed: the heaviest FLIGHT case.

    Chosen rather than offered, because a document cannot ask. The heaviest case
    is the one whose balancing tail load is largest, so a reader comparing the
    curve against the section's own balanced conditions is looking at the
    governing one rather than at whichever case happened to be entered first.
    """
    cases = [c for c in flight_cases(project) if c.weight_lb]
    # Through ``picks.extreme``: a keyed built-in max() lets two equally heavy
    # loadings land either side of each other by an ulp on a different libm,
    # and the figure would then be swept at a different case on a different
    # machine (the platform-stability guard).
    return extreme(cases, lambda c: c.weight_lb) if cases else None


def _trim_stations(project: Project) -> List[float]:
    """The CG stations swept: the entered range, widened if it is a point."""
    stations = [c.xcg for c in flight_cases(project) if c.xcg is not None]
    if not stations:
        return []
    lo, hi = min(stations), max(stations)
    if hi - lo < 1e-6:
        # A single distinct station is still worth a curve -- it is the CG the
        # airplane is trimmed at -- so it is widened by +-5% MAC rather than
        # collapsing the axis onto one point.
        ref = mac_reference(project)
        pad = 0.05 * ((ref.mac if ref is not None else 0.0) or 12.0)
        lo, hi = lo - pad, hi + pad
    step = (hi - lo) / (_TRIM_STATIONS - 1)
    return [lo + i * step for i in range(_TRIM_STATIONS)]


def _trim_tail_load_figure(project: Project, system: UnitSystem) -> Figure:
    """Balancing tail load against CG station, for the three 1-g trim conditions.

    Note 60 §1.1 figure 3. The balance is not re-derived here: ``trim_sweep``
    re-runs FLTLOADS subroutine 3900 itself, which is why a station coinciding
    with a project CG case reproduces that case's balanced load exactly -- and
    why the project's own cases are overlaid as markers, so the identity is
    visible rather than asserted.
    """
    from ..modules.flight_envelope import trim_sweep

    key, title = "trim_tail_load", "Balancing tail load against CG"
    reference = _trim_reference(project)
    stations = _trim_stations(project)
    if reference is None or not stations:
        return Figure(key=key, title=title, absent_reason=(
            "the project enters no weight and centre-of-gravity cases, so "
            "there is no loading to sweep the trim of."))
    try:
        curves = trim_sweep(project, weight_lb=reference.weight_lb,
                            zcg=reference.zcg, xcg_stations=stations)
    except (MissingInputError, ValueError, ZeroDivisionError) as exc:
        return Figure(key=key, title=title,
                      absent_reason=f"the trim could not be swept: {exc}")
    u = Units(system)
    series = [Series(curve.condition,
                     [u.plain_value(x, "length") for x in curve.xcg_in],
                     [u.plain_value(lt, "force") for lt in curve.lt_lb],
                     style=style)
              for curve, style in zip(curves, _TRIM_STYLES * 4)]
    points = [(case.name, u.plain_value(case.xcg, "length"),
               u.plain_value(lt, "force"))
              for case in flight_cases(project)
              if case.xcg is not None
              and math.isclose(case.weight_lb or 0.0, reference.weight_lb,
                               rel_tol=1e-9)
              for lt in (_trim_at(curves, case.xcg),) if lt is not None]
    return Figure(
        key=key, title=title,
        data=PlotData(f"CG station Xcg ({u.label('length')})",
                      f"Balancing tail load LT ({u.label('force')}, LIMIT)",
                      series, points, points_label="Design CG cases"),
        caption=(
            f"Swept at {u.plain(reference.weight_lb, 'mass')} and waterline "
            f"{u.plain(reference.zcg, 'length')} -- the heaviest loading -- with "
            f"every other input held. Positive LT is up. A forward centre of "
            f"gravity needs more tail download to trim, so LT falls as the "
            f"centre of gravity moves forward. The marked cases are this "
            f"project's own at that weight; they lie on the curve because the "
            f"sweep re-runs the same balance, and the LIMIT loads delivered "
            f"for them are in this section's own tables."))


def _trim_at(curves: Sequence[object], station: float) -> Optional[float]:
    """The first curve's load at ``station``, where the sweep evaluated it."""
    for curve in curves:
        for x, lt in zip(getattr(curve, "xcg_in", ()), getattr(curve, "lt_lb", ())):
            if math.isclose(x, station, rel_tol=1e-9, abs_tol=1e-9):
                return float(lt)
    return None


def _static_margin_figure(project: Project, system: UnitSystem) -> Figure:  # noqa: ARG001
    """Static margin against CG, over the same stations the trim is swept at.

    ``system`` is taken and not used: both axes are per cent of the mean
    aerodynamic chord, which is the same number in either unit system. Kept in
    the signature so the two trim figures are built the same way, and stated
    here so the absence reads as a property of the figure rather than as an
    omission.

    Note 60 §1.1 figure 4. The neutral point is the Configuration module's
    tail-volume estimate, read from the module rather than recomputed, and the
    MAC reference is the planform's -- the same one the neutral point is stated
    against, because a weight-envelope override would put the two curves in
    different frames (#80).
    """
    key, title = "static_margin", "Static margin against CG"
    stations = _trim_stations(project)
    if not stations:
        return Figure(key=key, title=title, absent_reason=(
            "the project enters no weight and centre-of-gravity cases, so "
            "there is no centre-of-gravity range to state a margin over."))
    # Through the registry, not imported directly: a runner handed out by
    # :func:`sloads.registry.get` has been past the governing safety-factor
    # table, and a direct import is the one way back to an unstamped result
    # (#177).
    from ..registry import get as get_module

    try:
        conditions = get_module("configuration")(project).conditions
    except (MissingInputError, ValueError, ZeroDivisionError, KeyError) as exc:
        return Figure(key=key, title=title, absent_reason=(
            f"the tail-volume neutral point could not be computed: {exc}"))
    values = {v.key: v.value for c in conditions for v in c.values}
    np_pct = values.get("neutral_point_pct_mac")
    xlemac = values.get("xle_mac_station_of_mac_le")
    mac_in = values.get("mac")
    if np_pct is None or xlemac is None or not mac_in:
        return Figure(key=key, title=title, absent_reason=(
            "this project carries no parametric layout with a horizontal-tail "
            "area and arm, so the tail-volume neutral point the margin is "
            "measured from is not available."))
    ref = MacReference(xlemac, mac_in, "planform", "wing")
    pct = [station_to_pct_mac(x, ref) for x in stations]
    vlines = []
    envelope = project.weight.envelope if project.weight is not None else None
    for label, limit in (("Forward limit", getattr(envelope, "fwd_gross_pct_mac", None)),
                         ("Aft limit", getattr(envelope, "aft_gross_pct_mac", None))):
        if limit:
            vlines.append((label, float(limit)))
    return Figure(
        key=key, title=title,
        data=PlotData("Centre of gravity (%MAC)", "Static margin (%MAC)",
                      [Series("Static margin", pct, [np_pct - p for p in pct])],
                      vlines=vlines),
        caption=(
            f"Static margin is the neutral point less the centre of gravity, "
            f"both in per cent of the mean aerodynamic chord; the neutral point "
            f"is {format_value(np_pct, '%MAC')} %MAC from the tail-volume estimate. It "
            f"is stated because it is what makes the balancing tail load above "
            f"the sign it is, and it is not a load: nothing in this report is "
            f"sized to it, no safety factor applies to it, and this analysis "
            f"makes no stability finding."))


def trim_figures(project: Project, *, system: UnitSystem,
                 results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                 ) -> List[Figure]:
    """The two trim and stability figures note 60 §7 moved into the port list.

    The *sweep* -- a reader choosing the loading, the range and the station
    count -- stays deferred (§9). These are the two drawings it produced, built
    once from what the project already states.
    """
    return [_trim_tail_load_figure(project, system),
            _static_margin_figure(project, system)]


def wing_axis_figures(project: Project, *, system: UnitSystem,
                      results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                      ) -> List[Figure]:
    """3.1's loads reference axis drawn on the wing planform."""
    return [_lra_planform_figure(project, _wing_net(project), system)]


def wing_span_load_figures(project: Project, *, system: UnitSystem,
                           results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                           ) -> List[Figure]:
    """3.1's span loading, clean and flaps down."""
    _curves, config = _aero_curves(project)
    clmax = getattr(config, "stall_cl", None) or None
    return [_span_load_figure(project, clmax, system),
            _flaps_down_span_load(project, system)]


def wing_mass_span_figures(project: Project, *, system: UnitSystem,
                           results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                           ) -> List[Figure]:
    """3.1's wing spanwise mass (design note 71 D-71.10, #383)."""
    return [_wing_mass_span_figure(project, system)]


def _wing_mass_span_figure(project: Project, system: UnitSystem) -> Figure:
    """The panel mass WINGINER spreads per strip, for each FLIGHT case's mass
    state, with that state's point masses marked at their butt lines and
    sized by weight (``Series.sizes``, #388).

    Read through :func:`sloads.modules.wing_inertia.inertia_units` -- the
    strip sweep the module integrates -- at each state's panel weight and
    point list from :func:`sloads.mass_distribution.wing_mass_state`, so the
    drawing and the delivered inertia loads come from one sweep. The owner
    asked for it when the wing's mass inputs moved to the weight page (note
    71 Q4): the analysis page shows what it spreads. Not a load: nothing is
    scaled and no factor applies.
    """
    from ..cg_cases import flight_cases
    from ..derived_geometry import wing_plane
    from ..mass_distribution import wing_mass_state
    from ..modules.wing_inertia import inertia_units

    key, title = "wing_mass_span", "Wing spanwise mass"
    name = _wing_surface_name(project)
    geometry = project.geometry
    surface = geometry.by_name(name) if geometry is not None else None
    wm = project.wing_mass
    if surface is None or wm is None:
        return Figure(key=key, title=title, absent_reason=(
            "the project carries no wing planform and wing-mass record to spread "
            "a panel mass over"))
    scale, length_units = _length_channel(system)
    mass_units = "kg" if system is UnitSystem.SI else "lb"
    mass_f = 1.0 if system is UnitSystem.IMPERIAL else _EXTRA_DIMENSIONS["mass"][0]
    try:
        plane = wing_plane(project, name)
    # refusal: no wing plane, no strip sweep; the absence is stated
    except ValueError as exc:
        return Figure(key=key, title=title, absent_reason=f"the wing plane cannot be resolved: {exc}")
    faults = tank_faults(project, in_use=True)
    if faults:
        return Figure(key=key, title=title, absent_reason="; ".join(faults))

    cases = flight_cases(project)
    names: List[Optional[str]] = [c.name for c in cases] if cases else [None]
    series: List[Series] = []
    points: List[Tuple[str, float, float]] = []
    styles = ("solid", "dashed", "dotted", "dashdotted", "densely dashed", "densely dotted",
              "loosely dashed", "loosely dotted")
    # Several cases often share one mass state: one curve, every case named.
    # The state is the panel weight AND the point masses -- cases with one
    # panel and different wing fuel are different states, and grouping on the
    # panel alone drew one case's fuel under cases that carry none.
    grouped: Dict[Tuple[float, Tuple[Tuple[str, float, float], ...]],
                  Tuple[List[str], Any, Any]] = {}
    for case_name in names:
        label = case_name if case_name is not None else "data base"
        state = wing_mass_state(project, case_name)
        # exact: one derivation, one float each
        group = (state.panel_weight_lb,
                 tuple(sorted((pm.name, pm.weight_lb, pm.y) for pm in state.point_masses)))
        if group in grouped:
            grouped[group][0].append(label)
            continue
        try:
            units = inertia_units(surface, wm, *plane, panel_weight_lb=state.panel_weight_lb,
                                  point_masses=state.point_masses)
        # refusal: a state the sweep cannot spread is left out
        except ValueError:
            continue
        grouped[group] = ([label], units, state)
    for index, (labels, units, state) in enumerate(grouped.values()):
        ye = list(units.ye)
        w = list(units.w)
        widths = [abs(b - a) for a, b in zip(ye, ye[1:])]
        widths.append(widths[-1] if widths else 1.0)
        density = [wi / dy * mass_f / scale if dy else 0.0 for wi, dy in zip(w, widths)]
        series.append(Series(" / ".join(labels), [y * scale for y in ye], density,
                             style=styles[index % len(styles)]))
        # One curve per tank: a dry bay between two is a gap, not a line across it.
        tanks: Dict[str, Dict[float, float]] = {}
        for it in state.point_rows:
            tank = tank_of(it, project)
            for strip in tank_strips(tank, project) if tank is not None else []:
                fuel = tanks.setdefault(tank.name, {}) if tank is not None else {}
                fuel[strip.y] = fuel.get(strip.y, 0.0) + strip.fraction * it.weight_lb / strip.length
        for tank_name, fuel in tanks.items():
            series.append(Series(f"Fuel in {tank_name} ({' / '.join(labels)})",
                                 [y * scale for y in sorted(fuel)],
                                 [fuel[y] * mass_f / scale for y in sorted(fuel)], style="dashed"))
        for pm in (it for it in state.point_rows if not it.tank.strip()):
            points.append((f"{pm.name} ({labels[0]})", pm.y * scale, pm.weight_lb * mass_f))
    if not series:
        return Figure(key=key, title=title, absent_reason=(
            "no FLIGHT mass state could be spread over the wing"))
    if points:
        series.append(Series("Point masses (weight on hover)",
                             [p[1] for p in points], [0.0 for _ in points],
                             style="mark=diamond*", marker=True,
                             labels=[f"{p[0]}: {format_value(p[2], mass_units)} {mass_units}" for p in points],
                             sizes=[p[2] for p in points]))
    caption = (
        f"The wing panel mass WINGINER spreads per strip, as a density ({mass_units}/"
        f"{length_units}) against the butt line, for each FLIGHT case's mass state "
        "-- the panel weight the case's loading gives (design note 63) over the "
        "tip/root density ratio and inboard rib entered on the weight page -- read "
        "through the module's own strip sweep (inertia_units), so this drawing and "
        "the inertia loads come from one sweep. "
        + ("Each diamond on the axis is a point mass the case hangs on the wing, "
           "its area the weight. " if points else "")
        + ("Each fuel curve is the fuel lying in one tank, between the tank's ends "
           "(design note 86). " if any(s.name.startswith("Fuel in ") for s in series) else "")
        + "Not a load: nothing is scaled and no factor applies.")
    return Figure(key=key, title=title,
                  data=PlotData(f"Butt line Y ({length_units})",
                                f"Panel mass density ({mass_units}/{length_units})", series),
                  caption=caption)


def aero_curve_figures(project: Project, *, system: UnitSystem,  # noqa: ARG001
                       results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                       ) -> List[Figure]:
    """3.1's airplane-less-tail lift and pitching-moment curves."""
    curves, config = _aero_curves(project)
    return [_aero_curve_figure(curves, config, *spec)
            for spec in _AERO_CURVE_FIGURES]


def wing_distribution_figures(project: Project, *, system: UnitSystem,
                              results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                              assessed: str = "") -> List[Figure]:
    """3.5's net wing distributions, every selected case on each axes."""
    net = _wing_net(project)
    return [_distribution_figure(net, key, attr, dim, title, system, assessed)
            for key, attr, dim, title in _DISTRIBUTION_FIGURES]


def body_side_view_figures(project: Project, *, system: UnitSystem,
                           results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                           ) -> List[Figure]:
    """4's fuselage mass, beam and load-introduction side view."""
    return [_body_side_view(project, system)]


def body_distribution_figures(project: Project, *, system: UnitSystem,
                              results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                              critical: str = "") -> List[Figure]:
    """4's net fuselage distributions."""
    return [_body_distribution_figure(net, key, attr, dim, title, system,
                                      critical)
            for net in (_body_net(project),)
            for key, attr, dim, title in _BODY_DISTRIBUTION_FIGURES]


def tail_axis_figures(project: Project, *, system: UnitSystem,
                      results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                      ) -> List[Figure]:
    """5.1 and 6.1's loads reference axes, one per tail surface."""
    return [_tail_lra_planform_figure(project, component,
                                      _tail_spanwise(project, component), system)
            for component in _TAIL_SURFACES]


def tail_chord_figures(project: Project, *, system: UnitSystem,
                       results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                       ) -> List[Figure]:
    """5.3 and 6.3's chordwise net pressures, one per tail surface."""
    return [_tail_chord_figure(_tail_chordwise(project, component), component,
                               system)
            for component in _TAIL_SURFACES]


def aileron_figures(project: Project, *, system: UnitSystem,
                    results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                    ) -> List[Figure]:
    """Section 7's aileron pressure profile and its place on the wing."""
    records = _control_records(project, "aileron")
    hinge = next((s.x for s in sorted(records[0].stations, key=lambda s: s.x)
                  if s.x not in (0.0, 1.0)), None) if records else None
    return [
        _control_chord_figure(records, key="chordwise_aileron",
                              title="Aileron chordwise pressure (LIMIT)",
                              surface="aileron", host="wing", system=system,
                              hinge=hinge),
        _control_locator_figure(project, key="locator_aileron",
                                title="The aileron on the wing",
                                surface="aileron", host="wing", system=system),
    ]


def flap_figures(project: Project, *, system: UnitSystem,
                 results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                 ) -> List[Figure]:
    """Section 8's flap pressure profile and its place on the wing."""
    records = _control_records(project, "flap")
    return [
        _control_chord_figure(records, key="chordwise_flap",
                              title="Flap chordwise pressure (LIMIT)",
                              surface="flap", host="wing", system=system),
        _control_locator_figure(project, key="locator_flap",
                                title="The flap on the wing",
                                surface="flap", host="wing", system=system),
    ]


def tab_figures(project: Project, *, system: UnitSystem,
                results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                ) -> List[Figure]:
    """Section 9's tab pressure profiles and their places on their hosts."""
    records = _control_records(project, "tab")
    specs = list(getattr(project.tab_loads, "tabs", ()) or ())
    scale, _units = _length_channel(system)
    figures: List[Figure] = []
    for index, (record, spec) in enumerate(zip(records, specs)):
        host = _TAB_HOSTS.get((spec.surface or "").strip().lower(), "elevator")
        printed = _REGION_NAMES.get(host, host).lower()
        figures.append(replace(_control_chord_figure(
            [record], key=f"chordwise_tab_{index}",
            title=f"Tab chordwise pressure, {printed} (LIMIT)",
            surface=host, host=_CONTROL_HOSTS.get(host, ("htail", "butt", "z"))[0],
            system=system, label="tab"), family="chordwise_tab"))
        extra, note = _tab_rectangle(project, spec, host, scale)
        figures.append(replace(_control_locator_figure(
            project, key=f"locator_tab_{index}",
            title=f"The tab on the {printed}",
            surface=host,
            host=_CONTROL_HOSTS.get(host, ("htail", "butt", "z"))[0],
            system=system, extra=extra, extra_note=note, label="tab"),
            family="locator_tab"))
    return figures


def engine_view_figures(project: Project, *, system: UnitSystem,
                        results: Optional[Mapping[str, Optional[ModuleResult]]] = None,
                        ) -> List[Figure]:
    """Section 10's three views of the engine installation."""
    records = _engine_records(project, results or {})
    return [_engine_view_figure(project, records, frame=frame, key=key,
                                title=title, view=view, system=system)
            for frame, key, title, view in _ENGINE_VIEWS]


def oei_figures(project: Project, *, system: UnitSystem,
                results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                ) -> List[Figure]:
    """Section 11's yaw response and fin load history, per plotted case."""
    return _oei_figures(_oei_cases(project), system)[0]


def attitude_figures(project: Project, *, system: UnitSystem,
                     results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                     ) -> List[Figure]:
    """Section 12's three ground attitudes."""
    return [_attitude_figure(project, index, system=system)
            for index in range(len(_GROUND_ATTITUDES))]


# --------------------------------------------------------------------------- #
# The beam model drawn -- Appendix G and the Beam Model page (note 67 D-67.4)
# --------------------------------------------------------------------------- #
#: The four views, in page order: ``(frame, key, title, view)``. The three
#: orthographic frames are the engine views' (:data:`_PLANFORM_AXES`), so the
#: two drawings of the airplane in this document share their axes and their
#: outlines; ``iso`` is this figure's own.
_BEAM_VIEWS: Tuple[Tuple[str, str, str, str], ...] = (
    ("iso", "lra_beam_iso", "The beam model, isometric",
     "Seen from above, ahead and to the left"),
    ("butt", "lra_beam_plan", "The beam model in plan view",
     "Looking down on the airplane"),
    ("water", "lra_beam_side", "The beam model in side view",
     "Looking at the left-hand side of the airplane"),
    ("front", "lra_beam_front", "The beam model in front view",
     "Looking aft, from ahead of the airplane"),
)

#: The family every view belongs to (note 60 D-60.2): one kind of drawing at
#: four keys.
BEAM_FAMILY = "lra_beam_model"

#: Each CBAR section family's legend name and line. Weight and dash rather than
#: colour, for §4.3's greyscale rule; the wing heaviest, because it is the
#: member the deliverable is first read for.
_BEAM_STYLES = {
    "wing": ("Wing beam", "very thick"),
    "fuselage": ("Fuselage beam", "thick"),
    "htail": ("Horizontal tail beam", "thick, densely dashed"),
    "vtail": ("Fin beam", "thick, dashdotted"),
}

#: The owned nodes drawn, grouped so the legend stays readable: tag -> group.
#: Chain ends (the tips) are not marked -- the line ends there.
_BEAM_NODE_GROUPS = {
    "lra-sob": "Side of body and wing centre",
    "lra-centre": "Side of body and wing centre",
    "lra-post": "Wing post",
    "lra-fin-root": "Tail joints",
    "lra-attach": "Tail joints",
    "lra-gear": "Gear trunnions",
    "lra-engine-mount": "Engine mount and hub",
    "lra-engine-hub": "Engine mount and hub",
    "lra-hinge": "Hinges and actuators",
    "lra-actuator": "Hinges and actuators",
}

#: Each node group's mark, distinct in greyscale; ``PlotData.points`` (the
#: support) keeps the filled diamond the emitter gives it.
_BEAM_NODE_MARKS = {
    "Side of body and wing centre": "mark=square*",
    "Wing post": "mark=square",
    "Tail joints": "mark=triangle*",
    "Gear trunnions": "mark=triangle",
    "Engine mount and hub": "mark=*",
    "Hinges and actuators": "mark=o",
}

#: The isometric projection: azimuth and elevation, degrees -- the view the
#: retired ``scripts/plot_lra_model.py`` drew, kept so a reader who knew that
#: picture recognises this one.
_ISO_AZIM_DEG, _ISO_ELEV_DEG = -125.0, 22.0


def _iso(point: Sequence[float], scale: float) -> Tuple[float, float]:
    """An airplane ``(x, y, z)`` point projected onto the isometric view."""
    x, y, z = (float(v) * scale for v in point)
    azim, elev = math.radians(_ISO_AZIM_DEG), math.radians(_ISO_ELEV_DEG)
    across = -x * math.sin(azim) + y * math.cos(azim)
    up = -(x * math.cos(azim) + y * math.sin(azim)) * math.sin(elev) + z * math.cos(elev)
    return across, up


def _beam_view_point(frame: str, point: Sequence[float],
                     scale: float) -> Tuple[float, float]:
    if frame == "iso":
        return _iso(point, scale)
    return _oriented(frame, *_projected(frame, point, scale))


def _beam_chains(model) -> List[Tuple[str, List[int]]]:
    """The CBARs joined into polylines, each with its section family.

    ``add_chain`` appends a chain's elements in order, so consecutive elements
    of one family that share a grid are one drawn line; a line is broken where
    the next element does not start where the last ended.
    """
    chains: List[Tuple[str, List[int]]] = []
    for (a, b), family in zip(model.cbars, model.cbar_families):
        if chains and chains[-1][0] == family and chains[-1][1][-1] == a:
            chains[-1][1].append(b)
        else:
            chains.append((family, [a, b]))
    return chains


def _beam_view_figure(project: Project, model, *, frame: str, key: str,
                      title: str, view: str, system: UnitSystem) -> Figure:
    """One view of the LRA beam model: the airframe, the beam, its owned nodes."""
    from ..derived_geometry import fuselage_outline
    from .planform_tex import OUTLINE_STYLE

    scale, length_units = _length_channel(system)
    position = {n.gid: n.pos for n in model.nodes}
    series: List[Series] = []
    drawn: List[str] = []
    if frame == "iso":
        body = fuselage_outline(project, "water")
        if body:
            projected = [_iso((x, 0.0, z), 1.0) for x, z in body]
            series.append(Series("Fuselage side profile",
                                 [px * scale for px, _ in projected],
                                 [py * scale for _, py in projected],
                                 OUTLINE_STYLE, closed=True))
            drawn.append("the fuselage side profile")
    else:
        series, drawn = _airframe_series(project, frame, scale)
    # The airframe is context here, not the subject: thinned and dotted so the
    # beam reads first, in either renderer.
    series = [replace(s, style="densely dotted") for s in series]

    named = set()
    for family, gids in _beam_chains(model):
        name, style = _BEAM_STYLES.get(family, (f"{family} beam", "thick"))
        xy = [_beam_view_point(frame, position[g], scale) for g in gids]
        series.append(Series("" if name in named else name,
                             [p[0] for p in xy], [p[1] for p in xy], style))
        named.add(name)
    tie_named = False
    for independent, _dof, dependents, _label in model.rbe2s:
        for dependent in dependents:
            a = _beam_view_point(frame, position[independent], scale)
            b = _beam_view_point(frame, position[dependent], scale)
            series.append(Series("" if tie_named else "Rigid ties (RBE2)",
                                 [a[0], b[0]], [a[1], b[1]], "dashed"))
            tie_named = True
    groups: Dict[str, List[Tuple[float, float]]] = {}
    for node in model.nodes:
        group = _BEAM_NODE_GROUPS.get(node.family)
        if group is not None:
            groups.setdefault(group, []).append(
                _beam_view_point(frame, node.pos, scale))
    for group, mark in _BEAM_NODE_MARKS.items():
        if group in groups:
            series.append(Series(group, [p[0] for p in groups[group]],
                                 [p[1] for p in groups[group]], mark,
                                 marker=True))
    support = _beam_view_point(frame, position[model.support_gid], scale)
    points = [("", support[0], support[1])]

    if frame == "iso":
        x_label = y_label = "Projected distance"
    else:
        x_label, y_label = _PLANFORM_AXES[frame]
    outlines = (", ".join(drawn[:-1]) + " and " + drawn[-1]) if len(drawn) > 1 else (
        drawn[0] if drawn else "")
    caption = [
        f"{view}, to scale on equal axes. The model is the delivered deck's own "
        "grid set: each member is a chain of CBAR elements on its loads "
        "reference axis, the legend naming each member's line and the rigid "
        "ties', and the point marked as the support is the one grid clamped in "
        "six degrees of freedom, whose reaction is the case residual, close to "
        "zero.",
        (f"The airplane is drawn dotted, from {outlines}, through the same "
         "owners the engine views use, so no shape here is this figure's own."
         if drawn else
         "The project enters no airframe outline this view can draw, so the "
         "beam is drawn alone."),
        "Nothing here is a load: no value is scaled and none carries a safety "
        "factor.",
    ]
    if frame == "iso":
        caption.append("The isometric view is a projection, so its axes carry "
                       f"a distance in {length_units} and no station; the three "
                       "views after it are read on the airplane's own axes.")
    return Figure(
        key=key, family=BEAM_FAMILY, title=title,
        data=PlotData(f"{x_label} ({length_units})",
                      f"{y_label} ({length_units})", series, points=points,
                      points_label="Support (SPC)", to_scale=True),
        caption=" ".join(caption))


def beam_model_figures(project: Project, *, system: UnitSystem,
                       results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                       ) -> List[Figure]:
    """The LRA beam model in four views (note 67 D-67.4).

    Built from :func:`sloads.export.lra_model.build_lra_model`, the deck's own
    builder, so the drawing is of the model that ships and not a re-derivation.
    A model the exporter refuses is drawn by none of the four, each stating the
    refusal verbatim -- the datum it names is the one to enter.
    """
    from ..export.lra_model import LraRefusal, build_lra_model

    try:
        model = build_lra_model(project)
    except LraRefusal as exc:
        return [Figure(key=key, family=BEAM_FAMILY, title=title,
                       absent_reason=str(exc))
                for _frame, key, title, _view in _BEAM_VIEWS]
    return [_beam_view_figure(project, model, frame=frame, key=key, title=title,
                              view=view, system=system)
            for frame, key, title, view in _BEAM_VIEWS]


def lumping_figures(project: Project, *, system: UnitSystem,
                    results: Optional[Mapping[str, Optional[ModuleResult]]] = None,  # noqa: ARG001
                    ) -> List[Figure]:
    """The lumping appendix's per-component deviation figures."""
    return [_lumping_figure(comparison, system)
            for comparison in _lumping_comparisons(project)]

__all__ = [
    "APPENDIX_BUILDERS",
    "BUILDERS",
    "build_appendix",
    "build_section",
]

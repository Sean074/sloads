"""The oracle GUI's one page renderer, built from the field registry.

Design note 32, step **OG-D**. There are fourteen oracle pages and no fourteen
page files: :func:`render_step` renders *any* of them from
:mod:`sloads.field_registry`, which already says — per field — which page edits
it, whether the original suite asked for it, and what settles that claim. A page
is therefore the set of registry rows whose ``page`` is this step's key, and the
widget for each row is derived from three owners:

* **shape** — :func:`sloads.field_registry.field_type`, the resolved annotation,
  which decides number vs text vs checkbox vs select vs table;
* **unit** — :func:`sloads.units.field_unit`, the schema's three-way answer
  (converted / aviation-standard / dimensionless), rendered through the shell's
  :func:`~app_shell.components.unit_number_input` boundary so this module holds
  no factor of its own (gate G1);
* **provenance** — the registry row's ``basis``, shown as the field's help, so
  every widget in this GUI can name the ``.BAS`` program that asked for it — or,
  where none did, the sloads decision that added the field.

**Two tiers, one renderer** (#266, design note 57 D-57.2, amending note 32
OG-1/OG-2). Until #266 a page showed only
:func:`~sloads.field_registry.oracle_input_paths`, and the sloads-only fields
were unreachable here: the charter *"the original suite's inputs, and nothing
this replication added"* was enforced by a page definition dropping them, so a
concept field could be entered in no form at all. Every registry path now
renders, and which tier it belongs to is stated on the widget itself
(:data:`EXTENSION_MARK`, :func:`_help`) rather than by its absence. The one
exception is declared rather than silent: a record whose path crosses a ``[]``
hop cannot be addressed by any widget, and
:data:`~sloads.field_registry.JSON_ONLY_RECORDS` says which records those are
and why.

Nothing here computes a load, and nothing here holds a second copy of a page
list: adding a ``bas`` to a workflow step adds a page with no edit to this file
(gate G2), and adding a field to ``models/inputs.py`` adds a widget once the
registry classifies it (gate G4).

**Widget keys.** Every widget here is keyed by what it edits — the registry path,
plus the row index where one path is N widgets — and stamped with the project
generation through :func:`app_shell.widget_keys.widget_key`. Without the stamp
those keys are identical across projects, and Streamlit's retained widget state
beats the ``value=`` this renderer seeds from the project: a page visited before
a load re-rendered its own old values and, since the renderers below persist what
they return, wrote them back over what was just loaded (#51).

**What is hand-declared, and why.** :data:`MEMBER_LABELS` names the members of
the composite fields — an ``XYPoint`` is (X, Z) on a gear leg and (X, Y) on a
planform, and no amount of type introspection can tell them apart. It is
presentation only, never data, and ``tests/test_oracle_gui.py`` fails if a
composite field in the input set is missing from it, so a new one cannot quietly
render as "1, 2".
"""

from __future__ import annotations

import dataclasses
import typing
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import pandas as pd
import streamlit as st

from app_shell.components import (
    EMPTY_NUMBER_PLACEHOLDER,
    GRID_COMMIT_NOTE,
    LANDING_L_FAR_CAPTION,
    active_system,
    clear_number_input,
    count_input,
    page_header,
    unit_number_input,
)
from app_shell.widget_keys import widget_key
from oracle_app.figures import (
    render_input_figures,
    render_result_figures,
)
from oracle_app.labels import FIELD_LABELS, pretty
from oracle_app.results import render_results
from sloads import field_registry as fr
from sloads import workflow as wf
from sloads.applicability import step_not_applicable
from sloads.cross_check import CROSS_CHECK_REL, cross_check_disagrees
from sloads.derived import refresh_derived
from sloads.derived_geometry import tail_cp_suggestion
from sloads.fuel_tanks import usable, weight_rows
from sloads.mass_distribution import (
    cg_match_tolerance,
    derive_case_loadings,
    echo_weight_tolerance,
    entered_loading,
    loading_definition_of,
    mass_case_summary,
    unplaced_warning,
    wing_parts_summary,
)
from sloads.models import MassComponent, MassItem, MassItemKind, Project, same_name
from sloads.modules.landing import below_energy_caution, energy_load_factor_estimate
from sloads.report.content import Units
from sloads.report.render import format_value
from sloads.resolution import resolution_scope
from sloads.selectors import duplicate_selectors, seed_name
from sloads.units import (
    FieldUnit,
    UnitSystem,
    display_format,
    field_unit,
    to_display,
    to_imperial_scalar,
)
from sloads.units import unit_label as _unit_label

#: Member labels for the composite fields the input set contains. Declared
#: because the type cannot carry it: ``Tuple[float, float]`` is a gear axle's
#: (X, Z) in one place and a planform corner's (X, Y) in another.
MEMBER_LABELS: Dict[str, Tuple[str, ...]] = {
    # Gear geometry: fuselage station and waterline.
    "axle_static": ("X", "Z"),
    "axle_compressed": ("X", "Z"),
    "axle_extended": ("X", "Z"),
    "attach": ("X", "Y", "Z"),
    # Engine mass positions.
    "engine_cg": ("X", "Y", "Z"),
    "prop_cg": ("X", "Y", "Z"),
    # The engine's thrust line, as two stations (design note 53, D-53.1). Added
    # under the owner's OR-15 admission of 2026-09-07, scoped to these two rows:
    # a composite field in the oracle input set must be named or it renders as
    # "1, 2", and this table is the only place that naming lives.
    "thrust_line_aft": ("X", "Y", "Z"),
    "thrust_line_fwd": ("X", "Y", "Z"),
    # WINGGEOM planform polylines: (fuselage station, butt station) per corner.
    "leading_edge": ("X", "Y"),
    "trailing_edge": ("X", "Y"),
    # The control's hinge axis (note 54 D-54.1); same frame as the edges.
    "hinge_line": ("X", "Y"),
    # Spanwise curves: butt station against the value at it.
    "twist": ("Y", "Zero-lift angle (deg)"),
    "profile_drag": ("Y", "CDO"),
    "section_cm": ("Y", "CM"),
    # FLTLOADS' airplane-less-tail polynomials.
    "lift": ("C0", "C1", "C2", "C3", "C4"),
    "drag": ("D0", "D1", "D2", "D3", "D4"),
    "moment": ("M0", "M1", "M2", "M3", "M4"),
    # Single-column lists.
    "altitudes_ft": ("Altitude",),
    "speeds_kt": ("Speed",),
}

#: Name suffixes that are a unit rather than part of the field's name, mapped to
#: what the label should say instead. ``""`` means the widget already shows the
#: unit itself -- :func:`~app_shell.components.unit_number_input` appends the
#: converted or aviation-standard one -- so repeating it in the name would give
#: "Wing Span In (in)". The rest are dimensionless units nothing else states.
_UNIT_SUFFIX = {
    "_in": "", "_lb": "", "_sqft": "", "_hp": "", "_kt": "", "_ft": "",
    "_slugft2": "", "_deg": "deg", "_s": "s", "_rpm": "rpm",
    "_per_rad": "per rad", "_rad_s": "rad/s", "_pct": "%",
}

#: :data:`_UNIT_SUFFIX` **longest suffix first**, which is the only order that
#: answers correctly: ``design_pitch_rate_rad_s`` ends in both ``_s`` and
#: ``_rad_s``, and matching the short one first labelled a rate in rad/s
#: *Design Pitch Rate Rad (s)* -- a unit split in half, with the other half left
#: in the name (PB-22). Declaration order in a dict is the author's, not the
#: matcher's; this makes the matcher's explicit.
_UNIT_SUFFIXES: Tuple[Tuple[str, str], ...] = tuple(
    sorted(_UNIT_SUFFIX.items(), key=lambda item: -len(item[0])))


#: The extension tier's mark, on the **label** of every widget that edits a
#: sloads-only field (#266, design note 57 D-57.2).
#:
#: It is applied in :func:`_field_label` and :func:`_help`, the two functions
#: every widget in this GUI passes through -- scalars, tuples, curves, enum sets
#: and grid columns alike -- so a field is marked in every shape it can render
#: in, and a new shape inherits the mark instead of forgetting it. Marking at
#: the widget rather than in a section per page is D-57.2 amended (#266): a
#: record can hold fields of both tiers, and a second section over that record
#: emits its row counter, its seed and its remove control a second time under
#: the same Streamlit key -- a duplicate-key exception for a grid, and two
#: gestures over one record for a form. Marking travels with the field, which
#: is the level the tier is actually a property of.
EXTENSION_MARK = "\u2726"

#: Said once per page that shows any, above the fields (:func:`render_step`).
#: The mark alone is a symbol; this is what it means, in the GUI's own words.
EXTENSION_NOTE = (
    f"Fields marked **{EXTENSION_MARK}** are **sloads extensions** \u2014 capability this "
    "replication added, not inputs of the original FAR 23 LOADS suite. Each "
    "one's help states why sloads asks for it. Leaving them unfilled leaves "
    "this GUI asking exactly what the original programs asked."
)


def _field_label(path: str) -> str:
    """A schema leaf as a widget label: the hand-declared name, else prettified.

    :data:`~oracle_app.labels.FIELD_LABELS` wins over :func:`pretty` because
    some leaves are codes rather than shortened words, but it does **not** win
    over the unit suffix -- an override replaces the *name*, and the unit
    stays -- so a hand-written label cannot accidentally drop the ``(deg)`` off
    a deflection.
    """
    leaf = _leaf(path)
    declared = FIELD_LABELS.get(leaf)
    for suffix, unit in _UNIT_SUFFIXES:
        if leaf.endswith(suffix) and len(leaf) > len(suffix):
            stem = declared if declared is not None else pretty(leaf[: -len(suffix)])
            return _marked(path, f"{stem} ({unit})" if unit else stem)
    return _marked(path, declared if declared is not None else pretty(leaf))


def _marked(path: str, label: str) -> str:
    """``label``, carrying :data:`EXTENSION_MARK` if ``path`` is an extension field.

    Every label this GUI renders goes through here, so the tier split shows on
    the widget itself -- including a grid column header, which is the only place
    a column can be marked at all.
    """
    return (f"{EXTENSION_MARK} {label}"
            if fr.tier_of(path) is fr.Tier.EXTENSION else label)


def _leaf(path: str) -> str:
    return path.rsplit(".", 1)[-1].replace(fr.LIST_MARKER, "")


def _help(path: str) -> Optional[str]:
    """A field's provenance, from its registry row — and its tier, when that is
    not the original suite's.

    An original-suite field's ``basis`` names the ``.BAS`` program that asked
    for it, so the provenance line says everything. An extension field's names
    the sloads decision that added it, which answers a question the reader of
    this GUI has not been told they are being asked -- so the tier is stated
    before the basis rather than left to be inferred from the symbol on the
    label (#266, note 57 gate 4).
    """
    row = fr.entry(path)
    if row is None:
        return None
    if fr.tier_of(path) is fr.Tier.EXTENSION:
        return (f"`{path}` — **sloads extension**, not an input of the original "
                f"suite. {row.basis}")
    return f"`{path}` — {row.basis}"


def _owner_value(project: Any, owner_path: str) -> Any:
    """The owner field's current value, or ``None`` if any step of it is absent."""
    obj: Any = project
    for segment in owner_path.split("."):
        obj = getattr(obj, segment, None)
        if obj is None:
            return None
    return obj


def _shown(path: str, value: Any) -> str:
    """``value`` (Imperial) written for a caption in the page's own units.

    A caption that quotes a governing number beside a converted widget has to
    convert it too, or the SI reader is told the widget's 19 200 kg "is"
    42,325 -- two numbers for one quantity, on one line, which is the exact
    confusion the copy mark exists to end (#70). The unit label is stated for
    the same reason; a bare number in the wrong system is not less wrong for
    being unlabelled.
    """
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return f"{value}"
    system = active_system()
    unit = field_unit(_leaf(path))
    number = to_display(float(value), unit.kind, system) if unit.kind else float(value)
    label = _unit_label(unit, system)
    return f"{number:,.4g}{' ' + label if label else ''}"  # note 65 exempt: an entered value's echo


def _tail_cp_group_note(project: Any) -> str:
    """The flight_loads group's caption: the tail-CP convention + a suggestion.

    C210-20's owner directive (#94): the page carries the Xtc/Xtf convention
    and a **computed suggestion** from the empennage record already entered --
    tail MAC from ST/span, Xtf = xt25, Xtc = xt25 - 0.20*MAC. The user still
    types the value; nothing here writes to the project.
    """
    text = ("Tail CP stations: **Xtc** — flaps up (cruise/clean), the h-tail CP "
            "sits well forward, ≈ 5 % of tail MAC; **Xtf** — flaps down "
            "(VF/landing), the CP moves aft, ≈ 25 % of tail MAC.")
    suggestion = tail_cp_suggestion(project)
    if suggestion is not None:
        xtc, xtf = suggestion
        text += (f" From your tail geometry: Xtc ≈ {_shown('flight_loads.xtc', xtc)}, "
                 f"Xtf ≈ {_shown('flight_loads.xtf', xtf)} — a suggestion only; "
                 "the values typed below are what the analysis uses.")
    return text


#: Hand-written captions rendered under a display group's schema path (#94):
#: the group-level sentences the per-field registry ``basis`` cannot carry -- a
#: computed suggestion (C210-20) and a whole-table contract (C210-30). Keyed by
#: the group prefix :func:`page_groups` yields; the callable gets the project
#: and returns the caption ("" says nothing). Guarded in
#: ``tests/test_oracle_gui.py``: every key must be a group some oracle page
#: actually renders, so a renamed slice cannot leave a note pointing at nothing.
def _landing_group_note(project: Any) -> str:
    """The landing group's caption (note 37, LF-7/G-LF-6).

    States the FAR lift-factor guidance (the shared ``LANDING_L_FAR_CAPTION``,
    since the L widget carries no cap any more), the derived role of NLG, and --
    the C210-20 suggestion pattern -- the computed energy N beside the governing
    pair, plus the below-energy caution when the entered N undercuts it.
    """
    text = (LANDING_L_FAR_CAPTION +
            " **NLG = N − L** is derived from the governing airplane load factor "
            "N and never entered (note 37): leave N unfilled and LGFACTOR's "
            "computed energy value governs.")
    est = energy_load_factor_estimate(project)
    if est is not None and project.landing is not None:
        entered = project.landing.airplane_load_factor
        n_gov = entered if entered is not None else est.airplane_load_factor
        text += (f" Computed (energy) N ≈ {format_value(est.airplane_load_factor)} → "
                 f"governing N = {format_value(n_gov)}, "
                 f"NLG = {format_value(n_gov - project.landing.lift_factor)}.")
    caution = below_energy_caution(project)
    if caution:
        text += f" ⚠ {caution}"
    return text


def _tail_mass_group_note(project: Any) -> str:
    """What a blank Tail Mass table derives (#386, review B10): each surface's
    weight from the rows tagged to it, the number a user wants to see before
    deciding to override it."""
    from sloads.mass_distribution import derived_tail_surface_weight

    weight = getattr(project, "weight", None)
    if weight is None or not weight.items:
        return ""
    try:
        weight_rows(project)
    except ValueError as exc:       # a fuel tank that cannot be used: its own field says so too
        return f"⚠ No weight derives until the fuel tank is corrected: {exc}"
    parts = [f"{surface} {_shown('weight.items.weight_lb', derived_tail_surface_weight(project, surface))}"
             for surface in ("htail", "vtail")]
    return ("With no row here each surface's weight derives from the rows tagged to "
            f"it: {', '.join(parts)} (`mass_distribution.derived_tail_surface_weight`). "
            "Add a row only to override one.")


GROUP_NOTES: Dict[str, Callable[[Any], str]] = {
    "flight_loads": _tail_cp_group_note,
    "landing": _landing_group_note,
    "tail_mass[]": _tail_mass_group_note,
    "wing_mass.cases[]": lambda _project: (
        "0 rows = WINGINER runs every wing condition SELECT picked. Entered "
        "rows keep only the conditions they name: a row is a SELECT condition's "
        "label, and the case is computed at that condition's V-n point. A name "
        "SELECT did not pick is refused."),
}


def _external_note(row: Any, project: Any, where: Any) -> bool:
    """Mark a copy whose owner is not a field, and never disable it (#69).

    Until now ``_copy_note`` returned early on these rows, so the registry knew
    the engine weight and CG belong to the weight database and the engine-mount
    limit load factor to the computed 23.337 limit -- and the page rendered all
    three as silent peer inputs (C210-41). Half the point of the #36 mark was
    the half it never reached.

    Disabled only when the owner's value can actually be resolved
    (``field_registry.EXTERNAL_VALUES``, #70/PB-17). An external owner is
    usually an expression rather than a path, so there is nothing to substitute
    into the widget, and one of these rows (the weight estimate's horsepower) is
    the *fallback* the analysis uses when the owner is empty -- disabling that
    would make the fallback unenterable. Where a resolver does exist, it is the
    same function the calc calls, so the number shown is the number used; and it
    answering ``None`` is itself meaningful -- the wing-area row's owner is a
    planform, and no planform is exactly when that field stops being inert and
    starts governing, so the widget goes live in the same breath.

    What it says is the row's deliberate answer, never a default: ``resolves``
    verbatim where the rule is conditional, else ``governs`` -- pinned by
    ``tests/test_field_registry.py::test_every_external_copy_states_how_it_resolves``.
    """
    owner = row.external_owner
    governing = fr.external_value(row.path, project) if project is not None else None
    if governing is not None:
        where.caption(
            f"Derived from the **{owner}** ({_shown(row.path, governing)}) — entering a value "
            "here has no effect; the analysis reads the owner."
            + (f" {row.resolves}" if row.resolves else ""))
        return True
    if row.resolves:
        where.caption(f"Also owned by **{owner}** — {row.resolves}")
    elif row.governs:
        where.caption(f"Also held by **{owner}** — the analysis reads the value "
                      "entered here, so the two must be kept in step.")
    else:
        where.caption(f"Owned by **{owner}** — the analysis reads the owner, not "
                      "a value entered here.")
    return False


def _collapsed_note(row: Any, value: Any, project: Any, where: Any,
                    record: Any = None) -> bool:
    """The note 36 collapsed-override caption (OV-9) -- never disabled.

    A path in ``field_registry.COLLAPSED_OVERRIDES`` carries the OV-1 calc
    contract: blank falsy-derives from the owner, a typed value overrides. So
    the widget stays live both ways, and what the caption says tracks the
    stored value: blank shows the derived number the calc will use (the same
    resolver the calc calls -- ``EXTERNAL_VALUES``); typed shows the override
    with the owner's number beside it, and a disagreement warns as
    ``cross_check.cross_check_disagrees`` judges it (the ``_copy_note`` pattern,
    #243). ``record`` is the row instance for a ``[]`` path (which engine,
    which aero surface).
    """
    governing = fr.external_value(row.path, project, record) if project is not None else None
    owner = (f"**{row.external_owner}**" if row.owner_is_external
             else f"`{row.owner_path}`")
    blank = (not any(value) if isinstance(value, (tuple, list))
             else value is None or not value)
    if blank:
        if governing is not None:
            where.caption(
                f"Blank — derives from {owner} (currently {_shown(row.path, governing)}). "
                "Enter a value only to override.")
        else:
            where.caption(
                f"Blank — derives from {owner}, which cannot answer yet; "
                "0/empty stands until it can, or a value is entered.")
        return False
    where.caption(
        f"Overrides {owner}"
        + (f" (currently {_shown(row.path, governing)})" if governing is not None else "")
        + " — the value entered here is what the analysis uses. Clear it to derive.")
    # The field's own band where it states one (D-69.10), else the oracle's.
    if (isinstance(governing, (int, float)) and isinstance(value, (int, float))
            and not isinstance(governing, bool) and not isinstance(value, bool)
            and cross_check_disagrees(float(value), float(governing),
                                      lambda v: _shown(row.path, v),
                                      rel=row.band or CROSS_CHECK_REL)):
        where.warning(
            f"This is {_shown(row.path, value)} but {owner} says "
            f"{_shown(row.path, governing)}. The typed value governs — confirm "
            "the disagreement is intended.")
    return False


def _copy_note(path: str, value: Any, project: Any, where: Any,
               record: Any = None) -> bool:
    """Mark a non-owner copy; return ``True`` if it must render **disabled**.

    The registry has always known which field owns each shared quantity; until
    now nothing in the renderer read it, so a user could enter a wing area on one
    page and a different one on another and feed both to the calc with no warning
    (#36, CR-A-2). What the mark says depends on ``FieldEntry.governs``:

    * **display-only** (``governs=False``) — the consumer resolves the owner
      instead, so the widget is disabled and shows the governing value. Anything
      stored here is inert, and the caption says so rather than letting the page
      imply an input that does nothing.
    * **override** (``governs=True``) — the calc reads this field verbatim, so it
      stays editable; the caption names the owner and its value, and a
      disagreement is called out. A disagreement is *legal* here — that is what
      an override is — so this warns, it does not correct.
    """
    row = fr.entry(path)
    if row is None or row.is_owner:
        return False
    if row.governs and path in fr.COLLAPSED_OVERRIDES:
        return _collapsed_note(row, value, project, where, record)
    if row.owner_is_external:
        return _external_note(row, project, where)
    owner = row.owner_path
    if not owner:
        return False
    owner_value = _owner_value(project, owner)
    owner_label = f"`{owner}`"

    if row.display_only:
        where.caption(
            f"Derived from {owner_label} — entering a value here has no effect; "
            "the analysis reads the owner.")
        return True

    where.caption(f"Overrides {owner_label}"
                  + (f" (currently {_shown(path, owner_value)})"
                     if isinstance(owner_value, (int, float)) and not isinstance(owner_value, bool)
                     else "")
                  + " — a value entered here is what the analysis uses.")
    if (isinstance(owner_value, (int, float)) and isinstance(value, (int, float))
            and not isinstance(owner_value, bool) and not isinstance(value, bool)
            and owner_value and value
            and cross_check_disagrees(float(value), float(owner_value),
                                      lambda v: _shown(path, v))):
        where.warning(
            f"This is {_shown(path, value)} but {owner_label} says "
            f"{_shown(owner, owner_value)}. Both reach the calc, on different "
            "pages — confirm which is intended.")
    return False


def _mark_composite(path: str, project: Any, where: Any,
                    record: Any = None) -> None:
    """The non-owner mark for a composite field (#89, code review 2026-08-24 §4.3).

    ``_copy_note`` was reachable from :func:`render_scalar` alone, so the first
    non-owner **tuple, curve or enum set** would have shipped unmarked and
    silently editable -- the #36/CR-A-2 defect returning through a door that was
    never closed. Marking the external owners (#69) walked straight through it:
    ``engines[].engine_cg`` is a three-member tuple, and it is a copy of the
    weight database.

    Caption only, never disabled: a composite widget is N sub-widgets and there
    is no single value to substitute. A *display-only* composite would therefore
    be unmarkable, so the registry is not allowed to hold one --
    ``tests/test_oracle_gui.py::test_every_non_owner_field_is_on_a_route_that_can_mark_it``.
    """
    if project is None:
        return
    value = getattr(record, _leaf(path), None) if record is not None else None
    _copy_note(path, value, project, where, record)


# --------------------------------------------------------------------------- #
# Type introspection: what widget does this annotation want?
# --------------------------------------------------------------------------- #
def _unwrap_optional(hint: object) -> Tuple[object, bool]:
    """``(inner, was_optional)`` for ``Optional[T]``; ``(hint, False)`` otherwise."""
    args = typing.get_args(hint)
    if typing.get_origin(hint) is typing.Union and type(None) in args:
        rest = [a for a in args if a is not type(None)]
        if len(rest) == 1:
            return rest[0], True
    return hint, False


def _enum_of(hint: object) -> Optional[type]:
    inner, _ = _unwrap_optional(hint)
    return inner if isinstance(inner, type) and issubclass(inner, Enum) else None


def _tuple_arity(hint: object) -> int:
    """The fixed length of a ``Tuple[float, ...]`` annotation, else 0."""
    inner, _ = _unwrap_optional(hint)
    if typing.get_origin(inner) is tuple:
        args = typing.get_args(inner)
        return 0 if Ellipsis in args else len(args)
    return 0


def _list_element(hint: object) -> Optional[object]:
    """The element annotation of a ``List[...]``/``Set[...]``, else ``None``."""
    inner, _ = _unwrap_optional(hint)
    if typing.get_origin(inner) in (list, set):
        args = typing.get_args(inner)
        return args[0] if args else None
    return None


def _mapping_value(hint: object) -> Optional[object]:
    """The value annotation of a ``Dict[str, ...]``, else ``None``."""
    inner, _ = _unwrap_optional(hint)
    if typing.get_origin(inner) is dict:
        args = typing.get_args(inner)
        return args[1] if len(args) == 2 else None
    return None


def is_composite(hint: object) -> bool:
    """True if the field needs more than one number/word to hold its value."""
    return (_tuple_arity(hint) > 0 or _list_element(hint) is not None
            or _mapping_value(hint) is not None)


def nested_prefix(path: str) -> str:
    """The list prefix a path's record sits **inside**, or ``""``.

    ``weight.cg_cases[].loading.aboard`` sits on the record
    ``weight.cg_cases[].loading``, which is not a slice of the project but a
    field of one *row* of ``weight.cg_cases[]``. The row is what the renderer
    can address (:func:`render_table` walks it), so the record is rendered
    inside the row's expander (:func:`render_nested`, #290) and this answers
    which table owns it: the prefix up to the last ``[]``. Empty for a path
    on a project slice or on a row itself.
    """
    record = fr.record_of(path)
    head, marker, tail = record.rpartition(fr.LIST_MARKER)
    return head + marker if marker and tail else ""


def group_prefix(path: str) -> str:
    """The record prefix a path renders under: its own, or the list row's."""
    return nested_prefix(path) or fr.record_of(path)


# --------------------------------------------------------------------------- #
# Building the records the widgets write into
# --------------------------------------------------------------------------- #
def blank(cls: type) -> Any:
    """An instance of ``cls`` with every structurally required field zeroed.

    Several input records have no argument-free form -- a ``SurfaceInput``
    without edges is not a surface, which is exactly the property gate G5's
    ``structurally_required`` rule rests on. The oracle GUI still has to be able
    to create one before the user has typed anything, so the required fields get
    the empty value of their own type and the user fills them in.
    """
    kwargs: Dict[str, Any] = {}
    hints = typing.get_type_hints(cls)
    for field in dataclasses.fields(cls):
        if (field.default is not dataclasses.MISSING
                or field.default_factory is not dataclasses.MISSING):
            continue
        kwargs[field.name] = _empty_value(hints.get(field.name, field.type))
    return cls(**kwargs)


def _empty_value(hint: object) -> Any:
    inner, optional = _unwrap_optional(hint)
    if optional:
        return None
    enum = _enum_of(inner)
    if enum is not None:
        return next(iter(enum))
    arity = _tuple_arity(inner)
    if arity:
        return tuple(0.0 for _ in range(arity))
    if typing.get_origin(inner) is list:
        return []
    if typing.get_origin(inner) is set:
        return set()
    if typing.get_origin(inner) is dict:
        return {}
    if inner is str:
        return ""
    if inner is bool:
        return False
    if inner is int:
        return 0
    if isinstance(inner, type) and dataclasses.is_dataclass(inner):
        return blank(inner)
    return 0.0


# --------------------------------------------------------------------------- #
# Writing to the project: only what the user actually changed (OG-F)
# --------------------------------------------------------------------------- #
#: Records this render pass created but has not attached to the project. A page
#: needs somewhere for its widgets to write *before* it knows whether anything
#: will be written, so a missing record is built detached and committed by
#: :func:`commit_pending` only if the pass left something in it. Keyed on
#: ``(id(owner), attribute)`` so every group that walks through the same missing
#: ancestor gets the **same** pending record (#35, CR-A-1) -- when it was a
#: plain append, eight groups on the Geometry page each minted their own blank
#: ``geometry`` and the last non-blank chain clobbered the earlier ones on
#: commit, silently discarding one of two edits made in one rerun. Insertion
#: order is creation order (parent before child), which :func:`commit_pending`
#: relies on. Reset at the top of :func:`render_step`, which is the only entry
#: point; module state rather than a threaded argument because Streamlit runs
#: one script at a time and every reader is in this file.
_PENDING: Dict[Tuple[int, str], Tuple[Any, str, Any]] = {}


def _persist(record: Any, name: str, value: Any) -> None:
    """Write ``value`` only if it differs from what is already there.

    A render pass must not mutate the project (``tests/test_dirty_flag.py``,
    M2-3), and the naive ``setattr`` on every rerun broke that twice over: it
    re-wrote every field of every visited page, and it rewrote ``45`` as
    ``45.0`` because a widget returns a float where the JSON held an int --
    the same number, a different file, an "Unsaved changes" flag the user
    never earned. Equality settles both (``45 == 45.0``). The second clause
    keeps an *absent* field absent: a ``None`` rendered as the type's empty
    value is still unfilled, and only a real entry makes it real. It guards the
    widgets that must show *something* for ``None`` (text, tuples, curves);
    Optional scalars render empty instead and route typed values -- including
    a deliberate ``0`` -- through :func:`_set_entered` (#35, CR-A-3).
    """
    current = getattr(record, name, None)
    if current == value or (current is None and not value):
        return
    setattr(record, name, value)


def _set_entered(record: Any, name: str, value: Any) -> None:
    """Write a value the user actually entered, even a falsy one (#35, CR-A-3).

    The persist path for a widget that was **seeded empty** -- an unfilled
    Optional scalar rendered blank, a table cell that displayed NaN. Anything
    that came back from one is a real entry, so a deliberate ``0`` (sea level
    into ``one_engine_out.altitude_ft``, a datum-at-nose ``fuselage_nose_x``)
    must land where :func:`_persist`'s absent-stays-absent clause would read
    it as the untouched seed and drop it.
    """
    if getattr(record, name, None) != value:
        setattr(record, name, value)


def _clear_optional(record: Any, name: str, *, optional: bool) -> None:
    """An empty number widget means the field is unfilled -- if it may be (#72).

    The one place that reads an empty widget back into the model, so "cleared
    means unfilled" is stated once. It is reached only through
    :func:`_offer_clear`\'s button (a filled widget cannot come back empty by
    itself), and it is equality-guarded through :func:`_set_entered`, so a field
    that was already unfilled writes nothing and a page merely visited stays
    clean (M2-3, ``tests/test_dirty_flag.py``).

    A **required** field is left exactly as it was: ``None`` is not one of its
    values, and writing it would hand the loader a file to repair. The widget
    cannot be emptied by the user, so there is nothing to explain here -- the
    reachable half of that case is a required *table cell*, which says so
    (:func:`_render_flat_table`).
    """
    if optional:
        _set_entered(record, name, None)


def _offer_clear(where: Any, key: str, kind: Optional[str], *, path: str,
                 optional: bool) -> None:
    """The way back from an entered Optional override to "computed" (#72, PB-20).

    Once ``landing.gear_load_factor``, ``speeds.chosen_vc`` or
    ``weight.envelope.mac`` held a number, this GUI could not un-set it: an
    override was a one-way door, and the only escape was hand-editing the JSON in
    an editor this GUI does not have. The review proposed writing ``None`` when
    the widget comes back empty; it cannot work, because a number-seeded
    ``st.number_input`` never comes back empty (see
    :func:`app_shell.components.clear_number_input`). So the clear is a
    deliberate, named click -- the same posture row deletion takes (#88) -- and
    it goes through the ``on_click`` callback, the only moment Streamlit allows a
    widget\'s state to be written.

    Rendered only where there is something to clear: an Optional field, holding a
    value, whose widget is live. A display-only copy of someone else\'s quantity
    is disabled and never reaches here.
    """
    if not optional:
        return
    where.button(
        "✕ clear", key=widget_key(f"{key}.clear"), on_click=clear_number_input,
        args=(key, kind),
        help=f"Clear {_field_label(path)} — the field goes back to unfilled, and "
             "whatever the program computes for it governs again.")


def seeded(cls: type, path: str, index: int = 0, taken: Sequence[str] = ()) -> Any:
    """A :func:`blank` record whose selector name is already meaningful.

    ``sloads.selectors.seed_name`` says what a new row at ``path`` is called
    (the first surface ``wing``, CG cases ``CG1 … CGn``, ``CRUISE`` /
    ``LANDING``), skipping any name ``taken`` already (#63, PB-5/PB-9). A
    seeded record is still *untouched* for :func:`_is_blank`, so visiting a
    page attaches nothing.
    """
    record = blank(cls)
    if hasattr(record, "name") and not record.name:
        name = seed_name(f"{path}.name", index)
        i = index
        while name and any(same_name(name, t) for t in taken):
            i += 1
            name = seed_name(f"{path}.name", i)
        record.name = name
    return record


def _is_blank(value: Any) -> bool:
    """True if ``value`` is an untouched record (or an empty list of them).

    A seeded selector name does not count as a touch: the user did not type
    it, so it alone must not attach the record.
    """
    if isinstance(value, list):
        return not value
    untouched = blank(type(value))
    if hasattr(value, "name") and dataclasses.is_dataclass(value):
        return dataclasses.replace(value, name="") == untouched
    return value == untouched


def commit_pending() -> None:
    """Attach the records this pass created, if the pass put something in them.

    A chain is attached whole or not at all: filling ``geometry.parametric`` on
    a project with no ``geometry`` must attach both, and touching neither must
    leave the project exactly as it was found.
    """
    entries = list(_PENDING.values())
    needed = set()
    for owner, _, value in reversed(entries):
        if id(value) in needed or not _is_blank(value):
            needed.add(id(value))
            needed.add(id(owner))
    for owner, name, value in entries:
        if id(value) in needed:
            setattr(owner, name, value)
    _PENDING.clear()


def record_at(project: Project, prefix: str) -> Any:
    """The record instance at ``prefix``, creating every missing step of the way.

    The oracle GUI's job on a fresh project is to *make* the slices, so a missing
    one is the normal state rather than an error: an absent ``speeds`` means the
    Structural Speeds page has not been filled in yet, not that it is unavailable.
    A record created here is **detached** until :func:`commit_pending` decides
    the page earned it -- see :data:`_PENDING`. A step another group of this
    same pass already created is **reused**, never re-minted: two blanks for
    one ``(owner, attribute)`` would race each other at commit and one group's
    edits would win over the other's (#35, CR-A-1).
    """
    obj: Any = project
    for segment in [s for s in prefix.split(".") if s]:
        value = getattr(obj, segment, None)
        if value is None:
            pending = _PENDING.get((id(obj), segment))
            if pending is not None:
                value = pending[2]
            else:
                path = _path_of(obj, segment, prefix)
                hint = fr.field_type(path)
                inner, _ = _unwrap_optional(hint)
                if not (isinstance(inner, type) and dataclasses.is_dataclass(inner)):
                    return None
                value = seeded(inner, path)
                _PENDING[(id(obj), segment)] = (obj, segment, value)
        obj = value
    return obj


def _path_of(_obj: object, segment: str, prefix: str) -> str:
    """The registry path of ``segment`` within ``prefix`` (a dotted head slice)."""
    parts = prefix.split(".")
    return ".".join(parts[: parts.index(segment) + 1])


def rows_at(project: Project, prefix: str) -> List[Any]:
    """The list a ``…[]`` record prefix names, creating the chain to it."""
    head, _, attr = prefix.rstrip(fr.LIST_MARKER).rpartition(".")
    owner = record_at(project, head) if head else project
    if owner is None:
        return []
    rows = getattr(owner, attr, None)
    if rows is None:
        pending = _PENDING.get((id(owner), attr))
        if pending is not None:
            return pending[2]
        rows = []
        _PENDING[(id(owner), attr)] = (owner, attr, rows)
    return rows


def row_class(prefix: str, paths: Sequence[str]) -> Optional[type]:
    """The dataclass one row of a ``…[]`` record is an instance of."""
    element = _list_element(fr.field_type(prefix.rstrip(fr.LIST_MARKER)))
    if isinstance(element, type) and dataclasses.is_dataclass(element):
        return element
    located = fr._locate(paths[0])
    return located[0] if located else None


# --------------------------------------------------------------------------- #
# Scalar widgets
# --------------------------------------------------------------------------- #
def _number(label: str, value: Optional[float], unit: FieldUnit, key: str,
            **kwargs: Any) -> Optional[float]:
    """A number in display units that comes back Imperial, via the shell boundary.

    ``None`` in renders the widget empty and comes back ``None`` until the user
    enters a number (#35, CR-A-3); a float in always comes back a float.
    """
    seed = None if value is None else float(value)
    if unit.kind is not None:
        return unit_number_input(label, seed, kind=unit.kind, key=key, **kwargs)
    if unit.fixed_label is not None:
        return unit_number_input(
            label, seed, fixed_unit=unit.fixed_label, key=key, **kwargs)
    return unit_number_input(label, seed, key=key, **kwargs)


def render_scalar(record: Any, path: str, *, key: str, container: Any = None,
                  project: Any = None) -> None:
    """One widget for one non-composite field, written straight back to ``record``.

    ``key`` is the Streamlit widget key. It is not the registry path, because a
    table row repeats every path: ``weight.items[].name`` is one registry row and
    N widgets. The caller owns uniqueness, so the field renderers never have to
    know that tables exist.

    ``project`` is needed only to resolve the *owner* of a shared quantity
    (#36) — pass it wherever one is available and the field gets its
    derived/override marking; omit it and the widget renders unmarked, which is
    what a detached unit test wants.
    """
    where = container if container is not None else st
    name = _leaf(path)
    hint = fr.field_type(path)
    inner, optional = _unwrap_optional(hint)
    label, help_text = _field_label(path), _help(path)
    value = getattr(record, name)

    # A non-owner copy is marked, and a display-only one is disabled and shows the
    # value that actually governs. It is never *persisted* from here: rendering a
    # page must not write to the project (OG-F), so the stored copy keeps whatever
    # it held and only the display tells the truth.
    disabled = (_copy_note(path, value, project, where, record)
                if project is not None else False)
    if disabled:
        row = fr.entry(path)
        governing = None
        if row is not None:
            governing = (fr.external_value(path, project, record) if row.owner_is_external
                         else _owner_value(project, row.owner_path))
        if governing is not None:
            value = governing

    enum = _enum_of(inner)
    if enum is not None:
        options: List[Any] = ([None] if optional else []) + list(enum)
        current = value if value in options else options[0]
        chosen = where.selectbox(
            label, options, index=options.index(current), key=widget_key(key),
            help=help_text,
            format_func=lambda o: "—" if o is None else f"{o.value} · {pretty(o.name)}",
            disabled=disabled,
        )
        if not disabled:
            _persist(record, name, chosen)
        return

    if inner is bool:
        entered_bool = where.checkbox(label, bool(value), key=widget_key(key),
                                      help=help_text, disabled=disabled)
        if not disabled:
            _persist(record, name, entered_bool)
        return

    codes = fr.CODED_FIELDS.get(path)
    if codes is not None:
        # A coded field offers its codes, never free text: "Utility" and "u"
        # both fell through every ``== "U"`` to Normal's 3.8 (#63, PB-8). A
        # stored value outside the table is still shown, marked, so a loaded
        # file is not silently rewritten -- STRSPEED refuses it by name.
        options_s: List[str] = list(codes)
        current_s = (value or "").strip()
        # Codes are upper-case letters, except a vocabulary whose codes are
        # words (``power_cases``), which is matched as stored.
        current_s = current_s.upper() if current_s.upper() in codes else current_s
        if current_s not in options_s:
            options_s.append(current_s)
        chosen_s = where.selectbox(
            label, options_s, index=options_s.index(current_s), key=widget_key(key),
            help=help_text, disabled=disabled,
            format_func=lambda c: f"{c} · {codes[c]}" if c in codes else f"{c or '—'} · (not a known code)")
        if not disabled:
            _persist(record, name, chosen_s)
        return

    choices = fr.ROW_SELECTOR_CHOICES.get(path)
    if choices is not None:
        # A row selector offers its surfaces, never free text (#98, C210-46):
        # same contract as the coded fields above, with names instead of codes.
        # A stored value outside the vocabulary is still shown, marked -- the
        # consumer refuses it by name (models.inputs.require_surface).
        options_n: List[str] = list(choices)
        current_n = (value or "").strip().lower()
        if current_n not in options_n:
            options_n.append(current_n)
        chosen_n = where.selectbox(
            label, options_n, index=options_n.index(current_n), key=widget_key(key),
            help=help_text, disabled=disabled,
            format_func=lambda n: n if n in choices else f"{n or '—'} · (not a known surface)")
        if not disabled:
            _persist(record, name, chosen_n)
        return

    if inner is str:
        entered_str = where.text_input(label, value or "", key=widget_key(key),
                                       help=help_text, disabled=disabled)
        if not disabled:
            _persist(record, name, entered_str)
        return

    # An unfilled Optional renders *empty*, not as a fake 0 (#35, CR-A-3): the
    # widget returns None until the user enters a number, so anything it does
    # return -- including 0 -- is a real entry and lands via _set_entered. The
    # return leg is the clear button below (#72): once filled, the widget itself
    # can never come back empty.
    unit = field_unit(name)
    rule = fr.COUNT_RULES.get(path)
    if inner is int and rule is not None and not disabled:
        # A count a stray keystroke can blow up (#244, note 67 D-67.12): bounded
        # by the exporter's own range, a large jump confirmed. Blank keeps its
        # meaning -- the member's default -- which is the baseline a jump is
        # measured from.
        counted = count_input(
            where, label, value, key=key, floor=rule.floor, cap=rule.cap,
            baseline=value if value is not None else (rule.default or rule.floor),
            noun=label.lower(),
            placeholder=(EMPTY_NUMBER_PLACEHOLDER if optional and value is None
                         else None))
        if counted is None:
            # Cleared -- or blank and a jump still held (``count_input``
            # returns the count in force until it is confirmed). Only a value
            # that was entered has anything to clear.
            if value is not None:
                _clear_optional(record, name, optional=optional)
            return
        _offer_clear(where, key, None, path=path, optional=optional)
        if optional and value is None:
            _set_entered(record, name, int(counted))
        else:
            _persist(record, name, int(counted))
        return
    if inner is int:
        entered = where.number_input(
            f"{label} ({_unit_label(unit, active_system())})".replace(" ()", ""),
            value=None if (optional and value is None) else int(value or 0),
            step=1, key=widget_key(key), help=help_text, disabled=disabled,
            placeholder=(EMPTY_NUMBER_PLACEHOLDER
                         if optional and value is None and not disabled else None))
        if disabled:
            return
        if entered is None:
            _clear_optional(record, name, optional=optional)
            return
        _offer_clear(where, key, None, path=path, optional=optional)
        if optional and value is None:
            _set_entered(record, name, int(entered))
        else:
            _persist(record, name, int(entered))
        return

    entered = _number(
        label, None if (optional and value is None) else float(value or 0.0),
        unit, key, container=where, help=help_text, format=display_format(unit),
        disabled=disabled)
    if disabled:
        return
    if entered is None:
        _clear_optional(record, name, optional=optional)
        return
    _offer_clear(where, key, unit.kind, path=path, optional=optional)
    if optional and value is None:
        _set_entered(record, name, float(entered))
    else:
        _persist(record, name, float(entered))


# --------------------------------------------------------------------------- #
# Composite widgets
# --------------------------------------------------------------------------- #
def _members(path: str, arity: int) -> Tuple[str, ...]:
    """Member labels for a composite field, or positional ones as a last resort."""
    declared = MEMBER_LABELS.get(_leaf(path), ())
    return declared if len(declared) >= arity else tuple(str(i + 1) for i in range(arity))


def _member_units(path: str, arity: int) -> Tuple[FieldUnit, ...]:
    """One :class:`FieldUnit` per member: the declared pair, else the field's own."""
    unit = field_unit(_leaf(path))
    if unit.members:
        return unit.members
    return tuple(unit for _ in range(arity))


def render_tuple(record: Any, path: str, *, key: str, container: Any = None,
                 project: Any = None) -> None:
    """A fixed-length numeric tuple as one labelled input per member."""
    where = container if container is not None else st
    _mark_composite(path, project, where, record)
    name = _leaf(path)
    arity = _tuple_arity(fr.field_type(path))
    current = list(getattr(record, name) or [0.0] * arity)
    current += [0.0] * (arity - len(current))

    where.markdown(f"**{_field_label(path)}**", help=_help(path))
    columns = where.columns(arity)
    units = _member_units(path, arity)
    entered = [
        _number(member, float(current[i]), units[i], f"{key}.{i}",
                container=columns[i], format=display_format(units[i]))
        for i, member in enumerate(_members(path, arity))
    ]
    _persist(record, name, tuple(entered))


def render_curve(record: Any, path: str, *, key: str, container: Any = None,
                 project: Any = None) -> None:
    """A ``List[XYPoint]`` / ``List[float]`` as an editable table of its members."""
    where = container if container is not None else st
    _mark_composite(path, project, where, record)
    name = _leaf(path)
    element = _list_element(fr.field_type(path))
    arity = _tuple_arity(element) or 1
    units = _member_units(path, arity)
    labels = _members(path, arity)
    system = active_system()
    headers = [f"{lbl} ({_unit_label(units[i], system)})".replace(" ()", "")
               for i, lbl in enumerate(labels)]

    rows = getattr(record, name) or []
    display = [
        [_to_display(v, units[i]) for i, v in enumerate(row if arity > 1 else [row])]
        for row in rows
    ]
    where.markdown(f"**{_field_label(path)}**", help=_help(path))
    # ``dtype=float`` even when ``display`` is empty: a frame built from no rows
    # has object-typed columns, which the grid renders as *text* -- so every
    # polyline typed from blank came back as strings ('28', '0'), was stored as
    # string tuples and crashed WINGGEOM on ``ytip - yroot`` (C210-7, the
    # Cessna 210 build review 2026-08-23). A curve's members are all numeric.
    # The base frame is *stable per page visit* (C210-4, _FRAME_CACHE_KEY):
    # added/edited/deleted rows live in the widget's own state, so the row
    # count must NOT be in the cache key -- the editor itself grows the model.
    frame = _stable_frame(
        f"{widget_key(key)}|{system.value}",
        lambda: pd.DataFrame(display, columns=headers, dtype=float),
    )
    edited = where.data_editor(
        frame, num_rows="dynamic", key=widget_key(key), width="stretch",
    )
    # ``rows`` is what was rendered, so row ``n`` of the editor is row ``n`` of
    # the stored curve until the user adds or removes one -- and past that point
    # the value has genuinely changed, so reconstructing it is correct.
    def _stored(index: int, member: int) -> Any:
        if index >= len(rows):
            return None
        row = rows[index]
        return row[member] if arity > 1 else row

    entered = edited.values.tolist()
    kept = [
        [_numeric(_to_imperial_kept(v, units[i], _stored(n, i))) for i, v in enumerate(values)]
        for n, values in enumerate(entered)
        if not any(pd.isna(v) for v in values)
    ]
    _persist(record, name, [tuple(r) if arity > 1 else r[0] for r in kept])
    # A row with an empty cell is held out of the stored curve; that used to be
    # silent, so a half-typed corner just vanished on rerun (#35, CR-A-6). An
    # all-empty row is a freshly added one, not a partial entry -- no nagging.
    if any(any(pd.isna(v) for v in values) and not all(pd.isna(v) for v in values)
           for values in entered):
        where.caption("Rows with an empty cell are not saved — fill every "
                      "column to keep the row.")


def render_enum_set(record: Any, path: str, *, key: str, container: Any = None,
                    project: Any = None) -> None:
    """A ``Set[Enum]`` as a multiselect."""
    where = container if container is not None else st
    _mark_composite(path, project, where, record)
    name = _leaf(path)
    enum = _list_element(fr.field_type(path))
    assert isinstance(enum, type) and issubclass(enum, Enum)
    chosen = where.multiselect(
        _field_label(path), list(enum), default=sorted(getattr(record, name) or (),
                                                       key=lambda m: m.value),
        key=widget_key(key), help=_help(path), format_func=lambda m: pretty(m.name))
    _persist(record, name, set(chosen))


# --------------------------------------------------------------------------- #
# The case loading (design note 25 D-25b, design note 63 D-63.9; #290)
# --------------------------------------------------------------------------- #
def _discretionary_names(project: Any, _record: Any) -> List[str]:
    """The names ``loading.aboard`` may hold: the DISCRETIONARY rows (D-25 §3.1)."""
    weight = getattr(project, "weight", None)
    return [it.name for it in (weight.items if weight is not None else ())
            if it.kind == MassItemKind.DISCRETIONARY]


def _fraction_rows(project: Any, record: Any) -> List[Tuple[str, str]]:
    """``[(name, why it may be partial)]`` for ``loading.fractions`` (D-25 §3.2).

    A consumable row aboard -- implicitly (EMPTY/MINIMUM) or by name -- may be
    part-full; a discretionary row aboard may be part-filled (design note 63
    D-63.5's clipped hold). Nothing else may carry a fraction, so nothing
    else is offered one.
    """
    weight = getattr(project, "weight", None)
    aboard = set(getattr(record, "aboard", ()) or ())
    rows: List[Tuple[str, str]] = []
    for it in (weight.items if weight is not None else ()):
        if it.kind == MassItemKind.DISCRETIONARY:
            if it.name in aboard:
                rows.append((it.name, "part-full tank" if it.consumable
                             else "part-filled row"))
        elif it.consumable:
            rows.append((it.name, f"{it.kind.value} row, consumable"))
    return rows


#: Composite ``List[str]`` fields whose values are *names of other rows*: the
#: widget is a multiselect over what the resolver offers, never free text, so
#: the name typed is one the calc will find (``entered_loading`` rejects any
#: other, loudly). Keyed by registry path; the resolver takes the project and
#: the record the field sits on.
CHOICES: Dict[str, Callable[[Any, Any], List[str]]] = {
    "weight.cg_cases[].loading.aboard": _discretionary_names,
}

#: ``Dict[str, float]`` fields whose keys are names of other rows: one number
#: per key the resolver offers, ``1`` meaning *whole* and therefore not stored.
MAP_KEYS: Dict[str, Callable[[Any, Any], List[Tuple[str, str]]]] = {
    "weight.cg_cases[].loading.fractions": _fraction_rows,
}


def render_name_set(record: Any, path: str, *, key: str, container: Any = None,
                    project: Any = None) -> None:
    """A ``List[str]`` of row names as a multiselect over :data:`CHOICES`."""
    where = container if container is not None else st
    _mark_composite(path, project, where, record)
    name = _leaf(path)
    current = list(getattr(record, name) or [])
    options = list(CHOICES[path](project, record))
    # A name the project no longer carries stays visible rather than being
    # silently dropped by a widget that cannot show it; validation names it.
    options += [n for n in current if n not in options]
    chosen = where.multiselect(
        _field_label(path), options, default=current, key=widget_key(key),
        help=_help(path))
    _persist(record, name, list(chosen))


def render_fraction_map(record: Any, path: str, *, key: str, container: Any = None,
                        project: Any = None) -> None:
    """A ``Dict[str, float]`` of fractions, one number per eligible row.

    Whole (``1``) is the absence of an entry -- D-25 §3.2: ``0`` means *not
    aboard* and is said by omitting the name, so the widget's floor is just
    above it. A row the stored dict names but the resolver no longer offers is
    kept as stored; validation names it.
    """
    where = container if container is not None else st
    _mark_composite(path, project, where, record)
    name = _leaf(path)
    stored: Dict[str, float] = dict(getattr(record, name) or {})
    rows = MAP_KEYS[path](project, record)
    where.markdown(f"**{_field_label(path)}**", help=_help(path))
    if not rows:
        where.caption("No consumable row is aboard and no discretionary row is "
                      "named, so nothing here can be partial.")
        return
    updated = dict(stored)
    for start in range(0, len(rows), _COLUMNS):
        columns = where.columns(_COLUMNS)
        for column, (item, why) in zip(columns, rows[start:start + _COLUMNS]):
            value = column.number_input(
                f"{item} — fraction aboard", min_value=0.001, max_value=1.0,
                value=float(stored.get(item, 1.0)), step=0.05,
                format=display_format(field_unit(path)),
                key=widget_key(f"{key}.{item}"),
                help=f"{why}; 1 is whole and is not written")
            if value >= 1.0:
                updated.pop(item, None)
            else:
                updated[item] = float(value)
    _persist(record, name, updated)


def _loading_echo_note(project: Any, case: Any, loading: Any) -> str:
    """The D-25a echo, beside the loading it checks.

    The loading is authoritative; the case's weight, station and waterline
    are an echo of it. Said here, in the display units, from the same
    assembly and the same tolerances ``case_loading_checks`` uses -- a
    caption, never a second rule.
    """
    del loading
    weight = getattr(project, "weight", None)
    if weight is None or not weight.items:
        return "No weight items yet -- the loading has nothing to sum."
    try:
        ld = entered_loading(weight_rows(project), case)
    except ValueError as exc:
        return f"\u26a0 {exc}"
    system = active_system()
    u = Units(system)
    mass, length = u.label("mass"), u.label("length")
    summed = (f"This loading sums to **{u.plain(ld.weight_lb, 'mass')} {mass}** at "
              f"Xcg **{u.plain(ld.cg_x, 'length')} {length}**, "
              f"Zcg **{u.plain(ld.cg_z, 'length')} {length}**")
    gaps = []
    if abs(ld.weight_lb - case.weight_lb) > echo_weight_tolerance(case.weight_lb):
        gaps.append(f"weight {u.plain(case.weight_lb, 'mass')} {mass} entered")
    for got, want, label in ((ld.cg_x, case.xcg, "Xcg"), (ld.cg_z, case.zcg, "Zcg")):
        if abs(got - want) > cg_match_tolerance():
            gaps.append(f"{label} {u.plain(want, 'length')} {length} entered")
    if gaps:
        return (f"\u26a0 {summed}, which is not what the case states: "
                + "; ".join(gaps) + ". The loading is authoritative (D-25a): "
                "what is exported is the loading's own weight and CG -- correct "
                "one or the other.")
    return (f"{summed}; the case's entered weight and CG agree within tolerance "
            "(D-25a echo).")


def _seed_loading(project: Any, case: Any) -> Any:
    """What *Add loading* creates: the searched loading, entered as found.

    The one construction (``mass_distribution.loading_definition_of``): the
    case gets the subset the search had been running on, so adding the
    loading changes no load and then every edit is the user's. A case the
    search cannot produce gets an empty loading -- EMPTY and MINIMUM rows
    aboard, nothing else -- to fill in.
    """
    weight = getattr(project, "weight", None)
    if weight is not None and weight.items:
        try:
            found = derive_case_loadings(project, [case])
        except ValueError:
            found = []
        if found:
            definition = loading_definition_of(found[0], weight.items)
            if definition is not None:
                return definition
    return seeded(fr.field_type("weight.cg_cases[].loading").__args__[0],
                  "weight.cg_cases[].loading")


def _seed_ballast(_project: Any, _loading: Any) -> Any:
    """What *Add ballast* creates: a discretionary fuselage row named Ballast."""
    return MassItem(name="Ballast", weight_lb=0.0, kind=MassItemKind.DISCRETIONARY,
                    component=MassComponent.FUSELAGE)


#: What the *Add* gesture of a nested Optional record creates, keyed by the
#: record's prefix; :func:`seeded` when a record is not listed. The callable
#: takes the project and the record the nested one sits on.
NESTED_SEEDS: Dict[str, Callable[[Any, Any], Any]] = {
    "weight.cg_cases[].loading": _seed_loading,
    "weight.cg_cases[].loading.ballast": _seed_ballast,
}

#: A caption under a nested record's fields, from the project, the owner and
#: the record -- the loading's D-25a echo.
NESTED_NOTES: Dict[str, Callable[[Any, Any, Any], str]] = {
    "weight.cg_cases[].loading": _loading_echo_note,
}


def _mass_cases_table(project: Project, system: UnitSystem
                      ) -> Optional[Tuple[str, str, List[Dict[str, Any]]]]:
    """The Mass cases table: one row per CG case, every column read from its
    owner (design note 63 D-63.9, #290) -- nothing computed here."""
    rows = mass_case_summary(project)
    if not rows:
        return None
    u = Units(system)
    mass, length = u.label("mass"), u.label("length")

    def _m(value: Optional[float]) -> str:
        return u.plain(value, "mass") if value is not None else "\u2014"

    def _l(value: Optional[float]) -> str:
        return u.plain(value, "length") if value is not None else "\u2014"

    out = []
    for r in rows:
        echo = ("\u2014" if r.echo_ok is None else
                "agrees" if r.echo_ok else "\u26a0 differs")
        out.append({
            "CG": r.cg_id or "\u2014", "Case": r.case, "Role": r.role or "\u2014",
            "Analyses": ", ".join(r.analyses) or "\u2014",
            f"W ({mass})": _m(r.weight_lb), f"Xcg ({length})": _l(r.xcg),
            "Xcg (% MAC)": (format_value(r.pct_mac, "%MAC") if r.pct_mac is not None
                            else "\u2014"),
            f"Zcg ({length})": _l(r.zcg),
            f"Loading W ({mass})": _m(r.loading_weight_lb),
            f"Loading Xcg ({length})": _l(r.loading_cg_x),
            f"Loading Zcg ({length})": _l(r.loading_cg_z),
            "Echo": echo,
            f"Fuel ({mass})": _m(r.fuel_lb), f"Payload ({mass})": _m(r.payload_lb),
            f"Ballast ({mass})": _m(r.ballast_lb),
            "Ballast (%)": format_value(100.0 * r.ballast_fraction, "%"),
            f"Wing panel/side ({mass})": _m(r.panel_weight_lb),
            f"Wing points/side ({mass})": (
                f"{_m(r.point_weight_lb)} ({r.point_count})"
                if r.point_weight_lb is not None else "\u2014"),
            "Source": ("entered" if r.entered else r.source)
                      + (f" -- {r.reason}" if r.reason else ""),
        })
    return (
        "Mass cases",
        "One row per weight/CG case: the entered scalars, the loading's own "
        "weight and CG (the D-25a echo), what is aboard, and the wing panel and "
        "points WINGINER hangs for it -- read from `derive_case_loadings`, "
        "`wing_mass_state` and the item fuel flag, nothing recomputed (design "
        "note 63 D-63.9). *Source* is the mass state of record: entered on the "
        "case, searched, or the whole database when the search fails.",
        out)


def _wing_parts_table(project: Project, system: UnitSystem
                      ) -> Optional[Tuple[str, str, List[Dict[str, Any]]]]:
    """The per-case WING parts, read-only: the loading is entered on the
    Weight & Mass Properties page (design note 63 D-63.9)."""
    rows = wing_parts_summary(project)
    if not rows:
        return None
    u = Units(system)
    mass, length = u.label("mass"), u.label("length")
    out = [{
        "Case": r.case, "State": r.source, "Part": r.part, "Carriage": r.carriage,
        f"Weight/side ({mass})": u.plain(r.weight_lb, "mass"),
        f"X ({length})": u.plain(r.x, "length") if r.x is not None else "\u2014",
        f"BL ({length})": u.plain(r.y, "length") if r.y is not None else "\u2014",
        f"Z ({length})": u.plain(r.z, "length") if r.z is not None else "\u2014",
    } for r in rows]
    return (
        "Wing parts per mass state",
        "What WINGINER distributes for each FLIGHT case: the per-side panel "
        "and each POINT part at its station, from the case's loading. "
        "Read-only here -- the loading is entered on the case, Weight & Mass "
        "Properties page (design note 63 D-63.3/D-63.9).",
        out)


_Table = Tuple[str, str, List[Dict[str, Any]]]


def _mass_database_tables(project: Project, system: UnitSystem) -> Optional[List[_Table]]:
    """The three read-only views under the Items grid (#386, review B1-B3):
    the data base's totals with the design-weight chain, its partition by
    component, and every mass-model check with its state -- each read from its
    owner (``WeightInput.database_totals``, ``mass_distribution``,
    ``validation``), nothing computed here. Until #386 the only sums were
    WTENV's results three screens below, ``component_summary`` had no caller
    since the front-end retired at #270, and the checks rendered on the pages
    that *read* the mass rather than the one that edits it."""
    from sloads import mass_distribution as md
    from sloads.cg_cases import max_landing_weight, max_takeoff_weight, max_zero_fuel_weight
    from sloads.validation import consistency_warnings

    weight = project.weight
    if weight is None or not weight.items:
        return None
    # A refused tank is a warning in the last table, not a page that will not open.
    entered, project = project, usable(project)
    u = Units(system)
    mass, length = u.label("mass"), u.label("length")

    totals = [{"Loading": k.name, "Rows": k.rows, f"Weight ({mass})": u.plain(k.weight_lb, "mass"),
               f"Xcg ({length})": u.plain(k.xcg, "length") if k.xcg is not None else "\u2014",
               f"Zcg ({length})": u.plain(k.zcg, "length") if k.zcg is not None else "\u2014",
               "Order": ""} for k in md.loading_kind_totals(project)]
    codes = {w.code for w in consistency_warnings(entered)}
    chain_ok = "weight_order_chain" not in codes
    for label, value in (("Max zero-fuel weight (MZFW)", max_zero_fuel_weight(project, required=False)),
                         ("Max landing weight (MLW)", max_landing_weight(project, required=False)),
                         ("Max take-off weight (MTOW)", max_takeoff_weight(project, required=False))):
        totals.append({"Loading": label, "Rows": "", f"Weight ({mass})": u.plain(value, "mass") if value else "\u2014",
                       f"Xcg ({length})": "", f"Zcg ({length})": "",
                       "Order": ("holds" if chain_ok else "\u26a0 out of order") if value else "not entered"})
    totals_table = (
        "Weight data base totals",
        "The data base summed by loading kind, with each sum's own CG, and the "
        "three design weights beside it. The chain empty weight <= MZFW <= MLW "
        "<= MTOW <= ceiling is the validation check `weight_order_chain` "
        "(decisions G-4 / G-14); the ceiling is every row aboard at once, a "
        "loading only when the data base equals one loading.",
        totals)

    dist = md.distribution(project)
    total = dist.weight()
    components = []
    for comp in MassComponent:
        rows = dist.by_component.get(comp, [])
        if not rows:
            continue
        w = dist.weight(comp)
        components.append({
            "Component": comp.value, "Items": len(rows),
            f"Weight ({mass})": u.plain(w, "mass"),
            "% of total": format_value(100.0 * w / total, "%") if total else "\u2014",
            f"Xcg ({length})": u.plain(dist.cg("x", comp), "length"),
            f"Zcg ({length})": u.plain(dist.cg("z", comp), "length")})
    inferred = (f" {len(dist.inferred)} row(s) carry no component tag and sit on the "
                f"fuselage beam by inference: {', '.join(dist.inferred[:6])}"
                f"{' \u2026' if len(dist.inferred) > 6 else ''}." if dist.inferred else "")
    components_table = (
        "Mass by component",
        "The partition the structural beams read (`mass_distribution.distribution`): "
        "which beam carries each row's weight, by its `component` tag and "
        "`wing_fraction`." + inferred,
        components)

    checks: List[Dict[str, Any]] = []
    def state(check: Optional[md.MassCheck], name: str) -> None:
        if check is None:
            checks.append({"Check": name, "State": "\u2014 (nothing to compare)", "Detail": ""})
        else:
            checks.append({"Check": f"{name} (`{check.code}`)" + (f" \u2014 {check.case}" if check.case else ""),
                           "State": "holds" if check.ok else "\u26a0 differs",
                           "Detail": check.detail})
    state(md.wing_mass_tie(project), "Wing panel override against the WING rows")
    state(md.fuselage_reconciliation(project), "Entered fuselage station table against the rows")
    for surface in ("htail", "vtail"):
        state(md.tail_reconciliation(project, surface), f"{surface} panel override against its rows")
    state(md.partition_closes(project), "Component partition closes on the data base total")
    for check in md.case_loading_checks(project):
        state(check, "Case loading")
    untagged = md.untagged_tail_surfaces(project)
    checks.append({"Check": "Every empennage surface has a tagged row",
                   "State": "holds" if not untagged else "\u26a0 differs",
                   "Detail": ("" if not untagged else
                              f"no row is tagged {' or '.join(untagged)}: that surface's "
                              "mass rides the fuselage beam")})
    unplaced = md.unplaced_items(project)
    checks.append({"Check": "Every row is placed (a station and a component tag)",
                   "State": "holds" if not unplaced else "\u26a0 differs",
                   "Detail": "" if not unplaced else md.unplaced_warning(project)})
    checks_table = (
        "Mass model checks",
        "Every reconciliation the mass model makes, stated where the mass is "
        "edited rather than only on the pages that read it (#386). A check that "
        "differs is also raised as a warning on its reading page.",
        checks)
    return [totals_table, components_table, checks_table]


#: The groups whose read-only table renders *above* the editor (#387): the
#: Mass cases summary is the overview the per-case expanders are read against.
GROUP_TABLE_FIRST = frozenset({"weight.cg_cases[]"})

#: Read-only tables rendered under a form group, keyed by group prefix: a
#: per-case view of what the group's inputs resolve to, in the display units.
#: A builder returns one table or a list of them (#386).
GROUP_TABLES: Dict[str, Callable[[Project, UnitSystem], Any]] = {
    "weight.items[]": _mass_database_tables,
    "weight.cg_cases[]": _mass_cases_table,
    "wing_mass.cases[]": _wing_parts_table,
}


def render_group_table(project: Project, prefix: str, system: UnitSystem) -> None:
    """The :data:`GROUP_TABLES` entry (or entries) for ``prefix``, if any."""
    build = GROUP_TABLES.get(prefix)
    if build is None:
        return
    built = build(project, system)
    if built is None:
        return
    tables = built if isinstance(built, list) else [built]
    for title, caption, rows in tables:
        st.markdown(f"**{title}**")
        st.caption(caption)
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def _to_display(value: Any, unit: FieldUnit) -> Any:
    if unit.kind is None or not isinstance(value, (int, float)):
        return value
    return to_display(float(value), unit.kind, active_system())


def _to_imperial(value: Any, unit: FieldUnit) -> Any:
    if unit.kind is None or not isinstance(value, (int, float)):
        return value
    return to_imperial_scalar(float(value), unit.kind, active_system())


#: Session-state key of the per-page grid frame cache (C210-4, build review
#: 2026-08-23). ``st.data_editor``'s widget identity includes the data bytes,
#: so a grid whose input frame is rebuilt from the model on every rerun gets a
#: **new identity after every committed cell** -- the frontend remounts it, and
#: any keystroke in flight when the remount lands is silently discarded (the
#: classic write-back anti-pattern: cells lost at normal typing pace, a typed
#: minus sign swallowed). The base frame is therefore built **once per page
#: visit** and reused byte-identically; every edit lives in the widget's own
#: state and is persisted to the model each run (idempotently -- `_persist` /
#: `_set_entered` are equality-guarded). The cache is keyed by widget key +
#: unit system (+ row count for count-driven tables) and reset on page change,
#: so a project load (generation bump), a unit toggle, a row-count change or
#: navigating away all rebuild from the model.
_FRAME_CACHE_KEY = "_grid_frame_cache"


#: The page being rendered, set at every page entry point beside the frame
#: cache. Read by :func:`render_table` to tell a list's owning page (design
#: note 69 D-69.14, ``field_registry.LIST_ROW_OWNER``) from one that only
#: edits its rows. Kept in the session's state, not module state: Streamlit
#: runs every session in one process, and a module global let one session's
#: page entry decide another's row ownership (0.9.0 pre-release review). The
#: module slot serves bare mode only, where there is no session.
_CURRENT_PAGE_KEY = "_current_page"
_BARE_PAGE: List[str] = [""]


def _current_page() -> str:
    try:
        return str(st.session_state.get(_CURRENT_PAGE_KEY, ""))
    except Exception:  # bare mode: no session state
        return _BARE_PAGE[0]


def _reset_frame_cache(step_key: str) -> None:
    """Drop cached grid frames when the page changes (see _FRAME_CACHE_KEY)."""
    _BARE_PAGE[0] = step_key
    try:
        st.session_state[_CURRENT_PAGE_KEY] = step_key
        cache = st.session_state.get(_FRAME_CACHE_KEY)
        if not isinstance(cache, dict) or cache.get("__step") != step_key:
            st.session_state[_FRAME_CACHE_KEY] = {"__step": step_key}
    except Exception:  # bare mode: no session state, no cache
        pass


def _stable_frame(ckey: str, build: "Callable[[], pd.DataFrame]") -> pd.DataFrame:
    """The grid's base frame: cached per page visit, else freshly built."""
    try:
        cache = st.session_state.get(_FRAME_CACHE_KEY)
    except Exception:
        cache = None
    if not isinstance(cache, dict):
        return build()
    frame = cache.get(ckey)
    if frame is None:
        frame = build()
        cache[ckey] = frame
    return frame


def _numeric(value: Any) -> Any:
    """``value`` as a number: a grid cell that came back as text is parsed, a
    number is returned as it is (an ``int`` stays an ``int``, so an untouched
    stored value is still equal to itself). A curve member is always numeric
    (C210-7); a cell that cannot be parsed raises, which the page shows."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    return float(value)


def _to_imperial_kept(value: Any, unit: FieldUnit, stored: Any) -> Any:
    """``value`` back in Imperial, or ``stored`` unchanged if it was untouched.

    The rounding trap, in the paths that convert for themselves (the composite
    and table widgets; ``unit_number_input`` already does this for scalars).
    In SI, ``116 in`` goes out as ``2946.4 mm`` and comes back as
    ``115.99999999999999`` -- so an SI user rendering a geometry page walked
    every station a hair, on every rerun, having typed nothing. The widget hands
    back exactly the float it was given when the user has not touched it, so
    equality *in display space* is the test for "unchanged", and the stored
    value is returned untouched rather than reconstructed.
    """
    numeric = isinstance(stored, (int, float)) and not isinstance(stored, bool)
    if numeric and value == _to_display(stored, unit):
        return stored
    return _to_imperial(value, unit)


def render_field(record: Any, path: str, *, key: str, container: Any = None,
                 project: Any = None) -> None:
    """The one entry point per field: pick the widget its annotation asks for.

    ``project`` is forwarded to every branch so the non-owner mark reaches
    composites too, not scalars alone (#89) -- pass it wherever one is
    available; omit it and the widget renders unmarked, which is what a detached
    unit test wants.
    """
    hint = fr.field_type(path)
    element = _list_element(hint)
    if path in CHOICES:
        render_name_set(record, path, key=key, container=container, project=project)
    elif _mapping_value(hint) is not None:
        render_fraction_map(record, path, key=key, container=container, project=project)
    elif isinstance(element, type) and issubclass(element, Enum):
        render_enum_set(record, path, key=key, container=container, project=project)
    elif element is not None:
        render_curve(record, path, key=key, container=container, project=project)
    elif _tuple_arity(hint):
        render_tuple(record, path, key=key, container=container, project=project)
    else:
        render_scalar(record, path, key=key, container=container, project=project)


# --------------------------------------------------------------------------- #
# Records and tables
# --------------------------------------------------------------------------- #
#: Scalar fields shown per row of a record block.
_COLUMNS = 3


def optional_steps(prefix: str) -> List[str]:
    """The head slices of ``prefix`` that are ``Optional`` records (#143).

    ``aero_coeffs.flaps_down`` answers both itself and ``aero_coeffs``; a
    ``geometry.landing_gear.main_gear``, which is a plain field of an Optional
    parent, answers ``geometry.landing_gear`` alone. Read from the registry, so
    a new Optional slice in ``models/inputs.py`` carries the add/remove posture
    the moment the registry classifies it -- there is no list of them here
    (gate G4, and the rule-3 drift guard
    ``test_every_optional_record_block_can_be_added_and_removed``).
    """
    parts = [s for s in prefix.split(".") if s]
    steps = []
    for i in range(len(parts)):
        path = ".".join(parts[: i + 1])
        inner, optional = _unwrap_optional(fr.field_type(path))
        if optional and isinstance(inner, type) and dataclasses.is_dataclass(inner):
            steps.append(path)
    return steps


def _absent(project: Project, path: str) -> bool:
    """True if the record at ``path`` is not on the project."""
    obj: Any = project
    for segment in path.split("."):
        obj = getattr(obj, segment, None)
        if obj is None:
            return True
    return False


def _attach_record(project: Project, prefix: str) -> None:
    """Create the record at ``prefix`` -- and every missing step to it -- for real.

    The counterpart of :func:`_detach_record`, and the *only* way an Optional
    record block comes into being (#143). Unlike :func:`record_at` this attaches
    immediately rather than through :data:`_PENDING`: the click is the decision,
    so there is nothing left for :func:`commit_pending` to judge.
    """
    obj: Any = project
    parts = [s for s in prefix.split(".") if s]
    for i, segment in enumerate(parts):
        value = getattr(obj, segment, None)
        if value is None:
            path = ".".join(parts[: i + 1])
            inner, _ = _unwrap_optional(fr.field_type(path))
            if not (isinstance(inner, type) and dataclasses.is_dataclass(inner)):
                return
            value = seeded(inner, path)
            setattr(obj, segment, value)
        obj = value


def _detach_record(project: Project, prefix: str) -> None:
    """Remove the record at ``prefix`` from the project, with what it holds."""
    head, _, attr = prefix.rpartition(".")
    owner: Any = project
    for segment in [s for s in head.split(".") if s]:
        owner = getattr(owner, segment, None)
        if owner is None:
            return
    setattr(owner, attr, None)


def _offer_record_add(project: Project, prefix: str, paths: Sequence[str],
                      title: str) -> None:
    """What an absent Optional record is hiding, and the gesture that creates it.

    The #143 half of the deletion contract, seen from the other end. An Optional
    record block used to render its widgets live over a record held detached in
    :data:`_PENDING`, so *any* touch inside the block -- ticking the LANDING
    set's flaps-down flag, which by itself says nothing about the airplane --
    made the record non-blank and :func:`commit_pending` attached the whole
    zero-coefficient set. ``refresh_derived`` then filled its ``stall_cl`` from
    ``clmax_flap``, so it passed the #81 guard, hung the balance on a lift
    polynomial with no alpha term (#144), and **saved into the project file**:
    the inverse of the #51 data-loss class, silent data *gain*, one gesture
    after the "a page visit must not dirty a project" posture (OG-F) held.

    So an Optional record is now created the way a list row is (#88): by a
    deliberate, named click, with the fields off the page until then and a
    caption saying which ones -- the same answer :func:`_empty_table_note`
    gives for an empty table, because it is the same question.
    """
    names = ", ".join(_field_label(p) for p in paths)
    st.caption(
        f"Not part of this project — nothing entered. The {title} fields are "
        f"off the page until the record is added: {names}."
    )
    st.button(
        f"➕ Add {title}", key=widget_key(f"_add.{prefix}"),
        on_click=_attach_record, args=(project, prefix),
        help=f"Creates `{prefix}` on this project, blank, and puts its fields "
             "on the page. Nothing else changes, and it can be removed again.")


def _offer_record_remove(project: Project, prefix: str, title: str) -> None:
    """The way back out of an Optional record, naming what it removes (#143).

    Behind an expander for the same reason the flat table's row delete is
    (:func:`_render_flat_table`): this control discards entered data on one
    click, so reaching it is itself a gesture. Removing is the only answer to
    ``flight_envelope``'s "…or remove the set" (#144) and to any other slice
    added by mistake -- before this, an Optional record was a one-way door, and
    the only way out was hand-editing JSON in an editor this GUI does not have
    (#72, PB-20, the same finding one level up from a scalar override).
    """
    with st.expander(f"\U0001f5d1 Remove {title}", expanded=False):
        st.caption(
            f"Removes `{prefix}` from the project, with everything entered in "
            f"it. The programs that read it fall back to what they do when it "
            f"was never there. It can be added again, blank.")
        st.button(
            f"\U0001f5d1 Remove {title}", key=widget_key(f"_remove.{prefix}"),
            on_click=_detach_record, args=(project, prefix),
            help=f"Removes **{title}** and everything entered in it.")


def render_record(project: Project, prefix: str, paths: Sequence[str]) -> None:
    """One non-list record: its scalars in a grid, its composites underneath.

    An Optional record -- one whose *absence* is a statement about the airplane
    -- is added and removed by name rather than by touch (#143): see
    :func:`_offer_record_add`. A list record beside it keeps its own gesture,
    the row counter, which attaches its ancestors when a row appears.
    """
    title = fr.DISPLAY_GROUPS.get(paths[0]) or pretty(
        prefix.rsplit(".", 1)[-1] or "Project")
    steps = optional_steps(prefix)
    if any(_absent(project, step) for step in steps):
        _offer_record_add(project, prefix, paths, title)
        return

    record = record_at(project, prefix)
    if record is None:
        st.warning(f"`{prefix}` cannot be created on this project.")
        return

    scalars = [p for p in paths if not is_composite(fr.field_type(p))]
    composites = [p for p in paths if is_composite(fr.field_type(p))]

    for start in range(0, len(scalars), _COLUMNS):
        columns = st.columns(_COLUMNS)
        for column, path in zip(columns, scalars[start:start + _COLUMNS]):
            render_scalar(record, path, key=path, container=column, project=project)
    for path in composites:
        render_field(record, path, key=path, project=project)
    if prefix in steps:
        _offer_record_remove(project, prefix, title)


def _delete_row(rows: List[Any], index: int, prefix: str) -> None:
    """Remove one row of a list record, wherever it sits in the table (#72, PB-23).

    Until now a row could only be removed from the **end** -- the count widget
    plus the surplus button (#88) -- so dropping item 4 of 24 meant deleting
    twenty rows and retyping nineteen. This is the same deletion contract seen
    from the middle of the list: a deliberate click on a control that names the
    row it removes (``GUI_design.md``, "a widget never deletes entered data").

    It runs as an ``on_click`` callback because it must also re-size the row
    counter. The counter\'s retained state outlives the delete, and
    :func:`render_table` grows the list back up to it on the very next render --
    so a deletion that did not move the counter would reappear as a blank row,
    which is the #88 defect wearing the other sign. Widget state may only be
    written before its widget is instantiated, which is what a callback is.

    The counter is not the only retained state a deletion invalidates: see
    :func:`_retire_renumbered_rows`, which is #153.
    """
    if 0 <= index < len(rows):
        del rows[index]
    _retire_renumbered_rows(prefix, index)
    st.session_state[widget_key(f"{prefix}.count")] = len(rows)


def _is_renumbered(base: str, table: str, index: int) -> bool:
    """Does the widget ``base`` names belong to a row at or below ``index``?

    ``base`` is a stamped key or a frame-cache key's widget half. The grid of a
    flat table (``base == table``) counts: ``st.data_editor`` holds its pending
    edits in an index-keyed ``edited_rows`` map under that one key, so it is
    renumbered by the same deletion the per-row widgets are.
    """
    if base == table:
        return True
    if not base.startswith(f"{table}."):
        return False
    head = base[len(table) + 1:].split(".", 1)[0]
    return head.isdigit() and int(head) >= index


def _retire_renumbered_rows(prefix: str, index: int) -> None:
    """Drop the retained state of every row a deletion renumbers (#153).

    A row widget keys itself by row index, and Streamlit's retained state
    outvotes the ``value=`` seeded from the model. So deleting row *i* left row
    *i+1*'s state sitting on what had become row *i*, and the next render typed
    the whole tail of the table back over itself one place up: the deletion
    reached the project (``del rows[index]`` always ran) and was then overwritten
    row by row, leaving the **last** row as the one that visibly disappeared.
    Clicking "Delete row 2 - aileron" on ``ga6_normal`` removed ``flap``.

    This is :mod:`app_shell.widget_keys`' argument at table scope: a renumbered
    row is a **different widget**, and re-seeding cannot fix it. Rows *above*
    ``index`` did not move and keep their state -- retiring them would discard an
    edit typed in the same interaction as the click.

    Invisible until 2026-08-30: every fixture carried two surfaces, and deleting
    row 2 of 2 removes the last row either way. ``ga6_normal`` now carries seven.
    """
    table = widget_key(prefix) or prefix
    for key in [k for k in list(st.session_state)
                if isinstance(k, str) and _is_renumbered(k, table, index)]:
        del st.session_state[key]
    # The row picker of a flat table holds an index into a list that just got
    # shorter; it re-seeds to the first row.
    st.session_state.pop(widget_key(f"_delete_choice.{prefix}"), None)
    # Grid frames are cached per page visit (_FRAME_CACHE_KEY), so a polyline
    # inside a renumbered row would keep drawing the row that used to be there.
    cache = st.session_state.get(_FRAME_CACHE_KEY)
    if isinstance(cache, dict):
        for ckey in [k for k in cache
                     if isinstance(k, str) and _is_renumbered(k.split("|", 1)[0], table, index)]:
            del cache[ckey]


def _delete_button(where: Any, rows: List[Any], index: int, prefix: str,
                   title: str) -> None:
    """A per-row delete control, naming the row it removes (:func:`_delete_row`)."""
    where.button(
        f"\U0001f5d1 Delete row {index + 1} · {title}",
        key=widget_key(f"{prefix}.{index}.delete"),
        on_click=_delete_row, args=(rows, index, prefix),
        help=f"Removes **{title}** from the project. The row count follows; "
             "nothing else in the table moves.")


def _empty_table_note(label: str, paths: Sequence[str]) -> str:
    """What an empty list table is hiding, generated from its own field set.

    Every empty list in the GUI gains this, not just the one the review caught
    (#98, C210-29; rule 4): at zero rows the fields exist nowhere on the page,
    so the caption is the only trace that adding a row is how they are reached.
    """
    names = ", ".join(_field_label(p) for p in paths)
    return (f"0 rows — nothing entered. The {label} fields are off the page "
            f"until a row is added: {names}.")


def _delete_surplus(rows: List[Any], count: int, prefix: str) -> None:
    """Drop the rows past ``count`` -- and the retained state that brought them back.

    The surplus button ran its ``del rows[count:]`` in the button's ``if`` body
    and left every trace of the deleted rows in place. The flat grid's frame
    cache and its ``st.data_editor`` state are keyed by row count, so counting
    back up to the old count found the old frame waiting and the next render
    persisted the deleted rows onto the blank seeds: on ``ga6_normal``, delete
    the last two weight items, count up two, and *Fuel to gross wt* and
    *Ballast* return as if never deleted -- the L-8d mutation half, live at the
    tail of the table (#29, 2026-10-18). This is :func:`_delete_row`'s contract
    for that tail: the deletion retires the state of every row at or past
    ``count`` (:func:`_retire_renumbered_rows`, which also drops the grid's own
    state and cached frame) so the model wins. An ``on_click`` callback for the
    same reason as the others: widget state may only be written before its
    widget is instantiated.
    """
    del rows[count:]
    _retire_renumbered_rows(prefix, count)
    st.session_state[widget_key(f"{prefix}.count")] = len(rows)


def _offer_table_seed(project: Project, prefix: str, rows: List[Any]) -> None:
    """The registry's table-seed button, saying what the click does before it (#269).

    ``field_registry.TABLE_SEEDS`` (note 57 D-57.7): a list a program the project
    has already run can propose rows for -- today the weight data base, from
    WTESTIMA's component weights. The plan is built first and its own caption is
    shown above the button, so *merge, refuse or replace* is answered before the
    click rather than by a caption written after it; the rows land through the
    project's own list, editable like anything typed. Offered with the table
    empty too, which is the case that matters most and the one an early return
    on ``not rows`` would have skipped.
    """
    seed = fr.TABLE_SEEDS.get(prefix)
    if seed is None:
        return
    plan = seed(project)
    st.caption(plan.caption())
    if not plan.offers:
        return
    # The plan names its source where it has one (#387); the items seed
    # predates that and keeps its wording.
    label = getattr(plan, "button", f"Seed {len(plan.add)} row(s) from the estimate")
    st.button(label,
              key=widget_key(f"_seed.{prefix}"),
              on_click=_seed_rows, args=(rows, list(plan.add), prefix))


def _seed_rows(rows: List[Any], add: List[Any], prefix: str) -> None:
    """Append the seeded rows and move the row counter with them.

    An ``on_click`` callback for the same reason :func:`_delete_row` is one: the
    counter's retained state outlives the click, and widget state may only be
    written before the widget is instantiated. Seeding in the button's ``if``
    body left the counter at the old count, so the very next render said *"the
    row count says 24, but Items still holds 41"* and offered **"Delete the
    last 17 row(s)"** -- exactly the rows just seeded, one click from gone,
    under the seed contract's own *adds, never deletes* (the 0.8.4 closure
    review). The rows land on the project's own attached list: the seed adds,
    and the rows already there keep their stations, tags and inertias.
    """
    rows.extend(add)
    st.session_state[widget_key(f"{prefix}.count")] = len(rows)


#: Per list table, what its rows still owe before a program can believe them.
#: The sentence is the calc's (one owner, every renderer), never spelled again
#: here.
_TABLE_DEBTS: Dict[str, Callable[[Project], str]] = {
    "weight.items[]": unplaced_warning,
}


def _warn_unplaced(project: Project, prefix: str) -> None:
    """Rows that carry weight and have not been positioned or tagged, said loudly.

    The other half of D-57.7: a seeded row arrives with a weight and nothing
    else, and until it is given a station and a component tag it sits at the
    datum on the fuselage beam -- moving the CG and the body shear while looking
    like data. ``st.warning``, not a caption, and it stays on the page until the
    rows are placed rather than appearing once in the click's success message.
    """
    debt = _TABLE_DEBTS.get(prefix)
    if debt is None:
        return
    owed = debt(project)
    if owed:
        st.warning(owed)


def render_table(project: Project, prefix: str, paths: Sequence[str]) -> None:
    """One list record. Flat rows get a data editor; rows holding a composite get
    an expander each, because a table cell cannot hold a polyline."""
    rows = rows_at(project, prefix)
    cls = row_class(prefix, paths)
    if cls is None:
        st.warning(f"`{prefix}` cannot be created on this project.")
        return

    label = pretty(prefix.rstrip(fr.LIST_MARKER).rsplit(".", 1)[-1])
    # One list, one owner of its rows (design note 69 D-69.14): a list whose
    # fields render on two pages -- ``engines[]``, its locations on Geometry and
    # its powerplant data on Engine Mount -- adds and deletes rows on the page
    # the registry names, and renders **rows only** everywhere else: no counter,
    # no surplus delete, no per-row delete, each row headed by what identifies
    # it on the owning page. Two add/delete sets for one list would be two
    # places to lose an engine.
    owner = fr.LIST_ROW_OWNER.get(prefix)
    if owner is not None and owner != _current_page():
        st.caption(f"{label} rows are added and removed on the "
                   f"**{wf.BY_KEY[owner].title}** page; this page edits them.")
        if not rows:
            st.caption(_empty_table_note(label, paths))
            return
        for index, row in enumerate(rows):
            with st.expander(f"{index + 1} · {_row_title(row, paths, f'{prefix}.{index}')}",
                             expanded=index == 0):
                render_record_row(row, paths, f"{prefix}.{index}", project,
                                  prefix=prefix)
        _warn_unplaced(project, prefix)
        return
    # Bounded, a large jump confirmed, re-seeded when the model moved (#244):
    # ``count_input`` is the one owner, shared with the LRA mesh counts.
    count = count_input(st, f"{label} — rows", len(rows), key=f"{prefix}.count",
                        floor=0, cap=fr.ROW_COUNT_CAP, baseline=len(rows),
                        noun=f"{label} rows")
    count = len(rows) if count is None else count
    while len(rows) < count:
        rows.append(seeded(cls, prefix, len(rows),
                           taken=[getattr(r, "name", "") for r in rows]))
    # Counting **down** deletes nothing. ``rows`` is the project's own attached
    # list, so the ``rows.pop()`` that used to close this gap destroyed entered
    # data during a render pass: typing 3 here dropped 21 of 24 weight items with
    # no confirmation and no undo, and counting back up returned blanks -- the
    # user-triggered half of the #51 data-loss class the generation stamp closed
    # only for the state-triggered one. The same pop also fired with no user
    # interaction at all when the model grew underneath a retained count
    # (``02_parked.md`` L-8d's mutation case; #78's seed button is such a
    # writer). The model wins both ways now, and a deletion is a deliberate,
    # named click.
    if count < len(rows):
        surplus = len(rows) - count
        going = [getattr(r, "name", "") or f"row {i + 1}"
                 for i, r in enumerate(rows[count:], start=count)]
        shown = ", ".join(f"**{n}**" for n in going[:6]) + (" …" if len(going) > 6 else "")
        st.warning(
            f"The row count says {count:,d}, but {label} still holds "
            f"{len(rows):,d}. Counting down does not delete entered rows. To "
            f"remove the last {surplus:,d} ({shown}), use the button below — "
            "otherwise set the count back."
        )
        st.button(f"🗑 Delete the last {surplus:,d} row(s) of {label}",
                  key=widget_key(f"{prefix}.delete_surplus"),
                  on_click=_delete_surplus, args=(rows, count, prefix))
    _offer_table_seed(project, prefix, rows)
    if not rows:
        # An empty list used to be a bare rows counter with no trace of the
        # fields it hides -- for `aero.surfaces` that was the whole AIRLOADS
        # block, and the owner could not find it (#98, C210-29). The caption is
        # generated from the page's own field set, never hand-written: a
        # hand-written list per table is the doc-currency failure mode, one
        # caption per list drifting the moment a field is added.
        st.caption(_empty_table_note(label, paths))
        return

    if (any(is_composite(fr.field_type(p)) for p in paths)
            or any(nested_prefix(p) for p in paths)):
        for index, row in enumerate(rows):
            title = _row_title(row, paths, f"{prefix}.{index}")
            with st.expander(f"{index + 1} · {title}", expanded=index == 0):
                render_record_row(row, paths, f"{prefix}.{index}", project,
                                  prefix=prefix)
                _delete_button(st, rows, index, prefix, title)
    else:
        _render_flat_table(rows, paths, prefix)
    _warn_unplaced(project, prefix)


def render_record_row(row: Any, paths: Sequence[str], key_prefix: str,
                      project: Any = None, prefix: str = "") -> None:
    """One row of a composite-bearing table, laid out like a record block.

    ``key_prefix`` carries the row index into every widget key: one registry
    path is N widgets across N rows, and Streamlit needs each of them named.
    ``prefix`` is the table's; a path on a record *inside* the row (a CG
    case's ``loading``, #290) is rendered by :func:`render_nested` under the
    row's own fields rather than as a field of the row.
    """
    own = [p for p in paths if not prefix or fr.record_of(p) == prefix]
    scalars = [p for p in own if not is_composite(fr.field_type(p))]
    composites = [p for p in own if is_composite(fr.field_type(p))]
    for start in range(0, len(scalars), _COLUMNS):
        columns = st.columns(_COLUMNS)
        for column, path in zip(columns, scalars[start:start + _COLUMNS]):
            render_scalar(row, path, key=f"{key_prefix}.{_leaf(path)}", container=column,
                          project=project)
    for path in composites:
        render_field(row, path, key=f"{key_prefix}.{_leaf(path)}", project=project)
    if prefix:
        for child in _child_records(prefix, paths):
            render_nested(row, child, paths, key_prefix, project)


def _child_records(prefix: str, paths: Sequence[str]) -> List[str]:
    """The record prefixes sitting directly on ``prefix``, in path order."""
    out: List[str] = []
    for p in paths:
        record = fr.record_of(p)
        while record and fr.record_of(record) != prefix:
            record = fr.record_of(record)
        if record and record != prefix and record not in out:
            out.append(record)
    return out


def nested_record_class(prefix: str) -> Optional[type]:
    """The dataclass a nested record prefix names, or ``None``.

    The renderer's own answer to *can this record be addressed through its
    row*: the prefix sits inside a list row (:func:`nested_prefix`) and its
    field is a dataclass, Optional or not. ``tests/test_oracle_gui.py``'s
    tier gate asks this, so a record it cannot answer for stays JSON-only.
    """
    if not nested_prefix(prefix + ".x"):
        return None
    inner, _ = _unwrap_optional(fr.field_type(prefix))
    return inner if isinstance(inner, type) and dataclasses.is_dataclass(inner) else None


def _attach_nested(owner: Any, attr: str, prefix: str, project: Any) -> None:
    """Create the nested record on its owner, for real, by a named click."""
    seed = NESTED_SEEDS.get(prefix)
    cls = nested_record_class(prefix)
    if seed is not None:
        setattr(owner, attr, seed(project, owner))
    elif cls is not None:
        setattr(owner, attr, seeded(cls, prefix))


def _detach_nested(owner: Any, attr: str) -> None:
    setattr(owner, attr, None)


def render_nested(owner: Any, prefix: str, paths: Sequence[str], key_prefix: str,
                  project: Any = None) -> None:
    """A record inside a list row: a CG case's loading (#290, note 63 D-63.9).

    The same posture as :func:`render_record` one level up (#143): an
    Optional nested record is created and removed by a **named click**, its
    fields off the page until then, so visiting the row attaches nothing and a
    touch inside the block cannot mint a loading of its own. The *Add* click
    creates what :data:`NESTED_SEEDS` says -- for a loading, the searched one
    entered as found -- and the remove is a plain button rather than the
    expander :func:`_offer_record_remove` uses, because this block already
    sits inside the row's expander and Streamlit nests none.
    """
    attr = _leaf(prefix)
    hint = fr.field_type(prefix)
    _inner, optional = _unwrap_optional(hint)
    if nested_record_class(prefix) is None:
        return
    under = [p for p in paths if p.startswith(prefix + ".")]
    own = [p for p in under if fr.record_of(p) == prefix]
    title = fr.DISPLAY_GROUPS.get(own[0]) if own else None
    title = title or pretty(attr)
    key = f"{key_prefix}.{attr}"
    value = getattr(owner, attr, None)
    box = st.container(border=True)
    with box:
        st.markdown(f"**{title}**")
        st.caption(f"`{prefix}`")
        if value is None:
            if optional:
                names = ", ".join(_field_label(p) for p in own)
                st.caption(
                    f"Not entered. The {title} fields are off the page until "
                    f"the record is added: {names}.")
                st.button(
                    f"\u2795 Add {title}", key=widget_key(f"_add.{key}"),
                    on_click=_attach_nested, args=(owner, attr, prefix, project),
                    help=f"Creates `{prefix}` on this row and puts its fields on "
                         "the page. It can be removed again.")
            return
        # The fields design note 25 fixes are stated, not offered (#387, B4):
        # the ballast's seven tags render as one caption with their values.
        fixed = [p for p in own if p in fr.FIXED_NESTED_FIELDS]
        render_record_row(value, [p for p in own if p not in fr.FIXED_NESTED_FIELDS],
                          key, project, prefix=prefix)
        if fixed:
            st.caption("Fixed by the loading model (design note 25), so not editable here: "
                       + "; ".join(f"**{_field_label(p)}** {fr.FIXED_NESTED_FIELDS[p]}"
                                   for p in fixed) + ".")
        for child in _child_records(prefix, under):
            render_nested(value, child, under, key, project)
        note = NESTED_NOTES.get(prefix)
        if note is not None:
            st.caption(note(project, owner, value))
        if optional:
            st.button(
                f"\U0001f5d1 Remove {title}", key=widget_key(f"_remove.{key}"),
                on_click=_detach_nested, args=(owner, attr),
                help=f"Removes `{prefix}` from this row, with everything entered "
                     "in it. The programs that read it fall back to what they do "
                     "when it was never there.")


def _row_title(row: Any, paths: Sequence[str], key_prefix: str) -> str:
    """The row's name for its expander title, read from the widget state first.

    The title is emitted before the name widget inside the expander runs, but on
    the rerun that carries the edit Streamlit already holds the typed value
    under the widget's key -- so the title says what the user just typed
    instead of lagging one keystroke behind (#64, PB-4).
    """
    for path in paths:
        if _leaf(path) == "name":
            typed = st.session_state.get(widget_key(f"{key_prefix}.name"))
            name = typed if isinstance(typed, str) else getattr(row, "name", "")
            return str(name or "(unnamed)")
    return type(row).__name__


def _render_flat_table(rows: List[Any], paths: Sequence[str], prefix: str) -> None:
    """Scalar-only rows as one ``st.data_editor``, converted at both edges."""
    system = active_system()
    units = {p: field_unit(_leaf(p)) for p in paths}
    headers = {
        p: f"{_field_label(p)} ({_unit_label(units[p], system)})".replace(" ()", "")
        for p in paths
    }
    # Stable per page visit (C210-4, _FRAME_CACHE_KEY). Row count IS in the
    # cache key here: these tables are sized by the count widget outside the
    # grid, so a count change must rebuild the frame (from the model, which
    # holds every persisted edit) while cell edits must not.
    frame = _stable_frame(
        f"{widget_key(prefix)}|{system.value}|{len(rows)}",
        lambda: pd.DataFrame([
            {headers[p]: _cell_out(getattr(row, _leaf(p)), units[p]) for p in paths}
            for row in rows
        ], columns=[headers[p] for p in paths]),
    )
    edited = st.data_editor(
        frame, key=widget_key(prefix), width="stretch", column_config={
            headers[p]: _column_config(p, headers[p]) for p in paths
        },
    )
    kept: List[str] = []
    with st.expander("\U0001f5d1 Remove a row", expanded=False):
        # A grid cannot carry a per-row button, so the flat shape picks the row
        # by name and deletes it here; the expander shape puts the same control
        # inside each row (#72, PB-23). Both go through :func:`_delete_row`.
        # ``_``-prefixed like the shell's own widgets: this picker holds no
        # project value, so the round-trip journey must not try to type it.
        # The labels are read **once**, here, and the picker formats from that
        # list: a ``format_func`` that reaches back into the live rows is
        # re-evaluated later against a list that has since moved, and then it
        # cannot find its own option (the round-trip journey does exactly that).
        titles = [f"{i + 1} · {_row_title(row, paths, f'{prefix}.{i}')}"
                  for i, row in enumerate(rows)]
        chosen = st.selectbox(
            "Row", list(range(len(rows))), key=widget_key(f"_delete_choice.{prefix}"),
            format_func=lambda i: titles[i] if i < len(titles) else str(i + 1))
        _delete_button(st, rows, int(chosen), prefix, titles[int(chosen)])

    for row, (_index, edited_row) in zip(rows, edited.iterrows()):
        for path in paths:
            if (_cell_in(row, path, edited_row[headers[path]], units[path])
                    and headers[path] not in kept):
                kept.append(headers[path])
    # Clearing a required cell restores the old value, which it must -- ``None``
    # is not one of that field's values -- but it used to do it in silence: the
    # number reappeared in the cell with nothing to say why, reading as a grid
    # that had eaten the edit (#72, PB-23). The sibling rule for a *row* with an
    # empty cell is stated by ``render_curve``; this is the cell rule.
    if kept:
        st.caption(
            f"{', '.join(kept)} cannot be empty — the previous value was kept. "
            "Type a new one to change it, or delete the row below to remove it.")


def _column_config(path: str, header: str) -> Any:
    enum = _enum_of(fr.field_type(path))
    if enum is not None:
        return st.column_config.SelectboxColumn(
            header, options=[m.value for m in enum], help=_help(path))
    choices = fr.ROW_SELECTOR_CHOICES.get(path)
    if choices is not None:
        # A row selector is a choice in the grid too (#98, C210-46) -- free
        # text here would let a typo route a tab to the wrong component.
        return st.column_config.SelectboxColumn(
            header, options=list(choices), help=_help(path))
    inner, _ = _unwrap_optional(fr.field_type(path))
    if inner in (float, int):
        # An explicit NumberColumn, not the inferred generic cell: the generic
        # number editor refused a typed minus sign (C210 build review
        # 2026-08-23 -- "-25" landed as "25", silently, on a station column).
        return st.column_config.NumberColumn(header, help=_help(path))
    return st.column_config.Column(header, help=_help(path))


def _cell_out(value: Any, unit: FieldUnit) -> Any:
    if isinstance(value, Enum):
        return value.value
    return _to_display(value, unit)


def _cell_in(row: Any, path: str, value: Any, unit: FieldUnit) -> bool:
    """Write one edited cell back to its row; report a *required* cell kept.

    An emptied cell clears an Optional column and is refused by a required one
    -- the return value says which happened, so the grid can state the refusal
    instead of just putting the old number back (#72, PB-23).
    """
    name = _leaf(path)
    hint = fr.field_type(path)
    inner, optional = _unwrap_optional(hint)
    if value is None or (isinstance(value, float) and pd.isna(value)):
        _persist(row, name, None if optional else getattr(row, name))
        return not optional and getattr(row, name, None) is not None
    # Past the NaN guard the cell held a concrete value, so it is a real entry
    # even when falsy -- a typed 0 into an unfilled Optional column must land,
    # which _persist's absent-stays-absent clause would drop (#35, CR-A-3).
    enum = _enum_of(inner)
    if enum is not None:
        _set_entered(row, name, enum(value))
    elif inner is bool:
        _set_entered(row, name, bool(value))
    elif inner is str:
        _set_entered(row, name, str(value))
    elif inner is int:
        _set_entered(row, name, int(value))
    else:
        _set_entered(row, name, float(_to_imperial_kept(value, unit, getattr(row, name, None))))
    return False


# --------------------------------------------------------------------------- #
# The page
# --------------------------------------------------------------------------- #
def page_groups(key: str) -> List[Tuple[str, List[str]]]:
    """``[(record prefix, [field paths])]`` for one oracle page, in registry order.

    The whole page definition: no hand-written list of what a page shows, and no
    field on a page the registry does not put there.

    **Both tiers** since #266 (note 57 D-57.2). The filter used to be
    :func:`~sloads.field_registry.oracle_input_paths`, which made this one line
    the whole of the charter barrier: 79 sloads-only fields were unreachable in
    this GUI because a page definition dropped them, and the JSON editor was the
    only way in. What is filtered out now is only what no widget can address --
    :data:`~sloads.field_registry.JSON_ONLY_RECORDS`, a record inside a list row
    -- and that exclusion is declared with its reason in the registry rather
    than being a tier's worth of fields falling through a page definition.

    The two tiers are not separated into sections here: they interleave by
    record, each extension field carrying :data:`EXTENSION_MARK`. See that
    constant for why the tier is marked on the widget and not on a section.
    """
    groups: Dict[Tuple[str, str], List[str]] = {}
    for row in fr.REGISTRY:
        if row.page != key or fr.tier_of(row.path) is fr.Tier.JSON_ONLY:
            continue
        # Grouped by record prefix *and* display-group title (#95, C210-6):
        # a titled path renders in its own section even beside untitled
        # fields of the same record, so a wing quantity that lives on a tail
        # record for SELECT's convenience stops rendering as tail data.
        title = fr.DISPLAY_GROUPS.get(row.path, "")
        # A record inside a list row renders inside that row (#290), so its
        # paths join the list's group: see :func:`nested_prefix`.
        groups.setdefault((group_prefix(row.path), title), []).append(row.path)
    return [(prefix, paths) for (prefix, _title), paths in groups.items()]


def _page_has_grid(groups: Sequence[Tuple[str, Sequence[str]]]) -> bool:
    """True when any group renders a ``st.data_editor`` grid: a list record
    (flat table or expander rows, which may hold curve grids) or a curve field
    on a plain record."""
    for prefix, paths in groups:
        if prefix.endswith(fr.LIST_MARKER):
            return True
        for p in paths:
            element = _list_element(fr.field_type(p))
            if element is not None and not (
                    isinstance(element, type) and issubclass(element, Enum)):
                return True
    return False


def _render_groups(project: Project, groups: List[Tuple[str, List[str]]],
                   system: Any) -> None:
    """Each registry group of a page: heading, schema path, note, widgets.

    Adjacent groups that share a ``DISPLAY_GROUPS`` title render under **one**
    heading (design note 69 D-69.5, owner ruling Q3): the Fuselage section is
    the outline record's two scalars and its ``sections[]`` table, two record
    prefixes with one title, and the Engines section is the root
    ``engine_layout`` beside the ``engines[]`` locations. Each group keeps its
    own schema-path caption and its own record controls, so merging the heading
    merges nothing else -- the table's row counter still renders once, for the
    table.
    """
    previous_title: Optional[str] = None
    for prefix, paths in groups:
        # The display-group title wins over the record name (#95, C210-6):
        # page_groups splits titled paths into their own group, so one
        # lookup on the group's first path names the whole section.
        title = (fr.DISPLAY_GROUPS.get(paths[0])
                 or pretty(prefix.rstrip(fr.LIST_MARKER).rsplit(".", 1)[-1] or "Project"))
        if title != previous_title:
            if previous_title is not None:
                st.divider()
            st.subheader(title)
        previous_title = title
        # The caption is the schema path, as code. The root group has no
        # path, so it says what it is instead of rendering ``(project)`` in
        # backticks -- which reads as a path, and there is no such path
        # (PB-22).
        st.caption(f"`{prefix}`" if prefix
                   else "Fields held on the project itself, not in a slice")
        group_note = GROUP_NOTES.get(prefix)
        if group_note is not None:
            note_text = group_note(project)
            if note_text:
                st.caption(note_text)
        # The CG cases' summary table reads better *above* its eleven
        # expanders than three screens below them (#387, review B4): a
        # group in this set renders its read-only table first.
        table_first = prefix in GROUP_TABLE_FIRST
        if table_first:
            render_group_table(project, prefix, system)
        if prefix.endswith(fr.LIST_MARKER):
            render_table(project, prefix, paths)
        else:
            render_record(project, prefix, paths)
        if not table_first:
            render_group_table(project, prefix, system)
    if groups:
        st.divider()


def render_page_inputs(project: Project, key: str, system: Any) -> None:
    """The registry's rows for a page that is not an analysis step.

    The Beam Model page renders the ``lra_mesh`` counts (note 67 D-67.3) with
    the same widgets, the same extension mark and the same attach-on-touch rule
    an analysis page gives its fields: nothing here is a second form. What it
    leaves out is the analysis -- no run, no results, no selector checks --
    because the page has none.
    """
    _PENDING.clear()
    _reset_frame_cache(key)
    groups = page_groups(key)
    if any(fr.tier_of(p) is fr.Tier.EXTENSION
           for _prefix, paths in groups for p in paths):
        st.caption(EXTENSION_NOTE)
    _render_groups(project, groups, system)
    # Attach what the widgets were given, only if something was (OG-F), and
    # bring derived slices up to date -- both idempotent, as on every page.
    commit_pending()
    refresh_derived(project)


def render_step(key: str) -> None:
    """Render the oracle GUI page for workflow step ``key``."""
    _PENDING.clear()
    _reset_frame_cache(key)
    step = wf.BY_KEY[key]
    # ``switch_action=False``: an out-of-band airplane is still told its results
    # are an extrapolation, but concept mode is not this GUI's to enter (OG-1) --
    # the button wrote ``speeds.category="C"`` and seeded the concept load
    # factors from a GUI that shows neither (CR-A-4).
    ctx = page_header(key, caption=_step_caption(step), switch_action=False)

    # A page for a condition this airplane cannot have collects nothing. 23.367 on
    # a single or centreline engine has no yaw forcing at all, and the page used to
    # take a full simulation's inputs and then print zero tail load, zero yaw rate
    # and "NOT recovered ... uncontrollable" -- a verdict about an airplane that has
    # no engine-out case (#84, C210-43). Said and withheld here, one step earlier
    # than the #66/PB-7 results withhold: there is no input to take, not merely
    # nothing to show. Keyed by a table so the next such condition is data.
    reason = step_not_applicable(key, ctx.project)
    if reason:
        st.info(reason)
        return

    groups = page_groups(key)

    if not groups:
        st.info(
            f"**{step.title}** takes no input of its own — "
            f"{step.bas or 'it'} reads what the pages before it produced "
            f"({', '.join(step.requires) or 'nothing'})."
        )
    else:
        # What the mark on a label means, said once above the fields rather
        # than repeated on every widget (#266, note 57 gate 4). Rendered only
        # where there is something marked: a page of original-suite inputs
        # alone looks exactly as it did before the tiers existed.
        if any(fr.tier_of(p) is fr.Tier.EXTENSION
               for _prefix, paths in groups for p in paths):
            st.caption(EXTENSION_NOTE)
        if _page_has_grid(groups):
            # Everything a grid on this page will do with a keystroke, said
            # once above the first one.
            #
            # How a cell commits is Streamlit's behaviour, not ours, and is
            # owned by the shell rather than by this page, so it cannot drift
            # (:data:`~app_shell.components.GRID_COMMIT_NOTE`, #77). It was
            # said here until 2026-08-23 and then withdrawn as fixed: Enter
            # dropping an entry was *also* a symptom of C210-4, the remount
            # race that was ours, and when _stable_frame closed that race the
            # warning went out with it. The two presented identically and only
            # one of them was fixed.
            st.caption(GRID_COMMIT_NOTE)
            # Asked for by the owner mid-build (C210 review 2026-08-23): a
            # part-filled row is deliberately held out of the project, which is
            # invisible until it vanishes on a rerun.
            # Both halves, because the first one alone was read as a promise the
            # page does not keep: a *grid* row with an empty cell is held out,
            # but a row created with the row counter is part of the project the
            # moment it appears -- blank, saved, and (a zero-weight CG case) able
            # to stop a downstream page from running at all.
            st.caption(
                "Grid rows with an empty cell are not saved — fill every column "
                "to keep the row. A row added with a **row counter** is part of "
                "the project as soon as it appears, blank or not: fill it in, or "
                "count back down and delete it."
            )
        _render_groups(ctx.project, groups, ctx.system)

    # Records the widgets were given are attached only now, and only if the pass
    # put something in them (OG-F): visiting a page must not dirty a project.
    commit_pending()
    # ...and the slices the inputs derive (``Project.mass`` from the items) are
    # brought up to date by their one owner (#62, PB-1). Idempotent by value, so
    # a visit still dirties nothing; this GUI has no Apply for the user to miss.
    refresh_derived(ctx.project)

    # Names the calc keys on must be unique and present, or the numbers below
    # would be the wrong airplane's (two CG cases with one name collapse to
    # one; #63, PB-5). Said here, and the results withheld, rather than
    # discovered in a changed TAILDIST table.
    problems = duplicate_selectors(ctx.project)
    # Likewise an engine layout that disagrees with the engine count: accepted
    # in-session (two widgets, either order), it used to save a file the loader
    # refused (#66, PB-7). The rule is the model's; it is said on every page
    # because the file it would write is every page's.
    layout_problem = ctx.project.engine_layout_problem()
    if layout_problem:
        # Both owning pages resolved from the registry, so the message follows
        # any re-tag -- since C210-44 (#99) the layout is entered on Geometry
        # while the engine rows stay on Engine Mount Loads, so the two are
        # named separately.
        layout_page = wf.BY_KEY[fr.entry("engine_layout").page].title
        engines_page = wf.BY_KEY[fr.entry("engines[].engine_designation").page].title
        where = (f"the {layout_page} page" if layout_page == engines_page
                 else f"the {layout_page} (layout) and {engines_page} (engine rows) pages")
        problems.append(f"{layout_problem} -- set the engine layout and the engine "
                        f"rows to agree on {where}.")
    # Part 25 with a Part 23 category (design note 80 D-80.3): every runner
    # refuses it, so the page says why once instead of a traceback per module.
    basis_problem = ctx.project.basis_problem()
    if basis_problem:
        basis_page = wf.BY_KEY[fr.entry("certification_basis").page].title
        category_page = wf.BY_KEY[fr.entry("speeds.category").page].title
        problems.append(f"{basis_problem} -- set the basis on the {basis_page} page "
                        f"or the category on the {category_page} page.")
    if problems:
        for problem in problems:
            st.error(problem)
        st.info("Results are withheld until the inputs above agree.")
        return

    # The entered data, drawn (#267, note 60 D-60.4). Above the results
    # deliberately: the pre-run tier exists so a planform, a CG envelope or a
    # control surface on its host can be checked *before* the analysis is run,
    # and a figure of what was typed belongs with the form it was typed into.
    # Everything below reads the project and edits nothing, so the three
    # blocks share one resolution of the V-n matrix and the critical set (#452).
    # The scope starts here and not at the top: the form above commits edits.
    with resolution_scope(ctx.project):
        render_input_figures(ctx.project, key, ctx.system)

        # A page that takes no input still runs its programs -- Tail Loads reads
        # entirely upstream and is all output (OG-E).
        render_results(ctx.project, key, ctx.system)

        # ...and what they produced, drawn. Below the tables rather than above
        # them: the figure is how the numbers are read, not a substitute for
        # them, and the oracle's own printout is what this GUI leads with.
        render_result_figures(ctx.project, key, ctx.system)


def _step_caption(step: wf.WorkflowStep) -> str:
    programs = step.bas or "—"
    return f"{programs} · {step.summary}"


__all__ = [
    "CHOICES", "EXTENSION_MARK", "EXTENSION_NOTE",
    "GROUP_NOTES", "GROUP_TABLES", "MAP_KEYS", "MEMBER_LABELS", "NESTED_NOTES",
    "NESTED_SEEDS", "blank", "commit_pending", "group_prefix", "is_composite",
    "nested_prefix", "nested_record_class", "optional_steps", "page_groups",
    "record_at", "render_field", "render_fraction_map", "render_group_table",
    "render_name_set", "render_nested", "render_page_inputs", "render_record",
    "render_scalar", "render_step", "render_table", "row_class", "rows_at", "seeded",
]

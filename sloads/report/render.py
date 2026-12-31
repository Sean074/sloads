"""Render calculation results into shareable formats.

Modernized output: a flat list of rows for on-screen tables and a plain-text
report for download. No printer escape codes (unlike the original LPRINT).

This module is ``sloads/report.py`` verbatim, moved into the ``report`` package
at Step G8.1 exactly as ``models.py`` -> ``models/`` moved at M3-1. Every public
name here is re-exported from :mod:`sloads.report`, so ``from sloads.report
import load_cases_to_rows`` keeps working unchanged -- the move is mechanical,
not an API change. It owns the **limit -> ultimate boundary** for tabular and
text output (see CLAUDE.md's ultimate-load contract).
"""

from __future__ import annotations

import re
from typing import Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

from ..case_ids import NO_LOAD_ID, deck_load_id, stated_paragraph
from ..constants import IN_PER_FT
from ..frames import is_report_only
from ..load_keys import (
    FX_THRUST,
    FY_SIDE,
    FZ_VERTICAL_2_5G,
    FZ_VERTICAL_A2,
    LOAD_CASE_KEYS,
    LOC_KEYS,
    MX_MOUNT_TORQUE,
    VERTICAL_KEYS,
    gyro_key,
    parse_gyro_key,
)
from ..models import ConditionResult, CriticalCondition, EngineInput, LoadValue
from ..safety_factors import is_ultimate, load_type_of, shared_ultimate
from ..units import (  # noqa: F401 -- format_value/NonFiniteValue re-exported (#338)
    NonFiniteValue,
    UnitSystem,
    convert_results,
    format_value,
)
from ..units import is_load_unit as _is_load_unit

# --------------------------------------------------------------------------- #
# The one basis at the render/export boundary (note 49 OR-116)
# --------------------------------------------------------------------------- #
# The calc emits LIMIT loads (oracle-locked) and every render states them as
# they are: no surface scales a load, and the case's ``safety_factor`` is stated
# in the ``SF`` column for the sizing analysis to apply. *Which* quantities are
# loads -- forces, moments and design pressures, never lengths, masses, inertias,
# areas, speeds, angles or the dimensionless load factors -- is
# ``units.LOAD_UNITS`` / ``units.is_load_unit``, imported above: the rule has a
# second consumer since note 48 (``safety_factors.prescribes_factor``), so it has
# one owner rather than a copy here (CLAUDE.md rule 3).

# The ``-ULT`` marker survives on exactly the two families computed already
# ultimate at SF = 1.0 (23.367(a)(2), 23.561(b); OR-118), as part of the load's
# units string (lbs-ULT, Nm-ULT, ...). Non-load quantities keep their plain units.
_ULT_UNITS = {
    "lb": "lbs-ULT",       # force (lbf)
    "ft-lb": "ft-lb-ULT",  # moment / torque
    "lb-in": "lb-in-ULT",  # moment
    "lb/in^2": "lb/in^2-ULT",  # design pressure (psi)
    "N": "N-ULT",          # SI force
    "N·m": "Nm-ULT",       # SI moment
    "N·mm": "Nmm-ULT",     # SI moment, solver deck
    "kPa": "kPa-ULT",      # SI design pressure
    "MPa": "MPa-ULT",      # SI design pressure, solver deck (N/mm^2)
}


def _ult_units(units: str, quantity: str = "") -> str:
    """The ULTIMATE-marked units string for a load; plain units pass through.

    A load unit takes its ``-ULT`` marker (``lb`` -> ``lbs-ULT``, ``N·m`` ->
    ``Nm-ULT``); a non-load quantity (weight, length, inertia, area, speed, angle,
    dimensionless load factor) is returned unchanged.
    """
    if not _is_load_unit(units, quantity):
        return units
    return _ULT_UNITS.get(units, f"{units}-ULT")


# The public marking wrapper. There is no scaling wrapper any more: note 49
# OR-116 removed the multiply, so the boundary marks and never scales, and
# ``ultimate_units`` marks only a load already at SF = 1.0 (OR-118).
def ultimate_units(units: str, quantity: str = "") -> str:
    """The ULTIMATE-marked units string for a load; non-load units pass through unchanged."""
    return _ult_units(units, quantity)


# --------------------------------------------------------------------------- #
# The basis statements (note 49 OR-116; the two-channel switch is gone, #29)
# --------------------------------------------------------------------------- #
def _basis_units(units: str, quantity: str, ultimate: bool = False) -> str:
    """The units string a load is stated in.

    A load is plain and its factor is stated in the ``SF`` column. The one
    exception is a load that is **already ultimate**: ``engine_ultimate``
    (23.367(a)(2)) and ``emergency`` (23.561(b)) are computed at ``SF = 1.0``
    and cannot be un-factored, so the ``-ULT`` marker survives on exactly those
    and nowhere else (OR-118). The marker is now rare, which is what makes it
    worth having.

    ``ultimate`` is the load class of the case this units string belongs to
    (``safety_factors.is_ultimate``: the load type's class, never the factor's
    value, #516). For a **shared column header** spanning many cases, pass
    :func:`_table_ultimate`, true only when every case in the table is of an
    ULTIMATE load type -- a header must never state a basis true of only some
    of its rows (OR-118a).
    """
    return _ult_units(units, quantity) if ultimate else units


def _table_ultimate(results) -> bool:
    """Whether every result in a table is of an ULTIMATE load type.

    The class a *shared* column header may state (OR-118a), read from its single
    owner: ``safety_factors.shared_ultimate``. The rule used to be written here
    and *assumed* in ``report.applied``, which is how a mixed table became
    possible in one deliverable and unthinkable in the other (note 44 OR-172
    made it actual). One owner, both readers.
    """
    return shared_ultimate(results)


def sf_cell(sf: Optional[float]) -> str:
    """The ``SF`` cell for a case: the factor, or ``N/A`` where none is prescribed.

    ``None`` is not 1.0 (#154, note 48 OR-82): a geometry table prescribes no
    factor at all, and printing 1.0 would state that one applies and happens to
    be unity.

    Public because it is the one place a factor becomes text for a reader
    (#180): a section that renders its own cell is a section that can print a
    number where the governing table prescribed none.
    """
    return "N/A" if sf is None else format_value(sf)


def _basis_header() -> str:
    """The one-line basis statement at the top of a text report.

    It states who applies the 23.303 factor, which ``CONVENTIONS.md`` §3
    requires of every load surface now that none of them applies it.
    """
    return ("Loads are LIMIT: the safety factor of 14 CFR 23.303 (25.303 on "
            "the Part 25 basis) is stated "
            "per case and applied nowhere in sloads, including the exported "
            "deck. Apply it in the sizing analysis. Load factors are limit. "
            "A load marked -ULT is already ultimate; apply nothing further.")


def _basis_banner(result) -> str:
    """The per-case basis marker in the text report: the case's load class and
    the factor stated against it (the class is the load type's, #516)."""
    sf = result.safety_factor
    if sf is None:
        return "[LIMIT, no safety factor applies]"
    if is_ultimate(result):
        return f"[already ultimate, SF={format_value(sf)} — apply nothing further]"
    return f"[LIMIT, SF={format_value(sf)} — apply in the sizing analysis]"


def results_to_rows(results: List[ConditionResult]) -> List[Dict[str, str]]:
    """Flatten results into rows suitable for a dataframe/table.

    Load quantities are the calc's own values with plain units, and the ``SF``
    column states the factor that will apply at the sizing analysis without
    applying it (note 49 OR-116). Non-load quantities (weights, positions,
    inertias, load factors) pass through with plain units and a blank ``SF``. A
    condition that prescribes no factor at all shows ``N/A`` (#154, note 48
    OR-82).

    **Data-shaped floor (#95, C210-8, owner directive):** a column that is
    empty in every row is dropped, so a property-table module (geometry, mass
    properties) renders as Condition / FAR / Quantity / Value / Units instead
    of carrying the load-case table's blank ID / Component / CG / Speed /
    Altitude / SF columns -- and a module whose conditions do carry case
    identity keeps exactly the columns its data fills.

    **Frame floor (design note 38 GF-6):** a value stated in the ground-line
    frame is the manual's analysis view, not a delivered load, and is dropped
    here -- :func:`sloads.frames.is_report_only` is the one rule. This is the
    **only** channel that drops it: :func:`module_text_report` renders
    ``r.values`` whole, so the primed set stays in the text report beside the
    body-frame deliverable rather than disappearing from the suite. A value with
    no frame (a sink rate, a load factor, a ground angle) is delivered as before.

    **The frame and the point are stated in-band (#141):** the ``Frame`` and
    ``Applied at`` columns carry :attr:`~sloads.models.LoadValue.frame` and
    :attr:`~sloads.models.LoadValue.point` verbatim, so a CSV forwarded on its
    own says which frame its numbers are in and which named point each force
    acts at. Both words already lived on the value; this channel used to drop
    them, leaving the application point stated only numerically (``x``/``y``/``z``
    per gear) and the frame only in the condition note, which the CSV also
    drops. They are ordinary columns, so the all-empty prune above removes both
    from every module that names neither -- no other module's CSV changes.
    """
    rows: List[Dict[str, str]] = []
    for r in results:
        ref = r.case_ref
        for v in r.values:
            if is_report_only(v.frame):
                continue
            is_load = _is_load_unit(v.units, v.quantity)
            rows.append(
                {
                    "ID": ref.case_id if ref else "",
                    "FAR": stated_paragraph(r),
                    "Condition": r.title,
                    "Component": ref.component if ref else "",
                    "CG": ref.cg if ref else "",
                    "Speed (kt)": format_value(ref.speed_kt, "kt(EAS)") if ref and ref.speed_kt is not None else "",
                    "Altitude (ft)": format_value(ref.altitude_ft, "ft") if ref and ref.altitude_ft is not None else "",
                    "Quantity": v.label,
                    "Value": format_value(v.value, v.units),
                    "Units": _basis_units(v.units, v.quantity, is_ultimate(r)),
                    "SF": sf_cell(r.safety_factor) if is_load else "",
                    "Frame": v.frame,
                    "Applied at": v.point,
                }
            )
    empty = {col for col in (rows[0] if rows else {})
             if all(not row[col] for row in rows)}
    return [{col: cell for col, cell in row.items() if col not in empty}
            for row in rows]


# --------------------------------------------------------------------------- #
# Governing-loads table (SELECT critical conditions, per component)
# --------------------------------------------------------------------------- #
def _display_loads(loads: List[LoadValue], system: UnitSystem) -> List[LoadValue]:
    """Display-only copy of a ``CriticalCondition.loads`` list converted to ``system``.

    ``CriticalCondition`` carries a bare ``List[LoadValue]`` (not a
    :class:`ConditionResult`), so it is wrapped/unwrapped around
    :func:`~sloads.units.convert_results` rather than mutating the condition itself.
    Imperial is a no-op.
    """
    if system == UnitSystem.IMPERIAL:
        return loads
    wrapped = ConditionResult(title="", far_reference="", values=loads)
    return convert_results([wrapped], system)[0].values


def governing_loads_table(
    conditions: List[CriticalCondition],
    system: UnitSystem = UnitSystem.IMPERIAL,
) -> List[Dict[str, object]]:
    """Rows for one component's governing (SELECT critical) loads, rendered ULTIMATE.

    Each :class:`CriticalCondition`'s ``loads`` are converted to ``system`` display
    units, then every *load* quantity (force/moment/pressure) is scaled to ULTIMATE
    (= limit x **that condition's own** ``safety_factor``) and its column header
    carries the ``-ULT`` marker; dimensionless and speed quantities (n, CL, V) pass
    through unscaled and unmarked. One row per condition; a trailing ``SF`` column
    states the factor applied to *that row's* load cells. Because conditions carry
    different label sets, cells absent from a given condition render ``"—"``
    (values are formatted strings, so this stays clean).

    The factor is read per case, never assumed flat: SELECT stamps
    ``CriticalCondition.safety_factor`` (:class:`ConditionResult`'s contract, 14 CFR
    23.303 -> 1.5 by default, 1.0 for a case whose loads are already ultimate), and
    the export side scales the same way (``export.deck_format.case_sf``), so a report
    figure and its bulk-data card cannot state different factors for one case
    (review F-R1; M4-8 Layer 1 report-side slice). There is deliberately no
    caller-supplied override — the case is the single owner of its factor.

    Shared by the Results Review headline and the Flight Envelope Critical Loads tab
    so the two governing-loads tables cannot diverge (M2-4).
    """
    base_cols = ["ID", "LOAD", "Condition", "FAR", "V-n case"]
    load_cols: List[str] = []  # ordered union of the per-load column headers
    seen = set()
    partial: List[Dict[str, object]] = []
    table_ultimate = _table_ultimate(conditions)
    for c in conditions:
        sf = c.safety_factor
        ref = getattr(c, "case_ref", None)
        row: Dict[str, object] = {
            # Case identity beside the numbers (design note 17): the id is also
            # the deck's LABEL, and LOAD is the integer a deck uses for both
            # its SUBCASE and its load-set SID. These are per-component
            # conditions, so the number quoted is the component-family one --
            # the family whose decks note 56 D-56.2 deleted, so it is now an
            # identity the case index joins on rather than a number in a file
            # (the column's own future is #209's). The case index is where the
            # full definition lives.
            "ID": ref.case_id if ref else "—",
            "LOAD": (deck_load_id(ref.case_id) or NO_LOAD_ID) if ref else NO_LOAD_ID,
            "Condition": c.label,
            "FAR": stated_paragraph(c),
            "V-n case": _num(c.case) if c.case is not None else "—",
            "SF": sf_cell(sf),
        }
        for lv in _display_loads(c.loads, system):
            # LIMIT, with the factor stated in the ``SF`` cell above (note 49
            # OR-116). The header takes the table-wide basis (OR-118a), so a set
            # mixing an already-ultimate case with limit ones stays plain and
            # the distinction is read per row.
            u = _basis_units(lv.units, lv.quantity, table_ultimate)
            header = f"{lv.label} ({u})" if u else lv.label
            if header not in seen:
                seen.add(header)
                load_cols.append(header)
            row[header] = format_value(lv.value, lv.units)
        partial.append(row)

    return _union_rows(partial, base_cols, load_cols)


def _union_rows(partial: List[Dict[str, object]], base_cols: List[str],
                load_cols: List[str]) -> List[Dict[str, object]]:
    """Square per-condition dicts up over the union of quantity columns.

    The one-line-per-case core shared by :func:`governing_loads_table` and
    :func:`critical_rows` (#95, C210-27 -- M2-4's "cannot diverge" argument,
    kept structural): conditions carry different label sets, so every row gets
    every column, absent cells as ``"—"``, and the per-row ``SF`` closes the
    row.
    """
    rows: List[Dict[str, object]] = []
    for row in partial:
        full: Dict[str, object] = {col: row.get(col, "—") for col in base_cols}
        for col in load_cols:
            full[col] = row.get(col, "—")
        full["SF"] = row["SF"]
        rows.append(full)
    return rows


def critical_rows(results: List[ConditionResult]) -> List[Dict[str, object]]:
    """One row per critical condition -- SELECT's summary shape (#95, C210-27).

    The owner directive ("the SELECT table should be one line per case") for
    the channels that hold :class:`ConditionResult`\\ s rather than
    :class:`CriticalCondition`\\ s -- the module CSV and the oracle results
    page. Same semantics as :func:`governing_loads_table` through the same
    helpers (:func:`_basis_units` / ``deck_load_id`` / :func:`_union_rows`):
    every *load* cell is the calc's own LIMIT value with **that row's own**
    ``safety_factor`` stated in the trailing ``SF`` column (note 49 OR-116);
    dimensionless and speed quantities pass through. Values are rendered in whatever
    units the results already carry -- convert first, as every rows caller
    does. The stacked one-row-per-quantity shape this replaces put SELECT's 27
    conditions on ~150 rows with the per-case SF invisible wherever a wing
    case's quantities were all non-loads.
    """
    base_cols = ["ID", "LOAD", "Component", "Condition", "FAR", "CG case", "Run"]
    load_cols: List[str] = []
    seen = set()
    partial: List[Dict[str, object]] = []
    for r in results:
        ref = r.case_ref
        row: Dict[str, object] = {
            "ID": ref.case_id if ref else "—",
            "LOAD": (deck_load_id(ref.case_id) or NO_LOAD_ID) if ref else NO_LOAD_ID,
            "Component": ref.component if ref else "—",
            "Condition": r.title,
            "FAR": stated_paragraph(r),
            # The run key's other two names (design note 63 D-63.11; #292):
            # with Altitude among the quantities they name the balanced point
            # the row was taken from, which is what tells a slot delivered at
            # its net-governing run apart from the same slot's air pick.
            "CG case": (ref.cg or "—") if ref else "—",
            "Run": (ref.run or "—") if ref else "—",
            "SF": sf_cell(r.safety_factor),
        }
        for lv in r.values:
            u = _basis_units(lv.units, lv.quantity, is_ultimate(r))
            header = f"{lv.label} ({u})" if u else lv.label
            if header not in seen:
                seen.add(header)
                load_cols.append(header)
            row[header] = format_value(lv.value, lv.units)
        partial.append(row)
    return _union_rows(partial, base_cols, load_cols)


#: Weight/station pair-folding key suffixes (:func:`weight_station_rows`).
#: ``_waterline`` joined at design note 45: WTENV's envelope vertices carry the
#: ``ZBAR`` column the original prints, and a vertex is one point whether it
#: states two coordinates or three.
_PAIR_SUFFIXES = ("_weight", "_station", "_waterline", "_point")


def _pair_stem(key: str) -> str:
    """The shared stem of a ``*_weight`` / ``*_station`` key pair.

    Not a bounded search (test_convergence's #33 class): every pass strips
    what it finds and the loop ends when a pass strips nothing.
    """
    stripped = True
    while stripped:
        stripped = False
        for suffix in _PAIR_SUFFIXES:
            if key.endswith(suffix):
                key = key[: -len(suffix)]
                stripped = True
    return key


def _pair_label(label: str) -> str:
    """The folded row's name: the value label minus its weight/station word."""
    words = label.split()
    if words and words[-1].lower() in ("weight", "station", "waterline"):
        words = words[:-1]
    if words and words[-1].lower() == "point":
        words = words[:-1]
    return " ".join(words) or label


def weight_station_rows(results: List[ConditionResult]) -> List[Dict[str, object]]:
    """WTENV's summary shape: one row per (weight, station) point (#95, C210-8).

    The owner's Weight & Mass extension: the loading envelope as (weight,
    station) rows rather than "Point N weight" / "Point N station" stacked
    values, the CG-limit block as corner x (station, weight), and every paired
    "X weight / X station" folded into one row per point. Pairing is by the
    machine ``LoadValue.key`` (M4-9 -- labels are display text and free to
    reword): keys reduce to a stem by stripping ``_weight`` / ``_station`` /
    ``_point`` suffixes, and a stem holding both a weight and a station folds.
    An unpaired value (a ballast "none" marker) keeps its full label and
    leaves the other cell ``"—"``. Everything here is mass/geometry -- no load
    quantity, no SF column (M4-8: the factor is stated where it is applied).
    Units come from the values themselves, so a converted result set renders
    its own system's headers.
    """
    weight_units = next((v.units for r in results for v in r.values
                         if v.quantity == "mass"), "lb")
    station_units = next((v.units for r in results for v in r.values
                          if v.quantity != "mass"), "in")
    weight_col = f"Weight ({weight_units})"
    station_col = f"Station ({station_units})"
    waterline_col = f"Waterline ({station_units})"
    # The waterline column appears only when something in this result set has
    # one (note 45): WTENV's envelope vertices do, its summary and CG-limit
    # blocks do not, and a result set with no waterline anywhere -- an isolated
    # ballast marker, say -- keeps the two-column shape it has always had.
    has_waterline = any((v.key or "").endswith("_waterline")
                        for r in results for v in r.values)
    rows: List[Dict[str, object]] = []
    for r in results:
        by_stem: Dict[str, Dict[str, object]] = {}
        for v in r.values:
            stem = _pair_stem(v.key or v.label)
            row = by_stem.get(stem)
            if row is None:
                row = by_stem[stem] = {
                    "Condition": r.title, "FAR": stated_paragraph(r),
                    "Point": _pair_label(v.label),
                    weight_col: "—", station_col: "—",
                }
                if has_waterline:
                    row[waterline_col] = "—"
                rows.append(row)
            # Routed by key, not by ``quantity``: a waterline and a station are
            # both lengths and both carry an empty quantity, so the dimension
            # hint cannot tell them apart.
            if (v.key or "").endswith("_waterline"):
                column = waterline_col
            elif v.quantity == "mass":
                column = weight_col
            else:
                column = station_col
            row[column] = format_value(v.value, v.units)
            if v.quantity == "mass":
                # The weight label names the point; a station-first pair
                # (the CG-limit block lists stations before weights) still
                # ends up named by its weight value's label.
                row["Point"] = _pair_label(v.label)
    return rows


#: Module-specific summary shapes (#95, C210-8/27): ``{module: rows builder}``.
#: :func:`summary_rows` is the **one dispatch** both the on-screen table and
#: the module CSV render through -- re-shaping one channel alone would print
#: the same data two ways, which is exactly what the owner's CSV ruling
#: (2026-08-26) forbids. Guarded in ``tests/test_summary_shapes.py``.
SUMMARY_SHAPES: Dict[str, Callable[[List[ConditionResult]], List[Dict[str, object]]]] = {
    "select": critical_rows,
    "weight_envelope": weight_station_rows,
}

#: For a one-line-per-case shape, the column the on-screen renderer may group
#: the rows by (one sub-table per component, M2-4's Results Review layout);
#: the CSV keeps the rows flat under the same columns.
SUMMARY_GROUP_BY: Dict[str, str] = {"select": "Component"}


def summary_rows(module: str, results: List[ConditionResult]) -> List[Dict[str, object]]:
    """The one summary-table shape for a module's conditions (#95, C210-8/27).

    Load-case data renders through :func:`load_cases_to_rows` unchanged; a
    module with a registered :data:`SUMMARY_SHAPES` entry gets its data-shaped
    table; everything else gets the pruned :func:`results_to_rows` floor.
    Convert the conditions to the deliverable system first -- every shape here
    renders the units the values carry.
    """
    if has_load_case_data(results):
        return load_cases_to_rows(results)
    shaper = SUMMARY_SHAPES.get(module)
    if shaper is not None:
        return shaper(results)
    return [dict(row) for row in results_to_rows(results)]


# --------------------------------------------------------------------------- #
# Load-case table (one row per structural load case)
# --------------------------------------------------------------------------- #
# The flat load-case schema is assembled by ``LoadValue.key`` (M4-9). It used to
# match on the display label, so rewording a label silently blanked the column:
# the lookup returned ``None``, ``_val`` turned that into ``""`` and the renderer
# wrote an empty cell with no error anywhere. Keys are the calc's machine
# identity for a quantity and live in :mod:`sloads.load_keys`.
# Whether a condition fans out into gyroscopic sign combinations is asked of
# its **keys** (:func:`_has_gyro_subcases`), never of its reference: 25.371
# packs the same sub-cases under another reference (note 44 §20), and since
# design note 66 a balanced engine-mount case cites 23.371(b) with no engine
# keys at all -- the last reference match flipped the balance table's schema.


def _has_gyro_subcases(r: ConditionResult) -> bool:
    """Whether this condition packs sign-combination sub-cases in its keys."""
    return any(parse_gyro_key(v.key) is not None for v in r.values)


def has_load_case_data(results: List[ConditionResult]) -> bool:
    """True if these results carry structural load-case data (forces/moments at a
    point), i.e. the ``load_cases_to_rows`` schema applies.

    Mass-properties and other property-table modules emit none of those keys, so
    this returns False for them and callers fall back to the generic table.
    """
    for r in results:
        # Decided from the keys alone: a balanced engine-mount case cites
        # 23.371(b) too (design note 66) and carries no engine load keys, and
        # a reference match flipped the whole balance table's schema.
        if _has_gyro_subcases(r):
            return True
        for v in r.values:
            if v.key in LOAD_CASE_KEYS:
                return True
    return False


def _find(values: List[LoadValue], key: str) -> Optional[LoadValue]:
    for v in values:
        if v.key == key:
            return v
    return None


def _find_any(values: List[LoadValue], keys) -> Optional[LoadValue]:
    for key in keys:
        v = _find(values, key)
        if v is not None:
            return v
    return None


def _detect_unit(results, keys) -> str:
    for r in results:
        for v in r.values:
            if v.key in keys and v.units:
                return v.units
    return ""


#: The system an SI result set is recognised by: its force unit. A set with no
#: moment and no location has nothing else to go on, and guessing Imperial is
#: how ``(in)`` and ``(ft-lb)`` reached an SI file (note 44 §21). Kept as one
#: predicate so the length and the moment fallbacks cannot disagree about which
#: system they are in (rule 4 -- the defect class, not the two instances).
def _is_si(force_units: str) -> bool:
    return force_units in ("N", "kN")


def _detect_moment_unit(results, force_units: str = "") -> str:
    """The moment unit of a result set, from the set's own values.

    ``force_units`` is the fallback's system, and it matters: a set that carries
    forces and **no moment at all** used to fall back to the Imperial ``ft-lb``
    whatever system it was rendered in, so an SI table could head a column in
    ft-lb. Nothing exercised it while every result set carrying a case index also
    carried a moment; the one-engine-out set does not -- its loads are a side
    force and nothing else -- which is how a system-blind default came to print
    an Imperial unit into an SI file (note 44 §21).
    """
    for r in results:
        for v in r.values:
            if v.units in ("ft-lb", "N·m"):
                return v.units
    return "N·m" if _is_si(force_units) else "ft-lb"


def _result_location(r: ConditionResult) -> Optional[tuple]:
    locs = [_find(r.values, k) for k in LOC_KEYS]
    if all(locs):
        return tuple(v.value for v in locs if v is not None)
    return None


def _running_locations(results: Sequence[ConditionResult]) -> List[tuple]:
    """Each condition's point of application, one per condition, in order.

    The identity: a condition states its own point or it has none, and nothing
    is filled in from a neighbour. Every engine condition states one (#210,
    ``modules.engine._applied_at``); a producer whose case has no single point
    -- the one-engine-out fin conditions, the rudder cases -- is carried as a
    blank point, which the index prints as blank. This used to fill a pointless
    condition from the condition it followed (note 44 OR-193, when two of the
    six FAR 23 engine conditions and the FAR 25 gyroscopic case stated none)
    and before that from the first point in the whole set, mirroring a twin's
    right engine onto its left butt line. The producer owns the point now.
    """
    return [_result_location(r) or (None, None, None) for r in results]


def _val(loadvalue: Optional[LoadValue]):
    return loadvalue.value if loadvalue is not None else ""


def _gyro_subcase_id(r: ConditionResult, num: int) -> str:
    """The id of one gyro sign combination: the condition's own calc-minted
    ``EM-`` id. Since design note 66 (Q7, #286) ``engine.run`` delivers each
    combination as its own condition with its own id (``engine.split_gyro``),
    so there is nothing to derive; the ``a``-``d`` suffix this used to mint
    retired with it. ``num`` is kept for the caller's loop."""
    del num
    return r.case_ref.case_id if r.case_ref is not None else ""


#: The gyro sub-case *description* is the only thing still read off the label —
#: deliberately, because it is display text ("Case 1 (+Myy, +Mzz)"). Which rows
#: exist, and which component each value is, come from the key (M4-9); this regex
#: only strips the trailing ": Myy"/": Mzz" component tag off the label so the
#: same descriptive prefix is not repeated twice in the row. A relabel now
#: degrades the wording of one cell instead of dropping the row.
_GYRO_LABEL_TAIL = re.compile(r":\s*(?:Myy|Mzz)\s*$")


def _gyro_subcases(r: ConditionResult):
    """Yield (description, Myy, Mzz, thrust, vertical, case_id) for each gyro load
    case.

    The 2.5g vertical load and the gyro thrust are constant across all four
    sign combinations; only the gyroscopic moments vary.
    """
    thrust = _val(_find(r.values, FX_THRUST))
    # 23.371(b) states its vertical at the fixed 2.5 g, 25.371 at the A2 load
    # factor under its own key -- read both (note 66 D-66.8: 25.371's vertical
    # printed 0 on every sub-case until #286).
    vertical = _val(_find_any(r.values, (FZ_VERTICAL_2_5G, FZ_VERTICAL_A2)))
    cases: Dict[int, Dict[str, object]] = {}
    for v in r.values:
        parsed = parse_gyro_key(v.key)
        if parsed is None:
            continue
        num, comp = parsed
        case = cases.setdefault(num, {"desc": _GYRO_LABEL_TAIL.sub("", v.label)})
        case[comp] = v.value
    for num in sorted(cases):
        c = cases[num]
        # A split condition (engine.split_gyro) already names its combination.
        desc = r.title if str(c["desc"]) in r.title else f"{r.title} — {c['desc']}"
        yield desc, c.get("myy", ""), c.get("mzz", ""), thrust, vertical, _gyro_subcase_id(r, num)


class PointLoadRecord(NamedTuple):
    """One condition's load as six components at one point (note 44 OR-186).

    The shape the load-case index has always spoken -- a force triple and a
    moment triple at a single location -- named once so that the index and the
    engine's own applied-load file are two views of one extraction rather than
    two extractions that agree today. A component the condition does not carry is
    ``0.0``, not blank: this record is consumed by a file whose columns are the
    whole vector, and a reader may not be left to decide whether an absent
    component is a zero or an omission.
    """

    case_id: str
    far_reference: str
    description: str
    label: str
    x: float
    y: float
    z: float
    fx: float
    fy: float
    fz: float
    mx: float
    my: float
    mz: float
    safety_factor: Optional[float]
    #: The condition's load type (``safety_factors.load_type_of``), which owns
    #: its LIMIT or ULTIMATE class (#516); empty where it states no factor.
    load_type: str = ""


def _load_type(result) -> str:
    """A condition's load type for a record built from it: empty where it states
    no factor (a non-load condition), else the owner's answer, which refuses a
    load that names none."""
    return "" if result.safety_factor is None else load_type_of(result)


def _f(value) -> float:
    """A load cell as a number; a component the condition does not carry is zero."""
    return 0.0 if value == "" or value is None else float(value)


def _gyro_lb_in(r: ConditionResult, case: int, component: str) -> float:
    """One gyroscopic sub-case moment component, as raw ``lb-in``.

    Read from the value rather than from :func:`_gyro_subcases`' tuple, because
    the tuple carries the number and not the unit, and this record is unit-fixed.
    The key is minted by the one owner (:func:`sloads.load_keys.gyro_key`).
    A combination the condition does not hold raises: a missing couple read as
    zero put ``My = Mz = 0`` on three of every four gyroscopic rows (#504).
    """
    found = _find(r.values, gyro_key(case, component))
    if found is None:
        raise ValueError(
            f"point_load_records: {r.title!r} holds no {gyro_key(case, component)!r}; "
            "a gyroscopic sign combination without its couple is not a load")
    return _moment_lb_in(found)


def _plain(value: float) -> float:
    """``value`` with a negative zero made a zero: a rotation about the forward
    axis turns an absent component into ``-0.0``, which a file would print."""
    return float(value) + 0.0


def _gyro_numbers(r: ConditionResult) -> List[int]:
    """The sign combinations ``r`` holds, by the number in their keys.

    A condition split by ``engine.split_gyro`` holds one, under its own number
    (2 for the second combination), so the number is read and never counted."""
    return sorted({parsed[0] for parsed in (parse_gyro_key(v.key) for v in r.values)
                   if parsed is not None})


def _moment_lb_in(v: Optional[LoadValue]) -> float:
    """A moment ``LoadValue`` as raw ``lb-in``, read off the value's own units.

    The engine module states its torques in **ft-lb** -- which is what the
    load-case index heads its column with, and correctly, because that is the
    unit the value carries. An applied-load record is raw ``lb-in`` throughout
    (:class:`~sloads.report.applied.AppliedLoad`), so the conversion happens
    here, once, against the unit the producer wrote rather than against an
    assumption about which producer it was. A moment in neither unit raises: a
    silent pass-through would put a number twelve times too small on a card.
    """
    if v is None:
        return 0.0
    if v.units in ("lb-in", ""):
        return float(v.value)
    if v.units == "ft-lb":
        return float(v.value) * IN_PER_FT
    raise ValueError(
        f"point_load_records: {v.key!r} is a moment in {v.units!r}; the applied "
        "record is raw lb-in and knows how to convert ft-lb only")


def point_load_records(results: Sequence[ConditionResult],
                       axes: Sequence[Tuple[float, float, float]],
                       ) -> List[PointLoadRecord]:
    """Every engine condition of ``results`` as what the engine applies to the
    airframe: six components in airplane axes at one point, ``lb`` and ``lb-in``.

    ``axes`` is each condition's thrust axis. The module publishes scalars about
    that line (a positive-down vertical, a thrust, a torque printed in the mount
    reaction's sense); :func:`sloads.export.coordinates.engine_applied_load` is
    the one owner that turns them into airplane-axis components, and the deck
    and the report's table already ask it. This record asks it too, so the
    applied-load file states the same load as the card (#505). The load-case
    index keeps the module's scalars under its own headings.

    Every condition states its own point (#210), read through
    :func:`_running_locations` -- the same owner the load-case index uses, so
    the two files state one point per case. A point whose coordinate is blank
    is skipped: a point load with no point is not a load (design note 39).
    """
    from ..export.coordinates import engine_applied_load

    if len(axes) != len(results):
        raise ValueError(
            f"point_load_records: {len(results)} conditions and {len(axes)} thrust "
            "axes; each condition is resolved about its own engine's line")
    out: List[PointLoadRecord] = []
    for r, loc, axis in zip(results, _running_locations(results), axes):
        if any(v is None for v in loc):
            continue
        x, y, z = (_f(v) for v in loc)
        thrust = _f(_val(_find(r.values, FX_THRUST)))
        if _has_gyro_subcases(r):
            for num, (desc, my, mz, fx, fz, gyro_id) in zip(
                    _gyro_numbers(r), _gyro_subcases(r)):
                del my, mz, fx      # read through _gyro_lb_in, for the units
                force, moment = engine_applied_load(
                    axis, thrust=thrust, vertical_down=_f(fz),
                    myy=_gyro_lb_in(r, num, "myy"), mzz=_gyro_lb_in(r, num, "mzz"))
                out.append(PointLoadRecord(
                    case_id=gyro_id, far_reference=stated_paragraph(r),
                    description=r.title, label=desc, x=x, y=y, z=z,
                    fx=_plain(force[0]), fy=_plain(force[1]), fz=_plain(force[2]),
                    mx=_plain(moment[0]), my=_plain(moment[1]), mz=_plain(moment[2]),
                    safety_factor=r.safety_factor, load_type=_load_type(r)))
            continue
        force, moment = engine_applied_load(
            axis, thrust=thrust,
            torque=_moment_lb_in(_find(r.values, MX_MOUNT_TORQUE)),
            vertical_down=_f(_val(_find_any(r.values, VERTICAL_KEYS))),
            side=_f(_val(_find(r.values, FY_SIDE))))
        out.append(PointLoadRecord(
            case_id=r.case_ref.case_id if r.case_ref else "",
            far_reference=stated_paragraph(r), description=r.title, label=r.title,
            x=x, y=y, z=z,
            fx=_plain(force[0]), fy=_plain(force[1]), fz=_plain(force[2]),
            mx=_plain(moment[0]), my=_plain(moment[1]), mz=_plain(moment[2]),
            safety_factor=r.safety_factor, load_type=_load_type(r)))
    return out


def load_cases_to_rows(results: List[ConditionResult]) -> List[Dict[str, object]]:
    """One row per structural load case: ID, description, location, applied loads.

    Each row carries the load components an engine mount must react -- vertical,
    side and thrust forces plus the engine-mount (roll), pitch (Myy) and yaw
    (Mzz) moments -- at the combined engine+prop CG. Blank cells mean a component
    does not apply to that case. The gyroscopic condition (FAR 23.371(b)) expands
    into its four sign-combination cases. Units follow whatever the results carry
    (Imperial or SI), shown in the column headers.

    Forces and moments are the calc's own LIMIT values with the per-case factor
    in the ``SF`` column (note 49 OR-116); the ``-ULT`` marker survives in the
    units string only where every case in the table is already ultimate
    (OR-118a). Locations are geometry (plain units).
    """
    force_u = _detect_unit(results, set(VERTICAL_KEYS) | {FY_SIDE, FX_THRUST}) or "lb"
    len_u = (_detect_unit(results, set(LOC_KEYS))
             or ("mm" if _is_si(force_u) else "in"))
    mom_u = (_detect_unit(results, {MX_MOUNT_TORQUE})
             or _detect_moment_unit(results, force_u))
    table_ultimate = _table_ultimate(results)
    force_ult = _basis_units(force_u, "", table_ultimate)
    mom_ult = _basis_units(mom_u, "", table_ultimate)
    locations = _running_locations(results)

    c_id = f"Loc X ({len_u})", f"Loc Y ({len_u})", f"Loc Z ({len_u})"
    c_vert = f"Vertical load ({force_ult})"
    c_side = f"Side load ({force_ult})"
    c_thr = f"Thrust ({force_ult})"
    c_roll = f"Engine mount torque ({mom_ult})"
    c_pitch = f"Pitch moment Myy ({mom_ult})"
    c_yaw = f"Yaw moment Mzz ({mom_ult})"

    def row(idx, far, desc, loc, sf, *, fz="", fy="", fx="", mx="", my="", mz="",
            case_id="", case_ref=None):
        x, y, z = loc
        # The structured id (case_ref.case_id or a gyro sub-case id) is used when
        # present; LC{idx} is only a fallback for results with no case_ref yet
        # (see docs/30_future/00_backlog.md Step D1) so nothing renders blank.
        return {
            "ID": case_id or f"LC{idx}",
            "FAR": far,
            "Case description": desc,
            "Component": case_ref.component if case_ref else "",
            "Condition": case_ref.condition if case_ref else "",
            "CG": case_ref.cg if case_ref else "",
            "Speed (kt)": _num(case_ref.speed_kt, "kt(EAS)") if case_ref and case_ref.speed_kt is not None else "",
            "Altitude (ft)": _num(case_ref.altitude_ft, "ft") if case_ref and case_ref.altitude_ft is not None else "",
            "SF": sf_cell(sf),
            c_id[0]: _num(x, len_u),
            c_id[1]: _num(y, len_u),
            c_id[2]: _num(z, len_u),
            c_vert: _num(fz, force_u),
            c_side: _num(fy, force_u),
            c_thr: _num(fx, force_u),
            c_roll: _num(mx, mom_u),
            c_pitch: _num(my, mom_u),
            c_yaw: _num(mz, mom_u),
        }

    rows: List[Dict[str, object]] = []
    idx = 0
    for r, loc in zip(results, locations):
        sf = r.safety_factor
        if _has_gyro_subcases(r):
            for desc, my, mz, fx, fz, gyro_id in _gyro_subcases(r):
                idx += 1
                rows.append(row(idx, stated_paragraph(r), desc, loc, sf, fz=fz, fx=fx, my=my, mz=mz,
                                case_id=gyro_id, case_ref=r.case_ref))
        else:
            idx += 1
            case_id = r.case_ref.case_id if r.case_ref else ""
            rows.append(
                row(
                    idx,
                    stated_paragraph(r),
                    r.title,
                    loc,
                    sf,
                    fz=_val(_find_any(r.values, VERTICAL_KEYS)),
                    fy=_val(_find(r.values, FY_SIDE)),
                    mx=_val(_find(r.values, MX_MOUNT_TORQUE)),
                    case_id=case_id,
                    case_ref=r.case_ref,
                )
            )
    return rows


def _num(value, units: str = "") -> str:
    """Format a numeric cell at ``units``'s precision; blank for missing components."""
    if value == "" or value is None:
        return ""
    return format_value(value, units)


def module_text_report(title: str, results: List[ConditionResult]) -> str:
    """A clean fixed-width text report for any module's results.

    Module-agnostic (no engine-specific header), so the CLI can print results for
    modules whose inputs are not the engine slice. One basis (note 49 OR-116):
    the values are the calc's own and each case's factor is stated beside it.
    """
    lines: List[str] = [title.upper(), "=" * 60]
    lines.append(_basis_header())
    lines.append("")
    for r in results:
        lines.append(f"{r.title}")
        lines.append(f"  FAR {stated_paragraph(r)}   "
                     f"{_basis_banner(r)}")
        for v in r.values:
            unit_str = _basis_units(v.units, v.quantity, is_ultimate(r))
            unit = f" {unit_str}" if unit_str else ""
            lines.append(f"    {v.label:<38}{format_value(v.value, v.units)}{unit}")
        if r.note:
            lines.append(f"    NOTE: {r.note}")
        lines.append("")
    return "\n".join(lines)


def text_report(
    inp: EngineInput, results: List[ConditionResult], unit_system: str = "",
) -> str:
    """A clean, fixed-width text report (replaces the BASIC printout).

    ``results`` are rendered with whatever units their values carry, so pass
    already-converted results when reporting in SI. ``unit_system`` is an
    optional label ("Imperial"/"SI") shown in the header.
    """
    lines: List[str] = []
    lines.append("ENGINE MOUNT LOADS")
    lines.append("=" * 60)
    if inp.engine_designation:
        lines.append(f"Engine: {inp.engine_designation}")
    if inp.prop_designation:
        lines.append(f"Prop:   {inp.prop_designation}")
    lines.append(f"Type:   {'Turboprop' if inp.is_turboprop else 'Reciprocating'}")
    if unit_system:
        lines.append(f"Units:  {unit_system}")
    lines.append(_basis_header())
    lines.append("")

    for r in results:
        lines.append(f"{r.title}")
        lines.append(f"  FAR {stated_paragraph(r)}   "
                     f"{_basis_banner(r)}")
        for v in r.values:
            unit_str = _basis_units(v.units, v.quantity, is_ultimate(r))
            unit = f" {unit_str}" if unit_str else ""
            lines.append(f"    {v.label:<38}{format_value(v.value, v.units)}{unit}")
        if r.note:
            lines.append(f"    NOTE: {r.note}")
        lines.append("")

    return "\n".join(lines)

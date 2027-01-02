"""The deliverable tables that are not decks: the case index, the governing
safety-factor table, the gear report, and the export-scope filter they share.

**Why they live in `report/` (note 56 D-56.1).** They were written in
`export/sbeam_bridge.py` because that is where the first consumer happened to
be, and they stayed there through five milestones. None of them emits bulk data
or knows what a GRID is: the case index maps an ID to the condition that defines
it, the safety-factor table is a view of :mod:`sloads.safety_factors`' governing
rows, and the gear report is a per-leg load table. They are *documents*, and
`report/` is where documents are assembled -- which is why
:mod:`sloads.report.content` and the oracle sections were already reaching back
across the package to import them.

The move is a relocation and nothing else: every row, column, header and byte is
what it was, and the frozen Imperial digest is the proof. What changes is that
deleting the per-component solver decks (D-56.2) can no longer take these with
it.

Units: the tables that carry loads resolve the **solver** channel through
:func:`sloads.export.deck_format.solver_units`, the one owner of that choice,
and coordinates convert through :mod:`sloads.export.coordinates` -- so a table
and the deck beside it cannot state different units for one load.
"""

from __future__ import annotations

import io as _io
from typing import Dict, List, Optional, Sequence

from .. import csv_text
from ..case_ids import ASSEMBLED_DECK, COMPONENT_DECK, deck_load_id, stated_paragraph
from ..export.coordinates import to_force, to_grid, to_moment
from ..export.deck_format import fmt, load_label, sf_str, solver_units
from ..gear_loads import (
    LEG_WEIGHT_UNSET_NOTE,
    NO_AIRPLANE_INERTIA_NOTE,
    UNSPRUNG_NOTE,
    case_wheels,
    gear_case_loads,
)
from ..models import Project
from ..units import DeliverableUnits, UnitSystem
from .render import format_value, sf_cell


# --------------------------------------------------------------------------- #
# Export-scope filter (Step D8.3): the Export page's "full set vs governing
# set" toggle, applied to any case-carrying result list whose ``case_ref``
# genuinely traces back to ``envelope.critical`` (fuselage/htail/vtail -- see
# the caller's own scoping note; wing/control-surface results are never passed
# through this since their case ids don't overlap ``envelope.critical``'s).
# --------------------------------------------------------------------------- #
def filter_by_selected_case_ids(results: Sequence, selected_ids) -> List:
    """``results`` filtered to items whose ``case_ref.case_id`` is in
    ``selected_ids``; a result with no ``case_ref`` is kept (defensive -- never
    silently drop an un-tagged case). ``selected_ids is None`` means "no
    filter", returning ``results`` unchanged."""
    if selected_ids is None:
        return list(results)
    ids = set(selected_ids)
    return [r for r in results if not r.case_ref or r.case_ref.case_id in ids]


# --------------------------------------------------------------------------- #
# Case-index table (ID -> component, condition, CG, speed, altitude, FAR)
# --------------------------------------------------------------------------- #
#: The index's deck-number column per deck family. **Two** columns, not one
#: (design note 17, user decision 2026-08-13): one case can hold a number in
#: both -- ``W-05`` is ``105`` in the wing component family and ``5105`` in the
#: assembled full-span one -- so a single unqualified column would be silently
#: wrong for whichever family it was not quoting. Each header keeps the word
#: ``SUBCASE`` a consumer greps for beside the ``LOAD`` the card set is selected
#: by; they are one integer in the deck (``LOAD = 103`` inside ``SUBCASE 103``).
#:
#: **Both headers now outlive their decks.** Note 56 D-56.2 deleted the
#: per-component decks and D-56.8 unshipped the assembled one, so neither number
#: is greppable in a file the bundle carries: they are case identities the index
#: joins on, and the only deck a consumer holds is the LRA model, whose SUBCASEs
#: are minted from the assembled column. Renaming or collapsing the columns is
#: **#209's** decision, not this sweep's -- it moves a shipped CSV header and
#: three owners' text together -- so the headers are left as they are and stated
#: here rather than left to be inferred.
LOAD_ID_COLUMN = {
    COMPONENT_DECK: "LOAD/SUBCASE (component)",
    ASSEMBLED_DECK: "LOAD/SUBCASE (assembled)",
}


#: The case index column that holds a case's V-n case number: the key of its row
#: in ``vn_conditions.csv`` (design note 92, ruled at build). One owner, because
#: the V-n file's own column is named by it.
VN_CASE_COLUMN = "V-n case"


def vn_case_numbers(vn: Sequence) -> Dict[tuple, int]:
    """Each balanced point's case number by its run key -- condition,
    configuration, CG case, altitude -- which is what a ``CaseRef`` carries
    (D-63.11). Two points on one key are refused: the key would name neither."""
    out: Dict[tuple, int] = {}
    for p in vn:
        key = (p.condition, p.config, p.cg, p.altitude_ft)
        if key in out:
            raise ValueError(
                f"V-n cases {out[key]} and {p.case} are both '{p.condition}', "
                f"{p.config}, {p.cg}, {p.altitude_ft:g} ft: a case id traced to "  # note 65 exempt: an identifier
                "that run would name two rows")
        out[key] = p.case
    return out


def case_index_rows_from(*groups: Sequence, assembled: Sequence = (),
                         vn: Sequence = ()) -> List[dict]:
    """One row per distinct ``case_id`` across any number of case-carrying object
    groups (anything with a ``.case_ref`` -- ``WingLoadResult``, ``BodyLoadResult``,
    ``TailChordResult``, ``ControlSurfaceLoadResult``, ``CriticalCondition``,
    engine ``ConditionResult``, LANDLOAD ``GearReactionCase``, ...). Rows are
    emitted in first-seen order across the groups, in the order given; a
    ``case_id`` seen again (the same case appearing in multiple deliverables --
    e.g. a wing case in ``wing_air``, ``wing_inertia`` and ``wing_net``) is not
    repeated.

    **First-seen defines the row's flight condition**, so callers pass the
    **deck-exported load results before** SELECT's ``CriticalCondition``s (as
    :func:`case_index_rows` does, and as the report's case index and the Imperial
    baseline do). One ``case_id`` can be named at two conditions -- an entered
    ``WingLoadCase`` may restate the CL/V of a condition SELECT already picked
    (the ATR fixture's ``PHAA``: 170 kt entered against SELECT's 185.85 kt V-n
    point) -- and this table is what a consumer joins ``SUBCASE 103`` to, so the
    condition it states is the one **the cards under that id were computed at**
    (user decision 2026-08-13; the case-side half is
    ``wing_inertia.wing_case_ref``). SELECT's own governing-loads row keeps its
    V-n point, which is what *its* numbers were computed at.

    ``assembled`` is the assembled full-span model's own cases
    (``BalancedCaseResult``), passed separately because **which** column a row
    fills is a property of which family the case belongs to, not of its id: an
    id is quoted in a column only when it is actually in that family. A handed
    id (``W-05R``) therefore fills the assembled column alone; a symmetric case
    that both stands as a component view and assembles fills both, which is the
    point of carrying two columns (design note 17). See
    :data:`LOAD_ID_COLUMN` on why the headers still say "deck".

    ``vn`` is the V-n matrix the cases were taken from. With it each row states
    its **V-n case number**, the key of the run's row in ``vn_conditions.csv``
    (design note 92): the release id is looked up here, the run there. Blank on
    a case with no V-n point behind it (a ground or engine case). A case that
    names a run the matrix does not hold is refused by name.
    """
    by_id: dict = {}
    rows: List[dict] = []
    numbers = vn_case_numbers(vn)

    def vn_case(ref) -> object:
        if not numbers or not ref.run:
            return ""
        key = (ref.run, ref.config, ref.cg, ref.altitude_ft)
        if key not in numbers:
            raise ValueError(
                f"case {ref.case_id} names the run '{ref.run_key}', which is not "
                "a row of the V-n matrix: it cannot be traced to its conditions")
        return numbers[key]

    def add(item, family: str, hand: str = "") -> None:
        ref = item.case_ref
        if ref is None:
            return
        row = by_id.get(ref.case_id)
        if row is None:
            row = {
                "ID": ref.case_id,
                # The deck-side identity of the same case (M4-2 decision 10): the
                # index is where a consumer joins "SUBCASE 103" to its condition.
                LOAD_ID_COLUMN[COMPONENT_DECK]: "",
                LOAD_ID_COLUMN[ASSEMBLED_DECK]: "",
                "Component": ref.component,
                "Condition": ref.condition,
                # Table 2 of design note 90: the row of the load type table the
                # case reads its factor from. ``Run`` beside it is the flight
                # point a pick was taken at, itself a load type (D-90.7).
                "Load type": ref.load_type,
                # The run key beside the slot id (note 63 D-63.11): the V-n
                # point's manoeuvre label and configuration, which with CG and
                # altitude name the balanced point whatever its matrix position.
                VN_CASE_COLUMN: vn_case(ref),
                "Run": ref.run,
                "Config": ref.config,
                "CG": ref.cg,
                "Speed (kt)": format_value(ref.speed_kt, "kt(EAS)") if ref.speed_kt is not None else "",
                "Altitude (ft)": format_value(ref.altitude_ft, "ft") if ref.altitude_ft is not None else "",
                "FAR": ref.far_reference,
                # The factor the case states and nobody has applied (SL-1). The
                # index is the one table every case is in, so it is where a
                # reader finds a case's factor without opening its load file.
                "SF": sf_cell(item.safety_factor),
            }
            by_id[ref.case_id] = row
            rows.append(row)
        elif sf_cell(item.safety_factor) != row["SF"]:
            # One case, one factor (#496): two deliverables naming one case id
            # at different factors is the defect, and it is not for this table
            # to pick between them.
            raise ValueError(
                f"case {ref.case_id} states safety factor {row['SF']} in one "
                f"deliverable and {sf_cell(item.safety_factor)} in another "
                f"({type(item).__name__}); a case has one factor")
        # A state the first-seen row left blank is the assembled case's, where
        # that one states it (#529 item 7: an engine case's own result names no
        # mass state; the deck assembles it at the V-n point's).
        if not row["CG"] and ref.cg:
            row["CG"] = ref.cg
        if not row["Speed (kt)"] and ref.speed_kt is not None:
            row["Speed (kt)"] = format_value(ref.speed_kt, "kt(EAS)")
        if not row["Altitude (ft)"] and ref.altitude_ft is not None:
            row["Altitude (ft)"] = format_value(ref.altitude_ft, "ft")
        column = LOAD_ID_COLUMN[family]
        if not row[column]:
            # The hand is read off the case, not off its id (G-8): the 23.485
            # side pair carries LANDLOAD's own unsuffixed ids, so parsing the id
            # would put both twins in the symmetric block and quote a SUBCASE the
            # assembled deck does not contain.
            row[column] = deck_load_id(ref.case_id, family, hand)

    # A component result has no hand: the per-component families are the
    # symmetric analysis views (CONVENTIONS §7.1), so the column takes the bare
    # id. Only the assembled ``BalancedCaseResult`` carries ``hand``, and it is
    # passed, not probed for (CH-2).
    for group in groups:
        for item in group:
            add(item, COMPONENT_DECK)
    for item in assembled:
        add(item, ASSEMBLED_DECK, hand=item.hand)
    return rows


def case_index_rows(project: Project, extra: Sequence = (),
                    assembled: Sequence = ()) -> List[dict]:
    """One row per distinct ``case_id`` across ``project``'s persisted result
    slices, plus any ``extra`` case-carrying objects (e.g. a run's engine
    ``ConditionResult``s or LANDLOAD ``GearReactionCase``s -- transient results
    not stored on ``Project``, so the caller passes them in when available).

    Rows are emitted in first-seen order: ``loads`` slices (wing_net -> body_net
    -> tail_chordwise -> control_surface), then ``envelope.critical`` (SELECT's
    own conditions -- since M4-2 a wing condition and the WINGINER/NETLOADS
    distribution derived from it share one ``case_id``, so the dedupe collapses
    them to a single row), then ``extra``, then ``assembled`` (the assembled
    full-span deck's own cases, which fill the assembled deck-number column --
    see :func:`case_index_rows_from`).
    """
    groups: List[Sequence] = []
    if project.loads is not None:
        groups += [project.loads.wing_net, project.loads.body_net,
                  project.loads.tail_chordwise, project.loads.control_surface]
    if project.envelope is not None and project.envelope.critical is not None:
        groups.append(project.envelope.critical.conditions)
    groups.append(extra)
    vn = project.envelope.vn if project.envelope is not None else ()
    return case_index_rows_from(*groups, assembled=assembled, vn=vn)


#: The run key (``Run``, ``Config`` with ``CG`` and ``Altitude``) sits beside
#: the slot id since design note 63 D-63.11: the id is the deliverable's
#: number, the run key the condition's name.
_CASE_INDEX_FIELDS = ["ID", LOAD_ID_COLUMN[COMPONENT_DECK],
                      LOAD_ID_COLUMN[ASSEMBLED_DECK], "Component", "Condition",
                      "Load type", VN_CASE_COLUMN, "Run", "Config", "CG", "Speed (kt)",
                      "Altitude (ft)", "FAR", "SF"]


def _rows_to_csv(rows: List[dict], header_comment: str = "") -> str:
    buf = _io.StringIO()
    writer = csv_text.dict_writer(buf, _CASE_INDEX_FIELDS)
    writer.writeheader()
    writer.writerows(rows)
    return header_comment + buf.getvalue()


#: The name the case index ships under, inside the issue package's ``data/``.
#: One owner: the package writes it (``package_data``) and the six applied
#: files point their ``Case ID`` column at it (``applied._APPLIED_CSV_IDENTITY``).
#: Until the 0.8.4 closure review the applied headers named
#: ``<project>_case_index.csv`` -- the retired export bundle's spelling, which no
#: production path wrote after #270 -- the #245 defect class a second time.
CASE_INDEX_FILENAME = "case_index.csv"


def case_index_csv(project: Project, extra: Sequence = (), header_comment: str = "",
                   assembled: Sequence = ()) -> str:
    """The case-index table (ID -> full definition) as CSV text, from ``project``'s
    persisted result slices."""
    return _rows_to_csv(case_index_rows(project, extra=extra, assembled=assembled),
                        header_comment)


def case_index_csv_from(*groups: Sequence, header_comment: str = "",
                        assembled: Sequence = (), vn: Sequence = ()) -> str:
    """The case-index table as CSV text, from explicit case-carrying object groups
    (for a caller -- e.g. the Export page -- that recomputes results live rather
    than reading them off ``Project``)."""
    return _rows_to_csv(case_index_rows_from(*groups, assembled=assembled, vn=vn),
                        header_comment)


_SAFETY_FACTOR_FIELDS = ["Load type", "Component", "Part 23", "Part 25", "Group",
                         "Load class", "SF", "Derived SF", "Status", "Computed",
                         "Basis", "Source"]


def load_type_rows(project: Project) -> List[dict]:
    """Table 1 of design note 90 as rows: every load type, its paragraphs on
    each basis, and the factor this project states for it. The one row builder
    behind the companion CSV and the GUI's Load types page."""
    from .. import load_types
    from ..safety_factors import GoverningTable

    return [{"Load type": r.label, "Component": r.component,
             "Part 23": r.part23 or "N/A", "Part 25": r.part25,
             "Group": r.group,
             "Load class": r.load_class, "SF": format_value(r.factor),
             "Derived SF": format_value(r.derived_factor),
             "Status": r.status,
             "Computed": "yes" if r.computed else "no",
             "Basis": r.basis, "Source": load_types.get(r.key).source}
            for r in GoverningTable.for_project(project).rows]


def safety_factors_csv(project: Project, header_comment: str = "") -> str:
    """The governing safety-factor table as CSV text (M4-8 / decision G-11).

    The companion file for the report's governing-factors section: it travels in
    the bundle and the manifest, stamped like every other channel, so the factor
    behind an exported deck is legible without the report beside it. ``Derived SF``
    is the regulation's own value, kept next to ``SF`` precisely so an override is
    self-evident in the file rather than only in the prose."""
    buf = _io.StringIO()
    writer = csv_text.dict_writer(buf, _SAFETY_FACTOR_FIELDS)
    writer.writeheader()
    writer.writerows(load_type_rows(project))
    return header_comment + csv_text.note_block(SAFETY_FACTOR_COMPONENT_NOTE) + buf.getvalue()


#: What this file's Component column is, against the case index's (#529 item
#: 22). The owner's #499 ruling keeps a tab's load type under the component
#: ``tab``; a tab case's own component is the surface the tab is on.
SAFETY_FACTOR_COMPONENT_NOTE = (
    "COMPONENT: this file's Component is the load type's family (a tab's load "
    "types are 'tab'). A case's own component -- for a tab case, the surface "
    f"the tab is on -- is the Component column of {CASE_INDEX_FILENAME}.")


# The row keys -- the stable programmatic vocabulary ``gear_report_rows``
# returns and the tests read. The *file* header is built per unit set by
# ``_gear_report_headers`` so the CSV states its own units (R6-C2); keeping the
# keys bare is what lets a consumer of the rows not care which system a bundle
# was rendered in.
_GEAR_REPORT_FIELDS = [
    "ID", "Case", "Condition", "FAR", "Loading", "Design weight",
    "Leg", "Wheel", "Carrier",
    "Strut state", "Ground angle (deg)", "Stroke", "Stroke (%)",
    "Patch X", "Patch Y", "Patch Z",
    "Applied at", "Point X", "Point Y", "Point Z",
    "Ground-line V", "Ground-line D", "Ground-line S",
    "Datum Fx", "Datum Fy", "Datum Fz",
    "Ref point X", "Ref point Y", "Ref point Z",
    "Transfer Mx", "Transfer My", "Transfer Mz",
    "Leg weight", "Leg inertia Fz", "Net Fz above trunnion",
    "SF",
]


def _gear_report_headers(u: DeliverableUnits) -> List[str]:
    """The gear CSV's header row for unit set ``u`` (R6-C2).

    Every dimensional column carries its unit and, if it is a load, its ``-ULT``
    marker -- the same D-21 rule the span CSV follows, so this file states its
    own units instead of leaving them to the methods stamp. The weights
    (``Design weight``, ``Leg weight``) are inputs, not factored loads, so they
    carry the plain force unit; ``SF`` is the last column, exactly as on every
    sibling channel.
    """
    ln, fo = u.length.label, u.force.label
    fu, mu = load_label(fo), load_label(u.moment.label)
    labels = {
        "Design weight": f"Design weight ({fo})",
        "Stroke": f"Stroke ({ln})",
        "Patch X": f"Patch X ({ln})", "Patch Y": f"Patch Y ({ln})",
        "Patch Z": f"Patch Z ({ln})",
        "Point X": f"Point X ({ln})", "Point Y": f"Point Y ({ln})",
        "Point Z": f"Point Z ({ln})",
        "Ground-line V": f"Ground-line V ({fu})",
        "Ground-line D": f"Ground-line D ({fu})",
        "Ground-line S": f"Ground-line S ({fu})",
        "Datum Fx": f"Datum Fx ({fu})", "Datum Fy": f"Datum Fy ({fu})",
        "Datum Fz": f"Datum Fz ({fu})",
        "Ref point X": f"Ref point X ({ln})",
        "Ref point Y": f"Ref point Y ({ln})",
        "Ref point Z": f"Ref point Z ({ln})",
        "Transfer Mx": f"Transfer Mx ({mu})",
        "Transfer My": f"Transfer My ({mu})",
        "Transfer Mz": f"Transfer Mz ({mu})",
        "Leg weight": f"Leg weight ({fo})",
        "Leg inertia Fz": f"Leg inertia Fz ({fu})",
        "Net Fz above trunnion": f"Net Fz above trunnion ({fu})",
    }
    return [labels.get(f, f) for f in _GEAR_REPORT_FIELDS]


#: The ``Wheel`` column's word for each :attr:`AppliedWheel.side` (R6-C4).
_WHEEL_NAMES = {"R": "starboard", "L": "port", "C": "centreline"}


def gear_report_rows(project: Project, units: Optional[DeliverableUnits] = None,
                     safety_factor: Optional[float] = None) -> List[dict]:
    """The gear load report: one row per case per loaded wheel (decision G-12).

    **A free body, not a load list.** Each row states the reaction where LANDLOAD
    computes it -- the tyre contact patch, in the ground-line frame the manual
    prints and a gear engineer reads -- together with the strut state, ground
    angle and stroke it was computed at, and then the *same* reaction where the
    airframe receives it: the gear reference point, in airplane axes, with the
    lever-arm couple that carried it there. Both ends of the leg, so the two G-12
    artifacts are provably one load seen from two sides.

    **All 33 cases**, against the assembled deck's 24. The 23.499 supplementary
    nose-wheel family has no airplane equilibrium to assemble, but it is a
    gear-design case and this report is where it was always aimed -- the two
    artifacts carry different case sets by design, and each says so.

    ``Leg inertia Fz`` is the leg's own weight at the case's vertical ground-line
    load factor and is what closes the free body; ``Net Fz above trunnion`` is the
    reaction less that. Both are blank when no leg weight is entered (G-12a),
    which shows the free body **open** rather than closing it against a guess.
    See :data:`sloads.gear_loads.UNSPRUNG_NOTE` for the limit on what the inertia
    term means -- it is not a gear design load.

    Per the load-output contract, every row states its ``SF`` (R6-C2), and the
    ``Wheel`` column says which wheel the row describes (R6-C4): ``starboard``,
    ``port`` or ``centreline``. The wheels are those
    :func:`sloads.gear_loads.case_wheels` names -- the set the applied file and
    the deck apply -- so the port main wheel is a row of its own, with its own
    patch, point, force and couple: it is not the mirror on the 23.485 side
    family, and the 23.483 one-wheel family has none (#529 item 13).

    ``Applied at`` and ``Point X/Y/Z`` state the point the reaction is applied
    at (CONVENTIONS AP-1): the axle on the landing attitudes, the contact patch
    on the ground families. ``Transfer M`` is taken about that point, so it is
    ``(Point - Ref point) x Datum F`` exactly (#529 item 14).
    """
    from ..safety_factors import table_for

    u = units or solver_units(UnitSystem.IMPERIAL)
    table = table_for(project)
    rows: List[dict] = []
    cases = gear_case_loads(project)
    wheels_by_case = case_wheels(cases)
    for case in cases:
        sf = (safety_factor if safety_factor is not None
              else table.required_factor_for(case))
        by_leg = {leg.leg: leg for leg in case.legs}
        for wheel in wheels_by_case[case.case]:
            leg = by_leg[wheel.leg]
            px, py, pz = to_grid(*wheel.patch, u)
            qx, qy, qz = to_grid(*wheel.point, u)
            nx, ny, nz = to_grid(*wheel.node, u)
            # The side load is common to both frames (normal to the rotation),
            # so each wheel's ground-line S is its own airplane Fy: the port
            # wheel's is the 23.485 partner's, signed as the deck applies it.
            gv, gd, gs = to_force(leg.ground_line[0], leg.ground_line[1],
                                  wheel.force[1], u)
            fx, fy, fz = to_force(*wheel.force, u)
            mx, my, mz = to_moment(*wheel.couple, u)
            net = leg.net_of_inertia
            inertia = ("" if leg.inertia_fz is None else
                       fmt(to_force(0.0, 0.0, leg.inertia_fz, u)[2]))
            rows.append({
                "ID": case.case_ref.case_id if case.case_ref else "",
                "Case": str(case.case),
                "Condition": case.description,
                "FAR": stated_paragraph(case),
                # The loading at the case's design weight (#529 item 9), as the
                # case index and the deck name it.
                "Loading": case.case_ref.cg if case.case_ref else case.cg_name,
                "Design weight": fmt(case.weight_lb * u.force.factor),
                "Leg": leg.leg,
                "Wheel": _WHEEL_NAMES[wheel.side],
                "Carrier": leg.carrier.value if leg.carrier is not None else "",
                "Strut state": leg.strut_state,
                "Ground angle (deg)": format_value(leg.ground_angle_deg, "deg"),
                "Stroke": fmt(leg.stroke_in * u.length.factor),
                "Stroke (%)": format_value(leg.stroke_fraction * 100, "%"),
                "Patch X": fmt(px), "Patch Y": fmt(py), "Patch Z": fmt(pz),
                "Applied at": leg.point_name,
                "Point X": fmt(qx), "Point Y": fmt(qy), "Point Z": fmt(qz),
                "Ground-line V": fmt(gv), "Ground-line D": fmt(gd),
                "Ground-line S": fmt(gs),
                "Datum Fx": fmt(fx), "Datum Fy": fmt(fy), "Datum Fz": fmt(fz),
                "Ref point X": fmt(nx), "Ref point Y": fmt(ny),
                "Ref point Z": fmt(nz),
                "Transfer Mx": fmt(mx), "Transfer My": fmt(my),
                "Transfer Mz": fmt(mz),
                "Leg weight": ("" if leg.leg_weight_lb is None else
                               fmt(leg.leg_weight_lb * u.force.factor)),
                "Leg inertia Fz": inertia,
                "Net Fz above trunnion": ("" if net is None else
                                          fmt(to_force(0.0, 0.0, net[2], u)[2])),
                "SF": sf_str(sf),
            })
    return rows


#: The frames half of the gear report's header block -- **which of its columns
#: are in which frame** (#242, 2026-09-08 review C3). :func:`_gear_report_notes`
#: is the whole block; this is its fixed opening.
#:
#: This is the one delivered file that states two frames at once, and until #242
#: it named neither: a reader met ``Ground-line V`` beside ``Datum Fz`` with
#: nothing to say they are the same reaction resolved twice, and the AXES stanza
#: the stamp now carries would have been read as covering every column on the
#: row -- which on nine of them it does not. A frame stated once for a file that
#: has two is worse than a frame stated nowhere, so the exception is stated here,
#: beside the columns it applies to.
_GEAR_REPORT_FRAMES = (
    "# The gear load report: one row per LANDLOAD case per loaded wheel --\n"
    "# the wheels landing_gear_applied_loads.csv and the deck apply, the port\n"
    "# main wheel included (Wheel: starboard, port or centreline). The port\n"
    "# wheel is NOT the starboard mirror on every case: the 23.485 side cases\n"
    "# load it differently and the 23.483 one-wheel cases leave it unloaded.\n"
    "# Each reaction is stated where it is computed and where the airframe\n"
    "# receives it.\n"
    "# TWO FRAMES, and the columns say which is which:\n"
    "#   Ground-line V, D, S are the manual's GROUND-LINE ('prime') frame at\n"
    "#   the tyre contact patch -- vertical, drag and side relative to the\n"
    "#   ground, NOT to the airplane. It is the airplane frame rotated by this\n"
    "#   case's attitude; the Ground angle column states that attitude.\n"
    "#   Every other coordinate and load column -- Patch X/Y/Z, Point X/Y/Z,\n"
    "#   Datum Fx/Fy/Fz, Ref point X/Y/Z and Transfer Mx/My/Mz -- is in the\n"
    "#   airplane axes the methods stamp's AXES stanza states. The side load\n"
    "#   is common to both frames: it is normal to the rotation.\n"
    "# Datum F and Ground-line V/D/S are ONE reaction, not two loads. It is\n"
    "# applied at Point X/Y/Z, which Applied at names: the axle on the landing\n"
    "# attitudes, the ground contact point (the patch) on the ground families.\n"
    "# Transfer M is the couple that carries it from that point to the gear\n"
    "# reference point, where the airframe receives it:\n"
    "# Transfer M = (Point - Ref point) x Datum F.\n"
)


def _gear_report_notes(rows: Sequence[dict]) -> str:
    """The gear report's header block, G-12's in-band notes included (#273).

    ``UNSPRUNG_NOTE`` and ``LEG_WEIGHT_UNSET_NOTE`` had an owner in
    :mod:`sloads.gear_loads`, were public, were cited from three docstrings --
    one of which says the first is "stated in-band on every surface that renders
    it" -- and reached no delivered file. This is the only surface that renders
    the inertia term, so it is the one that owes them. A limit written and not
    delivered is the limit not stated, so the unsprung one is printed
    unconditionally: the number it qualifies is in every row.

    The other two are conditional and are kept **apart**, because a blank
    inertia cell has two unrelated causes and one note covering both would be
    wrong on whichever rows it did not mean: no leg weight was entered (G-12a),
    or the case has no airplane acceleration at all (the 23.499 family). Each
    is printed only when the file actually contains the rows it explains --
    otherwise it is a caveat about nothing -- and G-12a's names the legs.
    """
    out = _GEAR_REPORT_FRAMES
    out += csv_text.note_block("LEG INERTIA -- " + UNSPRUNG_NOTE + ".")
    open_legs = sorted({r["Leg"] for r in rows if not r["Leg weight"]})
    if open_legs:
        out += csv_text.note_block(
            "OPEN FREE BODIES (" + ", ".join(open_legs) + ") -- "
            + LEG_WEIGHT_UNSET_NOTE + ".")
    if any(r["Leg weight"] and not r["Leg inertia Fz"] for r in rows):
        out += csv_text.note_block(
            "BLANK INERTIA WITH A WEIGHTED LEG -- " + NO_AIRPLANE_INERTIA_NOTE
            + ".")
    return out


def gear_report_csv(project: Project, header_comment: str = "",
                    system: UnitSystem = UnitSystem.IMPERIAL) -> str:
    """The gear load report as CSV text -- the G-12 companion file.

    Travels in the Export bundle and the manifest, stamped like every other
    channel, so the boundary condition a gear analysis starts from is legible
    without the report beside it. Loads are **LIMIT**, per the standing
    load-output contract, with the factor the governing table gives the case
    stated and not applied (``LIMIT (14 CFR 23.471 -- ground loads are limit
    loads); SF 1.5 not applied``).
    """
    u = solver_units(system)
    rows = gear_report_rows(project, u)
    buf = _io.StringIO()
    # The header states this bundle's units (R6-C2); the rows keep the bare
    # keys so their programmatic vocabulary is system-independent.
    csv_text.writer(buf).writerow(_gear_report_headers(u))
    writer = csv_text.dict_writer(buf, _GEAR_REPORT_FIELDS)
    writer.writerows(rows)
    return header_comment + _gear_report_notes(rows) + buf.getvalue()


def write_gear_report_csv(project: Project, path: str, header_comment: str = "",
                          system: UnitSystem = UnitSystem.IMPERIAL) -> None:
    # Rendered **before** the file is opened: this is the one export channel that
    # legitimately refuses (a project with no gear geometry produces no report),
    # and opening first would truncate an existing file -- or leave a new empty
    # one -- on the way to the error. The CLI's contract is that a failed export
    # leaves no partial artifact set.
    text = gear_report_csv(project, header_comment, system)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def write_case_index_csv(project: Project, path: str, extra: Sequence = (),
                         assembled: Sequence = ()) -> None:
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(case_index_csv(project, extra=extra, assembled=assembled))

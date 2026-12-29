"""The oracle GUI's one results renderer, built from the workflow SSOT.

Design note 32, step **OG-E**. The same argument as the input form one level on:
there are fourteen oracle pages and no fourteen output blocks. A page's programs
are :func:`sloads.workflow.step_modules` -- its own ``module`` plus the
contributors folded into it, which together are what its ``bas`` string claims
-- so Weight & Mass Properties runs WTESTIMA, WTONECG and WTENV because
``workflow.py`` says it does, not because this file names them.

**Every artifact comes from an owner** (OG-6). Load cases are
:func:`sloads.io.load_cases_csv` with :func:`~sloads.report.csv_comment_block`,
and the text report is :func:`sloads.report.module_text_report` -- the same two
calls ``cli.py`` makes, so the ULT marker and the per-case SF statement are
identical by construction rather than by resemblance. There is no CSV writer
here and no unit factor here; the deliverable system is resolved once, in the
shell, and handed to the owners.

**The station tables.** OG-6 named two owners, which gives a page its load cases
and nothing else -- and the load cases are not what AIRLOADS, NETLOADS or
TAILDIST *print*. Their printed output, the output Appendix A is, is the
spanwise/chordwise station table, which lives in ``ModuleResult`` nowhere: it is
built from ``wing_load_rows``/``body_load_rows``/``build_tail_chordwise`` and
rendered by :mod:`app_shell.limit_csv`, the shared shell owner OG-B extracted
for exactly this channel. OG-6 is amended (2026-08-20, owner) to name it as a
third owner, because an oracle GUI that cannot show the oracle's own printout is
not one. Those tables are **LIMIT** -- the oracle-traceable calc values, the
``CONVENTIONS.md`` analysis-page carve-out -- and say so in-band, in the
``Basis`` column and in the ``*_LIMIT.csv`` filename.

:data:`STATION_TABLES` is keyed by *module* name, not by page key: which row
builder a program has is a fact about the program, and keying on the page would
put a step key back in the GUI (gate G2).

**No downloads here since #245.** Every result block used to offer its own CSV
and a McMaster print-format text twin -- twenty-odd blocks, forty-odd buttons,
a third channel for numbers the report already carries. They retired into the
issue package's ``data/``, which is built from these same two owners
(:func:`sloads.io.load_cases_csv` and the report's own tables) and travels with
the document that states their basis. The text twins were porting-era
verification artifacts and did not move: the page-cited oracle tests carry that
comparison now.

Gate **G7** re-cut with them: it no longer reads payloads, because there are
none to read. What it asserts instead is that this GUI offers **no** file but
the project it was given -- see ``tests/test_oracle_gui.py``.
"""

from __future__ import annotations

import traceback as tb
from typing import Any, Callable, Dict, List, NamedTuple, Tuple

import pandas as pd
import streamlit as st

from app_shell.limit_csv import (
    body_limit_rows,
    tail_limit_rows,
    wing_limit_rows,
)
from oracle_app.labels import pretty
from sloads import UnitSystem, convert_results, mass_distribution, registry
from sloads import workflow as wf
from sloads.frames import AIRPLANE_DATUM, GROUND_LINE, caption
from sloads.models import ConditionResult, LoadValue, MissingInputError, Project
from sloads.modules.body_loads import body_load_rows, build_body_loads
from sloads.modules.net_loads import build_net_loads, wing_load_rows
from sloads.modules.taildist import build_tail_chordwise
from sloads.modules.weight_estimate import ADVISORY as _ESTIMATE_ADVISORY
from sloads.modules.weight_estimate import compare_with_itemized
from sloads.report import (
    SUMMARY_GROUP_BY,
    format_value,
    summary_rows,
)

#: Which *shape* of table a block carries -- not which basis, because since
#: note 49 OR-116 there is only one: every load sloads delivers is LIMIT, in
#: this GUI as in every other artifact, and the oracle GUI never applied a
#: factor of its own even when these constants said ULTIMATE. What still varies
#: is where the table states that, so the discriminator is named for the thing
#: that actually differs (#239). A block cannot claim ULTIMATE because there is
#: no longer a value that says it.
CASE_TABLE = "case"
STATION_TABLE = "station"

#: The error contract's two halves (``00_program_overview.md``): a module raises
#: ``MissingInputError`` for an absent slice and ``ValueError`` for input that is
#: present but unusable, and both mean *this page is not ready yet* rather than
#: *this GUI is broken*. Caught here and shown as the block's note, as
#: ``app/views/one_engine_out.py`` did before it retired. Anything else still
#: raises: a renderer
#: bug must not be indistinguishable from a blank project.
#:
#: ``ZeroDivisionError`` was in this tuple until 2026-08-24 (#71/PB-18, narrow
#: half) and is **not** part of that contract: it is not a ``ValueError``, no
#: module raises it deliberately, and it never means "keep typing" — it is
#: arithmetic that went wrong. A blank weight/CG case produced exactly that, so a
#: page that had been working stopped dead and said only that it was not ready.
#: That case now refuses by name upstream (``build_envelope``); any other
#: division by zero is a defect and surfaces as one. The remaining half of #71 —
#: showing the exception type and an expandable traceback rather than ``str(e)``
#: alone (C210-24) — shipped at #99: ``_not_ready_traceback`` below.
_NOT_READY = (ValueError,)


def _not_ready_traceback(exc: BaseException) -> str:
    """The traceback behind a not-ready note, module:line first (C210-24).

    The first line names the frame that raised -- the one thing a bug report
    needs -- so the reader is not made to walk the whole stack to find it; the
    full traceback follows for the report itself.
    """
    frames = tb.extract_tb(exc.__traceback__)
    where = ""
    if frames:
        last = frames[-1]
        where = f"{last.filename}:{last.lineno} in {last.name}\n\n"
    return where + "".join(
        tb.format_exception(type(exc), exc, exc.__traceback__))

# The load-case tables, whose basis is stated per row in the `SF` column. The
# wording is the one `app/views/results_review.py` carried over the same data
# before it retired: the two front-ends stated the load-output contract
# differently for the whole of note 49 because only one of them was swept
# (#239), and the cure was to say the same sentence, not a second true one.
#: Where the numbers on this page can be had as files (#245).
#:
#: One sentence per page rather than a button per block: the tabular channel is
#: the issue package's, and a reader who wants the rows wants all of them, with
#: the document that states their basis, not one module's at a time.
_FILES_NOTE = (
    "These results are downloadable as files from the **Report** page: build an "
    "issue (a DRAFT needs no signatures) and its `data/` folder carries every "
    "module's load cases, the applied load sets and the report's own tables, "
    "each stating its units, its axes and the factor it does not apply."
)

_CASE_NOTE = ("Load columns are **LIMIT**; the `SF` column states the 14 CFR "
              "23.303 factor this tool applies nowhere -- apply it in the "
              "sizing analysis. The `-ULT` marker appears only on a load the "
              "regulation already prescribes ultimate (23.367(a)(2), "
              "23.561(b), `SF=1.0`). Dimensionless/speed columns (n, CL, V) "
              "carry no factor and are unmarked.")
# The basis is stated in the table itself, but *where* depends on the table: the
# wing and fuselage station tables carry a `Basis` column, while the tail
# chordwise table has none and marks every load header instead
# (`app_shell/limit_csv.tail_limit_rows`). Saying only "the Basis column" was
# wrong for a third of the tables this caption sits under (review CR-A-7).
_STATION_NOTE = ("LIMIT station loads -- the oracle-traceable calc values "
                 "(CONVENTIONS.md §3). The basis travels with the table: in "
                 "its `Basis` column, or in each load's column header where the "
                 "table has no such column, and in the `_LIMIT.csv` filename.")


class ResultBlock(NamedTuple):
    """One heading and one table -- or a note saying why there is no table yet."""

    module: str
    title: str
    shape: str = CASE_TABLE
    rows: Tuple[Dict[str, Any], ...] = ()
    note: str = ""
    #: The traceback behind a not-ready ``note``, module:line first (C210-24 /
    #: the display half of #71): the friendly one-liner stays, but a from-blank
    #: user must be able to report *where* it died without leaving the GUI.
    #: Rendered as an expander beside the note; empty when the note is not an
    #: exception ("no conditions", "no stations").
    traceback: str = ""
    #: What the block *is*, said before the numbers rather than about them: a
    #: statistical estimate that feeds nothing downstream reads as an input to
    #: everything below it unless the page says otherwise (C210-9, #78). Shown
    #: as a caption, not a warning — nothing here is wrong, and a warning on a
    #: block that is behaving exactly as designed is the boy who cried wolf.
    advisory: str = ""
    #: What the numbers rest on that the user should know before trusting them
    #: -- an item data base that never said which beam carries the wing, a
    #: wing-mass tie that does not close. Shown as warnings above the table.
    warnings: Tuple[str, ...] = ()
    #: Column to group the rows by on screen (#95, C210-27): a one-line-per-
    #: case shape renders one sub-table per value of this column (per
    #: component, the M2-4 Results Review layout), each dropping the quantity
    #: columns that whole group leaves at "—". The package's own file keeps the
    #: rows flat -- same rows, same columns, one CSV.
    group_by: str = ""


class StationTable(NamedTuple):
    """A program's printed station table: how to build it, and how the shell
    renders and writes it."""

    title: str
    stem: str
    build: Callable[[Project], Any]
    rows: Callable[[Any, UnitSystem], List[Dict[str, object]]]


#: The three programs that print a station table, keyed by module name. Their
#: builders return different shapes (wing and fuselage go through a row builder
#: first; TAILDIST's results are rendered directly), which is why each entry
#: carries its own ``build``.
STATION_TABLES: Dict[str, StationTable] = {
    "net_loads": StationTable(
        "Spanwise wing stations", "wing_stations",
        lambda p: wing_load_rows(build_net_loads(p).wing_net),
        wing_limit_rows),
    "body_loads": StationTable(
        "Fuselage stations", "fuselage_stations",
        lambda p: body_load_rows(build_body_loads(p)),
        body_limit_rows),
    "taildist": StationTable(
        "Chordwise tail distribution", "tail_chordwise",
        build_tail_chordwise,
        tail_limit_rows),
}


# --------------------------------------------------------------------------- #
# Building the blocks -- pure, no Streamlit
# --------------------------------------------------------------------------- #
def _module_block(project: Project, name: str, system: UnitSystem) -> ResultBlock:
    """One program's load cases, as a table. The files are the package's (#245)."""
    title = pretty(name)
    try:
        result = registry.get(name)(project)
    except _NOT_READY as exc:
        return ResultBlock(
            name, title,
            note=f"{title} cannot run yet — {type(exc).__name__}: {exc}",
            traceback=_not_ready_traceback(exc))

    display = convert_results(result.conditions, system)
    if not display:
        return ResultBlock(name, title, note=f"{title} produced no conditions.")

    # The one summary-shape dispatch (#95, C210-8/27): the same rows the CSV
    # below is written from, so the screen and the export cannot print one
    # data set two ways. SELECT renders one line per case with its per-case
    # SF (the owner directive); WTENV one row per weight/station point;
    # everything else the data-shaped generic table.
    rows = summary_rows(name, display)
    advisory = MODULE_ADVISORIES.get(name)
    return ResultBlock(name, title, CASE_TABLE, tuple(rows),
                       advisory=advisory(project, system) if advisory else "",
                       group_by=SUMMARY_GROUP_BY.get(name, ""))


def _station_block(project: Project, name: str, system: UnitSystem) -> ResultBlock:
    """The program's printed station table, LIMIT and marked as such."""
    spec = STATION_TABLES[name]
    try:
        built = spec.build(project)
    except _NOT_READY as exc:
        return ResultBlock(
            name, spec.title, STATION_TABLE,
            note=f"{spec.title} cannot be built yet — {type(exc).__name__}: {exc}",
            traceback=_not_ready_traceback(exc))
    rows = spec.rows(built, system)
    if not rows:
        return ResultBlock(name, spec.title, STATION_TABLE,
                           note=f"{spec.title} has no stations.")
    return ResultBlock(name, spec.title, STATION_TABLE, tuple(rows),
                       warnings=STATION_WARNINGS.get(name, lambda _p: ())(project))


def fuselage_mass_warnings(project: Project) -> Tuple[str, ...]:
    """What the fuselage beam carries that the item data base did not say.

    BODYLOAD's own input was the fuselage item list, so which items it lumps was
    never in doubt. Here that is the ``component`` tag, and an untagged item is
    carried by the fuselage *by inference* (``mass_distribution.infer_component``
    refuses to guess anything else) -- on the GA-6 that put the 330 lb wing panel
    on the fuselage beam at 9 % of its peak shear with nothing on the page
    saying so (review 2026-08-22 PB-2). The wing-mass tie, the entered-station
    reconciliation and a tail surface with no item at all are the same
    question from the other side, so they are stated here together.
    """
    out: List[str] = []
    inferred = mass_distribution.distribution(project).inferred
    if inferred:
        shown = ", ".join(inferred[:6]) + (" …" if len(inferred) > 6 else "")
        out.append(f"{len(inferred)} weight item(s) carry no component tag and are lumped "
                   f"on the fuselage beam by inference: {shown}. Tag the wing and "
                   "empennage items on the Weight & Mass page (`component`).")
    # The wing panel override against the items (note 63: the one second
    # opinion left on the wing's mass) and the entered fuselage table against
    # the derived one -- both stated here, holding or not.
    for check in (mass_distribution.wing_mass_tie(project),
                  mass_distribution.fuselage_reconciliation(project)):
        if check is not None and not check.ok:
            out.append(f"{check.code}: {check.detail}.")
    untagged = mass_distribution.untagged_tail_surfaces(project)
    if untagged and project.weight is not None and project.weight.items:
        out.append(f"No weight item is tagged {' or '.join(f'`{c}`' for c in untagged)}: "
                   "that surface's mass rides the fuselage beam.")
    return tuple(out)


#: Per station table, the pure check that says what its numbers rest on.
STATION_WARNINGS: Dict[str, Callable[[Project], Tuple[str, ...]]] = {
    "body_loads": fuselage_mass_warnings,
}


def weight_estimate_advisory(project: Project, system: UnitSystem) -> str:
    """WTESTIMA's block caption: what it feeds, and how it compares.

    The sentence is the module's own (:data:`sloads.modules.weight_estimate.ADVISORY`)
    -- it is a fact about the program, not about this page, so the seed button
    on the Weight & Mass page states the same sentence. The numbers
    come from :func:`~sloads.modules.weight_estimate.compare_with_itemized` and
    are converted through :func:`~sloads.convert_results`, the same boundary
    every other figure on the page crosses, so an SI page cannot show a pound.

    A gap here is expected: the estimate is a GA correlation and the data base is
    a weighed airplane. It is shown plainly and never thresholded — there is no
    sourced figure for "too far", and inventing one would put a verdict on the
    page where C210-9 asked only for the comparison.
    """
    rows = compare_with_itemized(project)
    if not rows:
        return _ESTIMATE_ADVISORY
    values = [LoadValue(f"{r.quantity}|{part}", v, "lb", quantity="mass")
              for r in rows
              for part, v in (("est", r.estimated_lb), ("entered", r.entered_lb),
                              ("delta", r.delta_lb))]
    display = convert_results(
        [ConditionResult(title="", far_reference="", values=values)], system)[0].values
    parts = []
    for i, r in enumerate(rows):
        est, entered, delta = display[3 * i:3 * i + 3]
        parts.append(
            f"**{r.quantity}** — estimate {format_value(est.value, est.units)} {est.units} "
            f"against {format_value(entered.value, entered.units)} {entered.units} entered "
            f"({'+' if delta.value > 0 else ''}{format_value(delta.value, delta.units)} {delta.units}, "
            f"{r.delta_pct:+.1f} %)")  # note 65 exempt: the share is prose
    return f"{_ESTIMATE_ADVISORY} " + "; ".join(parts) + "."


def select_inertia_advisory(project: Project, _system: UnitSystem) -> str:
    """SELECT's block caption: the search scope, and which inertias are estimates.

    The scope sentence is C210-26's GUI half (#94): the candidate pool per
    category is the entire V-n matrix, filtered only by condition label, and no
    single sentence on the page said so -- "PHAA (case 118)" gave the user no
    way to know the other loadings were considered rather than skipped. The
    theory half landed in ``00_theory_sources.md``'s select row in-session.

    Inertia half (#95, C210-25; the basis since #487, design note 86 D-86.9). On the
    distributed basis the caption says whose inertia it is; on the rod basis:

    The checked-maneuver Iyy and the side-gust default IZZ are SELECT.BAS's
    statistical rod estimates -- faithful to the original, and measured +34 %
    / +49 % over WTONECG's database values on the C210 (about 10 % on the
    checked-man tail load, conservative direction) with nothing on the page
    saying an estimate was in play. Said as a caption, not a warning: the
    numbers are behaving exactly as designed (the C210-9 argument). The IZZ
    override's own field carries the rod default beside it on the Geometry
    page (``field_registry``); the rod numbers here are quoted from the same
    resolvers the calc uses, and the database comparison from ``Project.mass``
    when WTONECG has run. Inertias are quoted in slug-ft^2 in either unit
    system -- neither channel converts them.
    """
    from sloads.airplane_inertia import is_distributed, rod_fallbacks
    from sloads.constants import LBIN2_PER_SLUGFT2
    from sloads.modules.select import default_side_gust_izz

    text = ("Each critical condition is the governing case searched over the "
            "full V-n matrix — all loadings, CGs and altitudes. ")
    if is_distributed(project):
        try:
            rods = [r.case for r in rod_fallbacks(project)]
        # refusal: SELECT refuses the same input, and its page says so
        except (MissingInputError, ValueError):
            rods = []
        return text + (
            "Inertias: the checked-maneuver Iyy and the side-gust IZZ are the "
            "**distributed mass model's**, for the payload case each condition is "
            "assessed at (design note 86). The inertia basis on the Weight & Mass "
            "Properties page selects the original program's rod estimate instead."
            + (f" The loading of {', '.join(rods)} cannot be derived from the weight "
               "items, so a condition at it uses the rod estimate." if rods else ""))
    text += ("Inertias: the checked-maneuver pitch inertia Iyy "
            "(0.44\u00b7W\u00b7L\u00b2/12g) and the side-gust yaw inertia IZZ "
            "(wing + fuselage slender rods; overridable on the Geometry page's "
            "v-tail IZZ field) are SELECT.BAS **statistical rod estimates**, "
            "not the item data base.")
    vt = project.vtail_loads
    if vt is not None and vt.izz_slugft2:
        text += (f" IZZ here is the typed override, {format_value(vt.izz_slugft2, 'slug-ft^2')} "
                 "slug-ft\u00b2.")
    else:
        izz_rod = default_side_gust_izz(project)
        if izz_rod is not None:
            text += f" The rod IZZ in use is {format_value(izz_rod, 'slug-ft^2')} slug-ft\u00b2."
    from sloads.modules.weight_onecg import basis_row

    row = basis_row(project.mass, project)
    if row is not None:
        which = ("the database ceiling, every row aboard" if row.ceiling
                 else f"the mass-basis FLIGHT loading '{row.name}'")
        text += (f" For comparison, WTONECG's item-database inertias for {which}: Iyy "
                 f"{format_value(row.iyy / LBIN2_PER_SLUGFT2, 'slug-ft^2')}, IZZ "
                 f"{format_value(row.izz / LBIN2_PER_SLUGFT2, 'slug-ft^2')} slug-ft\u00b2 "
                 "(design note 70 D-70.7: disclosed beside the rod estimate, not consumed).")
    return text


#: Per-module block captions, keyed the same way :data:`STATION_WARNINGS` is:
#: what a program *is* belongs to the program, so the page looks it up rather
#: than naming WTESTIMA in a renderer (gate G2).
def taildist_spanwise_advisory(_project: Project, _system: UnitSystem) -> str:
    """TAILDIST's block caption: where the spanwise deliverable lives (#94).

    C210-33: the spanwise empennage table (per-station shear/bending/torsion on
    the load reference axis) is deliberately not an oracle page -- OG-2 derives
    the oracle set as the .BAS-backed steps plus their input producers, and
    ``tail_span_loads`` has ``bas=None`` (a modern deliverable, not a McMaster
    program). The scope rule is right, but nothing here said the deliverable
    exists elsewhere, so the owner searched this GUI for it.
    """
    return ("Chordwise distributions only. The spanwise station table -- "
            "per-station shear, bending and torsion on the load reference "
            "axis -- is the **Spanwise loads** subsection of this surface's "
            "report section, and the export decks; it is not a McMaster "
            "program, so it has no page of its own.")


def landing_frame_advisory(_project: Project, _system: UnitSystem) -> str:
    """LANDLOAD's block caption: which frame each row is stated in (note 38 GF-7).

    LANDLOAD prints its whole matrix twice and says which frame each table is in;
    this GUI rendered the numbers with no frame at all, while the export deck
    consumed the other one -- a reader moving between them had no stated bridge,
    and the two differ by a rotation of the ground angle. The words are the
    manual's own, from the one owner that has them
    (:func:`sloads.frames.caption`), so the page and the deck cannot come to
    say it differently.
    """
    return (f"Every row names its frame. The **delivered** per-wheel forces and "
            f"their points of application, the NR/NV/ND load factors and the "
            f"datum unbalanced moments are {caption(AIRPLANE_DATUM)} -- the "
            f"frame the export deck applies. The primed set (VMP/DMP/SMP, "
            f"VNP/DNP/SNP, NVP/NDP/NS and the unbalanced moments without "
            f"'(datum)') is {caption(GROUND_LINE)}, which is how the manual "
            f"prints it; it is in the text download and, by design, not in the "
            f"CSV.")


def rolling_couple_advisory(project: Project, system: UnitSystem) -> str:
    """NETLOADS's block caption: the accelerated roll's derived couple
    (design note 52, D-52.6) -- UNB and the roll acceleration it drives,
    beside the ACRL rows, and only when there is one to state.

    Read from the case list the table was built from
    (``wing_inertia.resolve_wing_cases``) and from the derivation SELECT
    published on the delivered ACRL (D-52.4), so the caption and the rows can
    never state two couples. The roll acceleration is per second squared in
    either unit system.
    """
    from sloads.modules.rolling import entered_rolling_case
    from sloads.modules.select import default_critical
    from sloads.modules.wing_inertia import resolve_wing_cases
    from sloads.report.render import format_value
    from sloads.units import si_scalar_label, to_si_scalar

    wm = project.wing_mass
    if wm is None:
        return ""
    try:
        case = next((c for c in resolve_wing_cases(project, wm) if c.name == "ACRL"), None)
        acrl = next((c for c in default_critical(project).conditions
                     if c.component == "wing" and c.label == "ACRL"), None)
    except Exception:
        return ""
    if case is None or not case.unbal_moment:
        return ""
    unb = to_si_scalar(case.unbal_moment, "lb-in", system)
    label = si_scalar_label("lb-in", system)
    text = (f"**ACRL** carries the 23.349(a) unbalanced rolling moment "
            f"UNB = {format_value(unb, label)} {label}")
    derived = {v.key: v.value for v in getattr(acrl, "loads", ())} if acrl is not None else {}
    # Entered or derived is the input's to say, not a comparison of numbers:
    # SELECT publishes the resolved couple either way (#315).
    typed = entered_rolling_case(project, "ACRL")
    if typed is not None and typed.unbal_moment is not None:
        text += ", as entered for this project"
    elif "other_side_percent" in derived:
        text += (f", derived as {format_value(100.0 - derived['other_side_percent'], '%')} % "
                 f"of condition A's root bending")
    if "roll_acceleration" in derived and case.unbal_moment == derived.get("unbalanced_rolling_moment"):
        text += (f", and the wing reacts it at a roll acceleration of "
                 f"{format_value(derived['roll_acceleration'], 'rad/s^2')} rad/s\u00b2")
    return text + ". The rows are the governing (100 %) side."


def weight_onecg_advisory(project: Project, _system: UnitSystem) -> str:
    """WTONECG's block caption: how much of each inertia the rows' own
    inertias supply (#385, review A5).

    The parallel-axis transfer is always there; the rows' own ``ixx``/``iyy``/
    ``izz`` are entered or they are not, and the Appendix A airplane's IXX needs
    them (1201.5 slug-ft^2 with, less without). A data base with none is a
    transfer-only answer -- a different quality of number -- and the page says
    so rather than printing the same table either way. Read from the module's
    own share values, so the caption and the table cannot disagree.
    """
    from sloads.modules.weight_onecg import CEILING_TITLE, case_mass_properties

    weight = project.weight
    rows = list(weight.items) if weight is not None else []
    if not rows:
        return ""
    with_own = sum(1 for it in rows if it.ixx or it.iyy or it.izz)
    if not with_own:
        return (f"**Transfer-only inertias.** None of the {len(rows)} weight rows "
                "enters an inertia of its own (IXX/IYY/IZZ), so every moment of "
                "inertia above is the parallel-axis transfer of point masses about "
                "the CG and nothing else. Enter the rows' own inertias to complete it.")
    try:
        props = case_mass_properties(project)
    # refusal: no mass properties; the share cannot be stated and the table says why
    except ValueError:
        return ""
    ceiling = next((c for c in props.conditions if c.title == CEILING_TITLE), None)
    if ceiling is None:
        return ""
    share = {v.key: v.value for v in ceiling.values}
    return (f"{with_own} of {len(rows)} weight rows enter an inertia of their own; "
            "over every row aboard those supply "
            f"{format_value(share.get('ixx_own_inertia_share', 0.0), '%')} % of IXX, "
            f"{format_value(share.get('iyy_own_inertia_share', 0.0), '%')} % of IYY and "
            f"{format_value(share.get('izz_own_inertia_share', 0.0), '%')} % of IZZ -- "
            "the rest is the parallel-axis transfer about the CG.")


def weight_envelope_advisory(project: Project, _system: UnitSystem) -> str:
    """WTENV's block caption: the fuel basis the minimum flight weight and the
    zero-fuel cases rest on (design note 75 D-75.11).

    :func:`sloads.mass_distribution.fuel_basis` is the owner; the methods
    statement every stamped file carries quotes the same three sentences, so
    the page and the deliverable cannot disagree.
    """
    from sloads.mass_distribution import fuel_basis

    if project.weight is None or not project.weight.items:
        return ""
    return "**Fuel basis.** " + " ".join(fuel_basis(project).lines)


MODULE_ADVISORIES: Dict[str, Callable[[Project, UnitSystem], str]] = {
    "net_loads": rolling_couple_advisory,
    "weight_estimate": weight_estimate_advisory,
    "weight_envelope": weight_envelope_advisory,
    "weight_onecg": weight_onecg_advisory,
    "select": select_inertia_advisory,
    "taildist": taildist_spanwise_advisory,
    "landing": landing_frame_advisory,
}


def step_results(project: Project, key: str, system: UnitSystem) -> List[ResultBlock]:
    """Every result block one oracle page shows, in the order it shows them.

    Empty when the step runs no program at all -- a pure input page has no
    results heading rather than an empty one.
    """
    modules = wf.step_modules(key)
    if not modules:
        return []

    step = wf.BY_KEY[key]
    upstream = wf.missing_upstream(project, step)
    own = wf.missing_self_entered(project, step)
    if upstream or own:
        # Two remedies, named separately (#45, CR-D-3): an upstream slice is
        # another page's to make; a self-entered one is this page's own form.
        parts = []
        if upstream:
            parts.append(f"needs {', '.join(f'`{m}`' for m in upstream)} — "
                         "run the pages before this one first")
        if own:
            parts.append(f"needs {', '.join(f'`{m}`' for m in own)} — "
                         "entered on this very page: fill in the form above")
        return [ResultBlock(
            "", step.title,
            note=f"{step.bas or step.title} {'; '.join(parts)}.")]

    blocks: List[ResultBlock] = []
    for name in modules:
        blocks.append(_module_block(project, name, system))
        if name in STATION_TABLES:
            blocks.append(_station_block(project, name, system))
    return blocks


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #
def _block_frames(block: ResultBlock) -> List[Tuple[str, pd.DataFrame]]:
    """The dataframes one block renders: the whole table, or one per
    ``group_by`` value (#95, C210-27).

    A grouped block (SELECT) renders one sub-table per component, each with
    the quantity columns that component actually fills -- the union columns a
    group leaves entirely at "\u2014" are dropped, and the grouping column
    itself becomes the sub-table's title. Same rows as the CSV artifact either
    way; this is presentation, not a second shape.
    """
    frame = pd.DataFrame(list(block.rows))
    if not block.group_by or block.group_by not in frame.columns:
        return [("", frame)]
    out: List[Tuple[str, pd.DataFrame]] = []
    for value in dict.fromkeys(frame[block.group_by]):
        sub = frame[frame[block.group_by] == value].drop(columns=[block.group_by])
        keep = [c for c in sub.columns if not (sub[c] == "\u2014").all()]
        out.append((str(value), sub[keep]))
    return out


def render_results(project: Project, key: str, system: UnitSystem) -> None:
    """Render one oracle page's results. No downloads -- see the module docstring."""
    blocks = step_results(project, key, system)
    if not blocks:
        return

    st.header("Results")
    # Said once per page, where the button used to be: a channel that is removed
    # without saying where it went reads as a channel that was lost (#245).
    st.caption(_FILES_NOTE)
    for block in blocks:
        st.subheader(block.title)
        if block.module:
            st.caption(f"`{block.module}`")
        if block.note:
            st.info(block.note)
            if block.traceback:
                with st.expander("Traceback (for a bug report)"):
                    st.code(block.traceback)
            st.divider()
            continue

        st.caption(_STATION_NOTE if block.shape == STATION_TABLE
                   else _CASE_NOTE)
        if block.advisory:
            st.caption(block.advisory)
        for warning in block.warnings:
            st.warning(warning)
        for subtitle, frame in _block_frames(block):
            if subtitle:
                st.markdown(f"**{subtitle}**")
            st.dataframe(frame, hide_index=True, width="stretch")
        st.divider()


__all__ = [
    "CASE_TABLE", "MODULE_ADVISORIES", "STATION_TABLE", "STATION_TABLES",
    "STATION_WARNINGS",
    "ResultBlock", "StationTable", "render_results",
    "select_inertia_advisory", "step_results", "taildist_spanwise_advisory",
    "weight_estimate_advisory",
]

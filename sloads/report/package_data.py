"""What the issue package's ``data/`` carries, and which owner each file is (#245).

Design note 44 OR-22/OR-23, deferred by OR-42 and delivered here. A report issue
is a *package*, and the claim ``oracle_package`` makes for it is that the data
behind the document travels with the document. Until this module existed the
package held five files and no data at all: Appendix F named
``landing_gear_applied_loads.csv`` in its own prose and no production path wrote
that file anywhere, while the applied sets shipped only from the retiring
``app/`` export page. An analyst holding the report could not obtain its
appendices as files.

**Two projects, one owner of which file reads which** (design note 87 D-87.4,
D-87.5; #482). The *load files* -- the named sets and the per-module files --
are what a reader joins to the exported deck, so they are built on the project
**as entered**, like the deck: :attr:`OracleDocument.entered`. The *page files*
-- a figure's numbers, an appendix table -- are the printed page's own, and the
page is built on the FAR 23 reduction: :attr:`OracleDocument.project`. Until
#482 every file was built on the reduction, and one case id named two different
cases in the package and the deck. Each file's header states which it is.
Formatters are shared: there is no second one.

**What lands here, and why only this.** ``data/`` carries what a reader cannot
otherwise get as numbers:

* ``load_cases/<module>.csv`` -- one per module that produced a result. This is
  the channel the per-module download buttons used to be (#245 item 2), through
  the identical owner, so no column of theirs is lost with them.
* the **named** deliverable sets -- the six ``*_applied_loads.csv``, the V-n
  conditions, the case index, the governing safety-factor table and the gear
  report. These are the files the report's own prose and the bundle manifest
  already name, and they carry solver-channel columns a printed table cannot fit.
* one file per **appendix table** no named file carries -- the cumulative
  distributions of B.2 and C.2, Appendix A's mass cases, Appendix G's lumping
  comparison. A table that *is* carried says so in :attr:`Table.data_file` and is
  not written twice.
* one file per **figure** the document draws. A curve has no printed table, so
  its numbers exist nowhere else; the one-engine-inoperative yaw march is the
  case the #245 column inventory found, and the emitter is generic because
  the next such curve should not need a second finding.

The body's own tables are deliberately **not** re-emitted one by one: they are
printed in the document the package carries. A per-printed-table file would put the same numbers in the package a
third time under a name nothing cites.

The document's own list of these files is the bundle-manifest front section
(:func:`sloads.report.front_sections.package_files_section`), which #278 widened
to every file the package carries -- the data half of it is still built from the
list below, so a file cannot be added to the package without appearing there.

**Pure**, like the rest of :mod:`sloads.report`: this module returns file
*contents*; :mod:`sloads.export.report_package` writes them. Nothing here reads
the clock or the filesystem.
"""

from __future__ import annotations

import io as _io
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable, List, Sequence, Tuple

from .. import csv_text
from ..models import REFUSALS, MissingInputError, Project
from ..resolution import resolution_scope
from .render import NonFiniteValue

if TYPE_CHECKING:  # pragma: no cover - typing only
    from .content import Figure, Section, Table
    from .oracle_content import OracleDocument

#: The package subdirectory every file below lives in. **The owner of the name**;
#: :mod:`sloads.report.oracle_package` re-exports it so a caller assembling a
#: package has one import for the package's shape.
DATA_DIR = "data"

#: Where the per-module load-case files sit inside ``data/``.
#:
#: A subdirectory and not a flat prefix because there are twenty-odd of them and
#: they are the one family a reader browses as a family -- the spelling the
#: retiring export bundle used for the same set, kept so a script that walked
#: ``load_cases/`` still walks it.
LOAD_CASES_DIR = "load_cases"

#: Where a figure's own numbers sit.
FIGURES_DIR = "figures"

#: The column a generic emitter puts a plot's series name in.
#:
#: Figures are written **long**, one row per point, rather than wide with a
#: column per curve: a figure's series do not in general share an x -- a planform
#: outline and the loads reference axis drawn on it have neither the same
#: stations nor the same count -- and a wide file would have to pad, which
#: invents points the analysis never computed.
FIGURE_COLUMNS: Tuple[str, ...] = ("Kind", "Series")


@dataclass(frozen=True)
class DataFile:
    """One file of ``data/``, with the manifest facts §4.7 requires of it.

    ``name`` is relative to the package root and always starts with
    :data:`DATA_DIR`, because that is the path the manifest prints and the
    document cites -- a name that had to be joined by its consumer would be a
    second place the layout is decided.
    """

    name: str
    content: str
    contents: str
    units: str = "--"
    summarised_in: str = "--"
    #: Built on the project as entered (a load file), not on the reduction.
    entered: bool = False


@dataclass(frozen=True)
class WithheldFile:
    """A load file this package does not carry, and why (#482)."""

    name: str
    reason: str


def _path(*parts: str) -> str:
    return "/".join((DATA_DIR,) + parts)


# --------------------------------------------------------------------------- #
# The header every file carries (G-OR-15)
# --------------------------------------------------------------------------- #
#: What each kind of file says it was built on (design note 87 D-87.6).
BUILT_ON_ENTERED = "the project as entered, as the exported deck is"
BUILT_ON_REDUCTION = ("the project reduced to the FAR 23 programs' inputs, as the "
                      "printed report is")


def data_header(doc: "OracleDocument", *, name: str, step_key: str,
                drawn_by: str, entered: bool) -> str:
    """The ``#`` block that makes one ``data/`` file self-describing.

    ``SUMMARY_REPORT.md`` §3.1 applied to a detached file, which is what
    **G-OR-15** asserts: a file that has been forwarded out of its package must
    still state its units, its basis and the factor it does not apply, which way
    its axes point, *which analysis step produced it* and *which build it came
    from*. The first four are the methods stamp -- one statement, one owner
    (:mod:`sloads.report.methods`), wrapped for this channel -- and the last two
    are this block's own four lines.

    The fingerprint is the document's, not a hash of this file: the question a
    reader asks of a stray CSV is which *analysis* it came out of, and the
    fingerprint is the answer the report's own title page gives. A per-file hash
    would answer a question the manifest already answers, and answer the reader's
    one not at all.

    ``entered`` says which project the file was built on. A load file is stamped
    with the entered project's statement and states its fingerprint too, because
    it can move on a field the report's fingerprint does not see (D-87.9).
    """
    from .fingerprint import PROJECT_FINGERPRINT_VERSION, project_fingerprint
    from .methods import csv_comment_block

    reduced = doc.project if doc.project is not None else Project()
    source = doc.entered if entered and doc.entered is not None else reduced

    lines = [f"# DATA FILE: {name}",
             f"# PRODUCED BY: {step_key or 'the report generator'}",
             f"# SUMMARISED IN: {drawn_by}",
             f"# BUILT ON: {BUILT_ON_ENTERED if entered else BUILT_ON_REDUCTION}"]
    if doc.fingerprint:
        lines.append(f"# ANALYSIS FINGERPRINT: {doc.fingerprint} "
                     f"(version {doc.fingerprint_version})")
    else:
        # Stated as absent rather than omitted: a header with no fingerprint line
        # reads as a build that forgot one, and a reader cannot tell that from a
        # build that had none to give (a package assembled without the field
        # registry, which the CLI path can do).
        lines.append("# ANALYSIS FINGERPRINT: not computed for this build")
    if entered:
        lines.append(f"# PROJECT FINGERPRINT: {project_fingerprint(source)} "
                     f"(version {PROJECT_FINGERPRINT_VERSION}, the project as entered)")
    lines.append("#")
    # In the document's own system (#321): without it every data file of an SI
    # package was stamped as the Imperial bundle it is not.
    return "\n".join(lines) + "\n" + csv_comment_block(
        source, system=doc.system,
        # Never advise setting a basis the entered project already has.
        advise_basis=not (doc.entered is not None and doc.entered.is_part25))


# --------------------------------------------------------------------------- #
# The generic emitters
# --------------------------------------------------------------------------- #
def table_csv(table: "Table") -> str:
    """One printed table as a CSV -- its own columns, its own cells.

    The cells are the document's: already converted, already rounded, already
    carrying the ``-ULT`` marker in their heading where the whole table is
    ultimate. That is the point -- this file is *the table*, so it must not be a
    second formatting of the same numbers that can round differently from the
    page beside it.

    The table's note travels with it, ``#``-prefixed above the header row, for
    the reason the V-n file learnt at #242: a note that defines five of the
    columns is part of the table, and a file forwarded alone had the columns and
    not the definitions.
    """
    buf = _io.StringIO()
    writer = csv_text.writer(buf)
    writer.writerow(list(table.columns))
    for row in table.rows:
        writer.writerow(list(row))
    return csv_text.note_block(table.note) + buf.getvalue()


def figure_csv(figure: "Figure") -> str:
    """One figure's own numbers, long form.

    ``Kind`` says what the row is part of, because a figure carries four kinds of
    geometry and they are not the same statement: a ``line`` is a computed curve,
    ``region`` its closed variant (a planform outline), ``points`` a cloud or a
    set of labelled markers, and ``vline`` a labelled reference station with no
    ordinate at all. Flattening them into one nameless list would leave a reader
    unable to tell the wing's outline from the loads applied along it.

    The axis labels are the column headings, units included, so the file states
    its quantities the way the printed axis does.
    """
    data = figure.data
    buf = _io.StringIO()
    writer = csv_text.writer(buf)
    if data is None:
        return ""
    writer.writerow(list(FIGURE_COLUMNS) + [data.x_label, data.y_label])
    for series in data.series:
        kind = "points" if series.marker else ("region" if series.closed else "line")
        for index, (x, y) in enumerate(zip(series.x, series.y)):
            name = (series.labels[index]
                    if index < len(series.labels) else series.name)
            writer.writerow([kind, name, _num(x), _num(y)])
    for label, x, y in data.points:
        writer.writerow(["points", label, _num(x), _num(y)])
    for label, x in data.vlines:
        writer.writerow(["vline", label, _num(x), ""])
    return buf.getvalue()


def _num(value: float) -> str:
    """A plot ordinate as text, at the precision the figure was built with.

    ``repr`` and not a fixed format: a figure's data is the analysis's own
    floats, and rounding them here would make the file disagree with the curve
    it is the numbers of -- by a hair, invisibly, which is the worst amount.

    Negative zero is written as zero. It is the one normalisation, and it is not
    a rounding: ``-0.0`` and ``0.0`` are the same ordinate, and which one a
    geometry builder happens to produce depends on the order it subtracted in.
    The journey gate caught it -- a wing planform typed through the GUI closed
    its outline at ``-0.0`` where the same planform loaded from a file closed it
    at ``0.0`` -- and a file that changes because of that is a file that will
    fail the determinism gate for no reason a reader could ever see.
    """
    number = float(value)
    return repr(number + 0.0 if number == 0 else number)


# --------------------------------------------------------------------------- #
# The named deliverable sets
# --------------------------------------------------------------------------- #
#: The files the report's own prose, and the retiring export bundle's manifest,
#: already name -- ``(file name, step key, appendix title, what it contains)``.
#:
#: Named rather than derived because the *name* is the thing being kept: the
#: appendices cite these files in print, and a generated name would let a
#: citation come to point at nothing -- which, until #245, is what one did.
_APPLIED_SETS: Tuple[Tuple[str, str, str], ...] = (
    ("wing", "wing_loads", "Wing loads by station"),
    ("fuselage", "fuselage_loads", "Fuselage loads by station"),
    ("htail", "htail_loads", "Horizontal tail loads by station"),
    ("vtail", "vtail_loads", "Vertical tail loads by station"),
    ("landing_gear", "landing_loads", "Landing gear loads by case"),
    # The engine mount has no appendix of its own -- six components at one point
    # is a section's table, not a distribution (note 44 OR-158) -- but it is one
    # of the six delivered applied sets, and a set that ships from nowhere is the
    # defect this module was written for. It names its *section* instead.
    ("engine", "engine_mount", ""),
)


def _has_rows(text: str) -> bool:
    """Whether a rendered CSV carries data, as opposed to a header and a heading.

    Every owner below prepends the file's ``#`` block and writes its column row
    even when the analysis produced nothing, so "did this produce anything" is a
    question about the rows and not about the string being non-empty. An empty
    member is omitted rather than shipped blank -- the manifest then does not
    name it, which is how the package has always stated an absent artifact.
    """
    rows = [line for line in text.splitlines()
            if line.strip() and not line.startswith("#")]
    return len(rows) > 1


def _ref(doc: "OracleDocument", step_key: str, appendix_title: str) -> str:
    """Where the document summarises a named file: its appendix, else its section."""
    from .oracle_content import appendix_ref, section_ref

    if appendix_title:
        name = appendix_ref(appendix_title)
        if name:
            return name
    return section_ref(doc.plan, step_key) if doc.plan else "the analysis sections"


#: The module files whose rows are the wing cases' own (#529 item 11).
_WING_ROW_MODULES = ("wing_loads", "wing_inertia")


def _wing_speed_statements(project: Project) -> List[str]:
    """The owners' sentences for the wing files: which wing conditions the
    entered ``wing_mass.cases`` leaves out of them
    (:func:`~sloads.input_statements.wing_case_filter_statement`, #529 item
    17), and a wing case whose rows state another speed than its V-n point
    (:func:`~sloads.modules.wing_inertia.rolling_speed_statements`) -- or none
    where the project cannot say."""
    from ..input_statements import wing_case_filter_statement
    from ..modules.wing_inertia import rolling_speed_statements

    try:
        left_out = wing_case_filter_statement(project)
        return ([left_out] if left_out else []) + rolling_speed_statements(project)
    # refusal: no wing cases resolve, so no wing row states a speed
    except REFUSALS:
        return []


def _identical_engine_statements(project: Project) -> List[str]:
    """The assembled cases that are one load set (#529 item 6), for the engine
    file's header: its rows are each mount's own loads, and the deck cases the
    rows feed are identical where the engines share one airplane state."""
    from ..modules.balance import build_balanced_cases
    from ..modules.balance.queries import identical_load_set_statements

    try:
        cases = build_balanced_cases(project)
    # refusal: a project that assembles nothing has no deck case to name
    except REFUSALS:
        return []
    return identical_load_set_statements(cases)


def _not_assembled_statements(doc: "OracleDocument", project: Project,
                              groups: Sequence[Sequence[Any]],
                              assembled: Sequence[Any],
                              record: Sequence[Any]) -> List[str]:
    """What the case index states about its rows with no assembled subcase, and
    about a component id with no row in the wing files (#529 items 4, 8).

    The record is the deck's own: the F-C7 record less its substitutes (stated
    above it, with their loads) and the delivered conditions that are not
    SELECT's (:func:`~sloads.modules.balance.skipped.not_balanced_conditions`),
    through the one wording the deck's CONDITIONS NOT ASSEMBLED block uses.
    """
    from ..modules.balance.skipped import not_balanced_conditions, skipped_condition_lines
    from ..modules.select import default_critical
    from .oracle_content import subsection_ref
    from .oracle_sections import _WING_INPUTS, _WING_STEP

    out: List[str] = []
    entries = [s for s in record if getattr(s, "code", "") != "substituted"]
    entries += not_balanced_conditions(project, assembled)
    if entries:
        out += [f"Not assembled into an LRA deck subcase: {line}"
                for line in skipped_condition_lines(entries, doc.system)]
    wing_rows = {r.case_ref.case_id for r in (groups[0] if groups else ())
                 if getattr(r, "case_ref", None) is not None}
    try:
        picks = [c.case_ref.case_id for c in default_critical(project).conditions
                 if c.component == "wing" and c.case_ref is not None]
    # refusal: no critical set, no wing pick to state
    except REFUSALS:
        picks = []
    unrowed = [cid for cid in picks if cid not in wing_rows]
    if unrowed and wing_rows:
        where = (subsection_ref(doc.plan, _WING_STEP, _WING_INPUTS)
                 if doc.plan else "the wing section")
        out.append(
            f"{', '.join(unrowed)}: a wing id with a component load id and no row in "
            "the wing files (wing_applied_loads.csv, the wing load CSVs, the wing "
            "appendix) is a condition the critical-load selection named and this "
            f"project's wing case list does not distribute; {where} lists which "
            "it carries. Its component id is SELECT's pick, not a delivered "
            "distribution.")
    return out


def _why_empty(project: Project) -> str:
    """Why a load set built on ``project`` has no rows, from the owner that refused."""
    from ..modules.select import default_critical

    problem = project.basis_problem()
    if problem:
        return problem
    try:                    # what every distributed set is selected from
        default_critical(project)
    except REFUSALS as exc:
        return str(exc)
    return "the analysis produced no loads for it"


def _named_files(doc: "OracleDocument",
                 withheld: List[WithheldFile]) -> List[DataFile]:
    """The V-n conditions, the six applied sets, and the report's three tables."""
    from . import tables as rt
    from .applied import (
        APPLIED_CSV_NAMES,
        BODY_FREE_BODY,
        WING_ONE_SIDE,
        applied_load_csv,
    )
    from .oracle_sections import (
        VN_CONDITIONS_CSV,
        applied_set_source,
        vn_conditions_csv,
    )

    project = doc.entered
    if project is None:
        return []
    system = doc.system
    out: List[DataFile] = []

    def add(name: str, step_key: str, appendix_title: str, contents: str,
            units: str, build: Callable[[str], str], ref: str = "") -> None:
        ref = ref or _ref(doc, step_key, appendix_title)
        try:
            content = build(data_header(doc, name=_path(name), step_key=step_key,
                                        drawn_by=ref, entered=True))
        except REFUSALS as exc:  # see ``run_sections``: a half-filled project
            # must still build a package, and a producer that refuses one means
            # that file is absent, not that the package is. The refusal is
            # listed in the package-files section: the page beside it is built
            # on the reduction and may not have been refused (#482). Nothing
            # wider is caught (#316): a NaN on its way into a cell raises
            # NonFiniteValue naming the file (below), and any other exception is
            # a defect.
            withheld.append(WithheldFile(_path(name), str(exc)))
            return
        except NonFiniteValue as exc:
            raise NonFiniteValue(f"{_path(name)}: {exc}") from exc
        if not _has_rows(content):
            withheld.append(WithheldFile(_path(name), _why_empty(project)))
            return
        out.append(DataFile(_path(name), content, contents=contents, units=units,
                            summarised_in=ref, entered=True))

    def _applied(component: str) -> Callable[[str], str]:
        """One component's builder, bound -- not a lambda closing over the loop."""
        def build(header: str) -> str:
            source = applied_set_source(project, component)
            if source == []:        # the builders refuse with an empty list
                raise MissingInputError(_why_empty(project))
            if component == "wing":
                header += "".join(csv_text.note_block(line)
                                  for line in _wing_speed_statements(project))
            if component == "engine":
                header += "".join(csv_text.note_block(line)
                                  for line in _identical_engine_statements(project))
            return applied_load_csv(source, header, system=system,
                                    component=component, project=project)
        return build

    def _case_index(header: str) -> str:
        groups: List[Sequence[object]] = [
            applied_set_source(project, c)
            for c in ("wing", "fuselage", "htail", "vtail")]
        groups += [r.conditions for r in doc.entered_results.values()
                   if r is not None]
        # The assembled cases, by the same route the deck writes them (design
        # note 17). Without them the index names none of the handed L/R cases
        # the LRA deck subcases are, and its "LOAD/SUBCASE (assembled)" column
        # is empty on every row -- so a reader holding the primary deliverable
        # cannot trace a SUBCASE back through the one tabular channel there is.
        # It shipped that way from #245; the gap was invisible while the summary
        # report printed a complete index beside it, and #270 deleted that
        # report.
        from ..export.balanced_deck import build_balanced_cases
        record: list = []
        try:
            assembled = build_balanced_cases(project, record) or []
        except REFUSALS:       # the same rule as ``add`` below: a project
            assembled = []     # that assembles nothing has no assembled
            record = []        # column, not no index.
        from ..modules.balance.queries import substitute_carrier
        from ..modules.select import (
            default_critical,
            default_envelope,
            substitute_pairs,
            substitute_statement,
        )
        # A substitute's row says what it stands in for (design note 88 D-88.5).
        try:
            stated = [
                f"{c.case_ref.case_id if c.case_ref else c.label} {c.label}: substitute "
                + substitute_statement(
                    c, p, alt, at, substitute_carrier(assembled, alt)).render(system)
                for c, p, alt, at in substitute_pairs(
                    default_critical(project), default_envelope(project).vn)]
        except REFUSALS:
            stated = []
        # The engine-out cases name no V-n point, so ONENGOUT pairs its own.
        from ..modules import one_engine_out as oeo
        try:
            marches = oeo.vtail_cases(project)
        except REFUSALS:       # no 23.367 condition, or one ONENGOUT refuses
            marches = []
        stated += [f"{c.case_id} {c.title}: substitute "
                   + oeo.substitute_statement(c, s).render(system)
                   for c, s in oeo.substitutes(marches)]
        # What the project leaves out, and what is then not delivered (#538).
        from ..input_statements import statement_lines
        stated += statement_lines(project)
        stated += _not_assembled_statements(doc, project, groups, assembled, record)
        stated += _wing_speed_statements(project)
        from ..modules.balance.queries import identical_load_set_statements
        stated += identical_load_set_statements(assembled)
        header += "".join(csv_text.note_block(s) for s in stated)
        # The run each case was taken from, by its number in the V-n file
        # (design note 92): the case id is the key here, the V-n case there.
        try:
            vn = default_envelope(project).vn
        except REFUSALS:
            vn = []
        if vn:
            header += csv_text.note_block(
                f"{rt.VN_CASE_COLUMN} is the Case number of the balanced flight "
                f"condition the case was taken from, the key of its row in "
                f"{VN_CONDITIONS_CSV}. The number holds within this package; "
                "across revisions of a project a run is matched on Run, Config, "
                "CG and Altitude.")
        return rt.case_index_csv_from(*groups, header_comment=header,
                                      assembled=assembled, vn=vn)

    human = ("as stated in this manifest's Units section")
    versus = (" Its rows are the component's own applied loads and are not the "
              "deck's cards: the file's header states what the deck adds.")
    _APPLIED_SET_NOTES = {
        "wing": " " + WING_ONE_SIDE + versus,
        "fuselage": " " + BODY_FREE_BODY + versus,
        "htail": versus, "vtail": versus,
    }
    solver = ("the solver channel the exported deck is written in "
              "(N, mm and N-mm in SI; lb, in and lb-in in Imperial), stated in "
              "the column headings")

    add(VN_CONDITIONS_CSV, "flight_envelope", "Balanced flight conditions (V-n)",
        "Every balanced flight condition the envelope produces, one flat row per "
        "point: the flight state and the four loads that balance it, with the "
        "case id each point was selected as. The matrix every section's critical "
        "conditions are chosen from.",
        human, lambda h: vn_conditions_csv(project, h, system=system))

    for component, step_key, appendix in _APPLIED_SETS:
        # Gear and engine rows are not re-aggregated onto the beam (note 56
        # §7b): they are at the point their Station names (#529 item 15).
        where = ("at the point the Station column names, GID blank because "
                 "no beam grid is that point"
                 if component in ("landing_gear", "engine")
                 else "at the LRA beam grids")
        add(APPLIED_CSV_NAMES[component], step_key, appendix,
            f"The {component.replace('_', ' ')} applied load set: what to apply, "
            "where, for which case, at what factor. One row per load point per "
            f"case, {where}, LIMIT throughout. This is the file a "
            "structures model is built from -- nothing in it is a running total."
            + _APPLIED_SET_NOTES.get(component, ""),
            solver,
            _applied(component))

    # Built from the live results, not from the project's persisted slices (the
    # slices on a stored project are inputs, not a run). The order is
    # the export page's -- distributions first, because first-seen defines a
    # row's flight condition.
    add(rt.CASE_INDEX_FILENAME, "", "",
        "Every load case the analysis produced, with its condition, its "
        "regulation and the factor it states and does not apply -- the index a "
        "reader traces a case id back through.",
        human, _case_index,
        # Not "section 1": these three are the document's cross-cutting tables
        # and belong to no one section. Saying where they are actually used
        # beats naming the section a "" step key happens to resolve to, which is
        # the Introduction and is not where a reader meets a case id.
        ref="every section that states a case id")
    add("safety_factors.csv", "", "",
        "The load type table: every analysis case type, the Part 23 and Part 25 "
        "paragraph it addresses, its safety factor and its source. The "
        "authority every per-case SF in this package is a view of.",
        human, lambda h: rt.safety_factors_csv(project, header_comment=h),
        ref="the SF column of every load table, and the methods statement")
    add("gear_loads.csv", "landing_loads", "",
        "The gear load report: one row per ground case per loaded wheel -- the "
        "wheels the gear applied load set holds, the port main wheel included "
        "-- stating each reaction in the manual's ground-line frame at the "
        "contact patch and in airplane axes at the point it is applied at, "
        "with the couple that carries it to the gear reference point.",
        # Written in the solver channel (N-mm in SI), like the applied sets,
        # so the manifest says so (#529 item 20).
        solver, lambda h: rt.gear_report_csv(project, h, system=system))
    return out


# --------------------------------------------------------------------------- #
# The per-module load-case files (the retiring download buttons' channel)
# --------------------------------------------------------------------------- #
def _load_case_files(doc: "OracleDocument",
                     withheld: List[WithheldFile]) -> List[DataFile]:
    """One file per module that produced a result, through the same owner.

    :func:`sloads.io.load_cases_csv` is the call the per-module CSV button made
    and the call ``cli.py`` makes, so retiring the button moves the channel and
    changes no byte of what it carried (#245 item 2). Keyed by the mapping
    :func:`~sloads.report.oracle_content.run_sections` returns, which means a
    *folded* module -- WTONECG under Weight & Mass Properties -- gets its own
    file under its own name, exactly as it had its own download block.
    """
    from .. import io as io_

    if doc.entered is None:
        return []
    out: List[DataFile] = []
    for name in sorted(doc.results):       # the steps this issue selected
        result = doc.entered_results.get(name)
        path = _path(LOAD_CASES_DIR, f"{name}.csv")
        if result is None:
            if doc.results[name] is not None:   # printed, and refused as entered
                refused = getattr(doc.entered_results, "refused", {})
                withheld.append(WithheldFile(
                    path, refused.get(name) or _why_empty(doc.entered)))
            continue
        ref = _ref(doc, name, "")
        try:
            header = data_header(doc, name=path, step_key=name, drawn_by=ref,
                                 entered=True)
            if name == "engine_mount":
                # Its scalars are about the thrust line, not the AXES stanza's
                # axes, so the file states its own senses (#529 item 16).
                from ..export.coordinates import ENGINE_MOUNT_SENSES
                header += csv_text.note_block(ENGINE_MOUNT_SENSES)
            if name in _WING_ROW_MODULES and doc.entered is not None:
                header += "".join(csv_text.note_block(line)
                                  for line in _wing_speed_statements(doc.entered))
            content = io_.load_cases_csv(result, header, system=doc.system)
        except REFUSALS as exc:       # as in ``add``
            withheld.append(WithheldFile(path, str(exc)))
            continue
        except NonFiniteValue as exc:
            raise NonFiniteValue(f"{path}: {exc}") from exc
        if not _has_rows(content):
            continue
        out.append(DataFile(
            path, content,
            contents=f"Every load case {name} produced, as the module itself "
                     "states them: one row per structural load case, or the "
                     "module's own property table where it computes no cases.",
            units="as stated in this manifest's Units section",
            summarised_in=ref))
    return out


# --------------------------------------------------------------------------- #
# The document's own tables and figures
# --------------------------------------------------------------------------- #
#: What a file whose numbers are the document's own says in the manifest's
#: ``units`` column: the package states one unit system, and these files are in
#: it. The applied sets say something else, because they are not.
_MANIFEST_UNITS = "as stated in this manifest's Units section"


def _slug(text: str) -> str:
    """A file-name stem from a printed title: lowercase, words joined by ``_``."""
    keep = [c.lower() if c.isalnum() else " " for c in text]
    return "_".join("".join(keep).split())[:60]


def _walk(section: "Section", tables: List["Table"],
          figures: List["Figure"]) -> None:
    tables.extend(section.tables)
    figures.extend(section.figures)
    for child in section.subsections:
        _walk(child, tables, figures)


def _document_files(doc: "OracleDocument") -> List[DataFile]:
    """One file per appendix table no named file carries, and one per figure."""
    from .oracle_content import appendix_heading, appendix_plan, heading

    index = {}
    for row in doc.plan:
        index[heading(row.number, row.title)] = (row.step_key,
                                                 f"section {row.number}")
    for row in appendix_plan(doc.plan):
        index[appendix_heading(row.title)] = (row.step_key,
                                              f"Appendix {row.number}")
    out: List[DataFile] = []
    seen = set()
    for section in doc.sections:
        step_key, ref = index.get(section.title, ("", section.title))
        tables: List["Table"] = []
        figures: List["Figure"] = []
        _walk(section, tables, figures)

        def keep(name: str, content: str, contents: str,
                 key: str = step_key, where: str = ref) -> None:
            if name in seen or not content:
                return
            seen.add(name)
            out.append(DataFile(
                name, data_header(doc, name=name, step_key=key,
                                  drawn_by=where, entered=False) + content,
                contents=contents, units=_MANIFEST_UNITS,
                summarised_in=where))

        # Appendix tables only. A body table is printed in the document the
        # package carries and its module file is its superset; an appendix table
        # is the deliverable itself. One that a named file already carries says
        # so and is not written twice.
        if section.title.startswith("Appendix "):
            for table in tables:
                if table.data_file:
                    continue
                keep(_path(f"{_slug(ref)}_{_slug(table.title)}.csv"),
                     table_csv(table),
                     f"{table.title} -- {ref}'s table, as its own file.")
        for figure in figures:
            if figure.data is None:
                continue
            keep(_path(FIGURES_DIR, f"{figure.key}.csv"), figure_csv(figure),
                 f'The numbers behind the figure "{figure.title}" in {ref}: one '
                 "row per plotted point, so a curve the document draws can be "
                 "read as data.")
    return out


def package_files(doc: "OracleDocument"
                  ) -> Tuple[List[DataFile], List[WithheldFile]]:
    """The files of ``data/`` in write order, and the load files it lacks."""
    withheld: List[WithheldFile] = []
    if doc.entered is None:
        return _document_files(doc), withheld
    with resolution_scope(doc.entered):
        loads = _named_files(doc, withheld) + _load_case_files(doc, withheld)
    return loads + _document_files(doc), withheld


def data_files(doc: "OracleDocument") -> List[DataFile]:
    """Every file the issue package's ``data/`` carries, in write order.

    The one entry point, and the subject of **G-OR-15** (each file states its
    own units, basis, axes, step and build) and **G-OR-17** (no orphan in
    either direction between ``data/`` and the document).
    """
    return package_files(doc)[0]


__all__ = [
    "BUILT_ON_ENTERED",
    "BUILT_ON_REDUCTION",
    "DATA_DIR",
    "FIGURES_DIR",
    "FIGURE_COLUMNS",
    "LOAD_CASES_DIR",
    "DataFile",
    "WithheldFile",
    "data_files",
    "data_header",
    "figure_csv",
    "package_files",
    "table_csv",
]

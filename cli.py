"""Command-line runner for the sloads suite.

Run one module against a project file and emit its load-case CSV (or a text
report to stdout):

    python cli.py engine examples/ga6_normal.project.json -o engine_loads.csv
    python cli.py engine examples/ga6_normal.project.json        # text to stdout
    python cli.py --list                                         # registered modules

Or export the solver deliverables. ``--export-target`` is the whole menu --
every artifact the Export & Report page writes is reachable headless, because
the concept-loads -> sbeam sizing loop is meant to be scripted.

**Note 56 cut this menu from ten targets to three** (note 67 then added ``oew``). The six that went with
D-56.2
(``wing``, ``body``, ``tail``, ``htail-span``, ``vtail-span``, ``control``)
wrote *per-component* decks: each one a separate structural model of one piece
of the airplane, sharing an ID space with the deliverable and borrowing GIDs
from it. The deliverable is the whole airplane, balanced, with aero and inertia
together -- so the per-component views were four extra model concepts to
maintain and none of them was what ships. ``balanced`` went with **D-56.8**:
the assembled deck stays inside the package as the reference resultant the LRA
transfer is checked against, and stops being a file anyone is handed.

===============  ===========================================================
target           what it writes
===============  ===========================================================
``lra``          the LRA beam model (step 12) -- node lines on the load
                 reference axes, CBAR chains, rigid posts/attachments/gear/
                 engine ties, the balanced cases' load sets transferred onto
                 the nodes. With ``--lra-import MODEL.bdf`` the loads are
                 instead transferred onto the imported model's own nodes,
                 under its GIDs (the named-node contract maps the families)
``gear``         the landing gear interface load definition (decision G-12) --
                 per case and per leg, the reaction at the tyre contact patch
                 with its strut state and ground angle, and the same reaction
                 at the gear reference point
``mass``         the CONM2/MASSSET mass model (same artifacts, same owner and
                 same names as ``--export-conm2``)
``oew``          the operating empty weight's CONM2 set -- the EMPTY and
                 MINIMUM rows less usable fuel; no payload, no fuel, no
                 MASSSET (note 67 D-67.9). The Beam Model page writes the same
                 file beside the deck
``lra_mass``     the airplane's mass distributed on the LRA beam's own grids,
                 one MASSSET per payload case over the operating empty weight
                 (note 86). Included last after the ``lra`` deck, it gives that
                 beam the masses its loads were computed with
===============  ===========================================================

There is no default target any more: ``wing`` was the default because it was
the first thing the bridge could write, and a menu whose default has been
deleted should ask rather than guess.

    python cli.py --export-sbeam out --export-target lra examples/ga6_normal.project.json
    python cli.py --export-conm2 out examples/ga6_normal.project.json

Or render the **technical report** (note 44) -- the controlling document of a
loads deliverable. The ``.tex`` is always written; ask for a ``.pdf`` path and it
is compiled too, when a TeX engine is on ``PATH``:

    python cli.py --report out.tex examples/ga6_normal.project.json
    python cli.py --report out.pdf examples/ga6_normal.project.json --units si

Output units follow ``--units imperial|si`` (default: the project's own
preference, else Imperial). An sbeam deck is written in the **solver** unit set,
which in SI is N / mm / N*mm / MPa -- consistent by construction, unlike the
N*m a report uses (M4-20 D-19).

**Every file written here carries the Step G8.3 methods & limitations stamp**
(``#`` on a CSV, ``$`` on a deck), exactly as the GUI bundle does: a headless
export states its LIMIT basis and the factor it did not apply, its category and
its approved corrections in-band, so a file forwarded on its own is still
self-describing (L-8g; note 49 OR-116). The pair is built by
:func:`sloads.report.bundle_stamps`, the owner the GUI calls too.

**Error contract** (one, for every export route): an absent input slice or an
invalid input is reported as ``error: <message>`` on stderr with exit status 1 --
never a traceback, and never a silently empty artifact. The one deliberate
exception is the ``control`` target, where an *absent* control-surface slice
(``MissingInputError``) skips that surface, because the three surfaces are
independent; an *invalid* one still fails the run, and a target where every
surface is absent fails too.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from sloads import MissingInputError, io, registry
from sloads.export import deliverables
from sloads.export.deliverables import deliverable_path
from sloads.field_registry import refuse_never_zero
from sloads.report import bundle_stamps, module_text_report, text_report
from sloads.units import UnitSystem, convert_results, unit_system_from

#: Every headless export target, in the order the module docstring lists them.
#: This tuple is the deliverable menu -- review F-D1 was that the menu and the
#: deliverable set had diverged, so a test pins them together rather than a
#: comment asking future readers to keep them in step.
#:
#: **Ten to three** (note 56 D-56.2, then D-56.8). ``wing``, ``body``, ``tail``,
#: ``htail-span``, ``vtail-span`` and ``control`` wrote the per-component solver
#: decks, which are deleted: they were parallel model concepts sharing an ID
#: space with the deliverable, and none of them was the deliverable. ``balanced``
#: went with D-56.8 -- the assembled deck stays as an internal producer and stops
#: being a file anyone is handed.
#:
#: The note's own summary says this tuple goes to ``("lra", "mass")``. It goes to
#: three, not two, and the difference is deliberate: ``gear`` survives because
#: D-56.1 -- the same note -- reclassified the gear interface report as a
#: **document**, not a deck, and moved it to ``report.tables``; it ships in the
#: bundle and this is the only headless route to it. Dropping it on the strength
#: of a count would remove a live deliverable ahead of its replacement, which is
#: #245's channel and not this note's. ``oew`` joined at note 67 D-67.9, so the
#: page's second file has a headless route too (gate 1), and ``lra_mass`` at note
#: 86 for the same reason.
EXPORT_TARGETS = ("gear", "mass", "lra", "oew", "lra_mass")


def resolve_units(project, flag=None) -> UnitSystem:
    """The unit system this run's output is rendered in.

    Resolution order, highest first: the ``--units`` flag, the project's own
    ``unit_system`` preference, then Imperial. A run with no flag and a project
    that never chose reproduces today's output exactly.
    """
    if flag:
        return unit_system_from(flag)
    return unit_system_from(getattr(project, "unit_system", None))


def _export_conm2(project, prefix: str,
                  system: UnitSystem = UnitSystem.IMPERIAL,
                  bdf_stamp: str = "") -> int:
    """Write the CONM2/MASSSET mass model (plan 12 C-4).

    Three artifacts, and the split matters: the **fragment** is the mass model
    alone, for pasting into a model that already has the nodes; the **check
    deck** is self-contained and runnable (MASSSET + GRAV, and deliberately no
    load cards at all); the **inertia-only** file is sloads' own contribution,
    for comparing against what sbeam recovers -- never for applying.

    ``system`` is resolved once and passed to every writer, so the files of one
    export cannot disagree about their units (D-19), and ``bdf_stamp`` likewise
    so all three state one basis.

    A project with no weight database raises (caught by ``main``'s one error
    contract); a project that has one but from which no payload case is
    derivable still gets its fragment, with the two per-case artifacts reported
    as absent by name -- an unbuildable check deck is a fact about the data, not
    a failed run.
    """
    from sloads.export import mass_cards as mc

    fragment = mc.conm2_fragment(project, header_comment=bdf_stamp, system=system)

    label = "Imperial" if system == UnitSystem.IMPERIAL else "SI"
    written = []
    path = deliverable_path(prefix, "mass")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(fragment)
    written.append(path)

    # ``inertia_only`` retired with note 56 D-56.7: it cross-checked sloads'
    # reduction of a mass to a beam station, and D-56.6 leaves no reduction.
    for name, build in (("mass_check", mc.mass_check_deck),):
        try:
            text = build(project, header_comment=bdf_stamp, system=system)
        except ValueError as exc:
            print(f"note: no {name} deck -- {exc}", file=sys.stderr)
            continue
        path = deliverable_path(prefix, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        written.append(path)

    _, loadings = mc.mass_cards(project)
    print(f"Wrote {', '.join(written)} ({label}; "
          f"{len(loadings)} derivable payload case(s))")
    return 0


def _export_sbeam(project, prefix: str, target: str,
                  system: UnitSystem = UnitSystem.IMPERIAL,
                  csv_stamp: str = "", bdf_stamp: str = "",
                  lra_import: str = "") -> int:
    """Build the loads for ``target`` and write the sbeam export artifacts.

    ``system`` is resolved once here and passed to every writer, so the files of
    one export cannot disagree with each other about their units (M4-20 D-19);
    ``csv_stamp``/``bdf_stamp`` ride along for the same reason (G8.3).

    Nothing here catches an exception: an absent or invalid input reaches
    ``main``'s single error contract.
    """
    from sloads.report import tables as rt

    if target == "gear":
        # The gear report needs LANDLOAD output and gear geometry and **no mass
        # model**, so it reaches airplanes the assembled ground cases do not --
        # which is why it is its own target rather than a file the balanced
        # target happens to drop beside its deck.
        csv_path = deliverable_path(prefix, "gear")
        rt.write_gear_report_csv(project, csv_path, header_comment=csv_stamp,
                                 system=system)
        rows = rt.gear_report_rows(project)
        print(f"Wrote {len(rows)} gear interface load row(s) to: {csv_path}")
        return 0

    if target in ("oew", "lra_mass"):
        # The Beam Model page's mass files, through the same render and write
        # (note 67 D-67.9, gate 1; note 86). Rendered before any file opens.
        path, = deliverables.write_set(deliverables.render_set(
            project, prefix, (target,), system=system, header_comment=bdf_stamp))
        what = ("the operating empty weight's mass set" if target == "oew"
                else "the distributed mass on the LRA beam's grids")
        print(f"Wrote {what} to: {path}")
        return 0

    if target == "lra":
        # The third deliverable (note 24 R-1). A missing datum raises
        # LraRefusal (a ValueError), which main's one error contract reports
        # as ``error: <the datum>`` -- a refused model is a stated absence,
        # never a traceback and never an empty file.
        if lra_import:
            from sloads.export.lra_import import write_lra_loads_on_imported_model

            out_path = deliverable_path(prefix, "lra_import")
            write_lra_loads_on_imported_model(project, lra_import, out_path,
                                              header_comment=bdf_stamp,
                                              system=system)
            print(f"Wrote balanced-case loads on the imported model "
                  f"{lra_import} to: {out_path}")
            return 0
        # The same render and write the Beam Model page calls (note 67 gate 1).
        bdf_path, = deliverables.write_set(deliverables.render_set(
            project, prefix, ("lra",), system=system, header_comment=bdf_stamp))
        print(f"Wrote the LRA beam model to: {bdf_path}")
        # A family an absent input emptied is said here as well as in the deck (#523).
        for sentence in deliverables.families_without_input(project):
            print(f"warning: {sentence}", file=sys.stderr)
        return 0

    raise MissingInputError(
        f"unknown export target {target!r} -- expected one of "
        + ", ".join(EXPORT_TARGETS))


def _write_report(project, path: str, system: UnitSystem, generated: str = "") -> int:
    """Render the report to ``path`` (``.tex``, or ``.pdf`` to compile it).

    The ``.tex`` is the primary artifact and is written in both cases (beside the
    PDF), per decision G8-1: a machine with no TeX engine still gets the complete
    document source. ``generated`` is passed through so the caller owns the
    timestamp -- the renderer never reads the clock.

    **It rendered the summary report until #270**, which deleted that document
    with the front-end that downloaded it (note 57 D-57.6, note 60 D-60.11). This
    flag is the headless half of the Report page and now renders what that page
    renders: the document alone, not the issue package the page writes around it,
    because a package is a directory the caller chose and this is a path they
    named. The spec is the default one -- the controlled-document fields a
    signatory fills in are the page's business, and an unsigned document says so
    on its own cover.
    """
    import dataclasses

    from sloads.models.report import default_spec
    from sloads.report.oracle_content import build_oracle_document
    from sloads.report.oracle_latex import render_oracle_document

    # ``--units`` is the bundle's system and the document is part of the bundle,
    # so it is the spec's too (OR-20 keeps the two fields distinct because the
    # GUI's sidebar toggle governs the pages rather than the document; headless
    # there is no sidebar, and one flag means one system).
    spec = dataclasses.replace(default_spec(), unit_system=system,
                               issue_date=generated)
    # Design note 93 D-93.3: the printed report is a delivery. The document
    # builder itself still builds over a blank record, each gap stated (G-OR-7).
    try:
        refuse_never_zero(project)
    except ValueError as exc:
        raise _InputError(str(exc)) from exc
    tex = render_oracle_document(build_oracle_document(project, spec))
    tex_path = path[:-4] + ".tex" if path.lower().endswith(".pdf") else path
    with open(tex_path, "w", encoding="utf-8") as fh:
        fh.write(tex)
    print(f"Wrote {tex_path}")
    if not path.lower().endswith(".pdf"):
        return 0

    from sloads.export.pdf import compile_pdf

    result = compile_pdf(tex)
    if not result.ok:
        print(f"PDF not produced: {result.log}", file=sys.stderr)
        return 1
    with open(path, "wb") as fh:
        fh.write(result.pdf)
    print(f"Wrote {path} ({len(result.pdf)} bytes, {result.engine})")
    return 0


class _InputError(Exception):
    """An input the CLI cannot read. Rendered by :func:`main` as ``error: …``."""


def _load(path: str):
    """``io.load_project`` under the CLI's one error contract (review m2).

    Every route loaded the project *outside* its ``try``, so the contract held
    for everything the analysis could refuse and not for the one thing every
    route does first: a file that is missing, unreadable or not JSON came out as
    a traceback. Found at #270, when ``--report`` gained the guard the other
    routes already had and the malformed-project case failed on all four (rule
    4: the fix sweeps the class it was found in).
    """
    try:
        return io.load_project(path)
    except (OSError, ValueError) as exc:
        raise _InputError(str(exc)) from exc


def main(argv=None) -> int:
    """The one error contract, in one place (review m2): an input this CLI
    cannot read is one ``error:`` line on stderr and status 1, on every
    route, never a traceback."""
    try:
        return _run(argv)
    except _InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


#: The files ``sloads assess`` writes into its folder (design note 92 D-92.8).
ASSESSMENT_FILES = ("assessment_cases.csv", "assessment_wing_loads.csv", "assessment_lra.bdf")


def _assess(argv) -> int:
    """``sloads assess <project> <case-set> -o <folder>`` (design note 92 D-92.8):
    run a set of stated flight cases through the released chain and write the
    case table, the wing loads and the LRA deck, each headed not released."""
    from sloads import assessment

    parser = argparse.ArgumentParser(
        prog="sloads assess",
        description="Run a case set of stated flight cases: the case table, the wing "
                    "loads and an LRA deck, headed assessment, not released.")
    parser.add_argument("project", help="path to project.json")
    parser.add_argument("case_set", help="path to the case set: a JSON list of cases, each "
                        "stating " + ", ".join(assessment.FIELDS))
    parser.add_argument("-o", "--output", required=True, metavar="FOLDER",
                        help="the folder the three files are written into (created)")
    parser.add_argument("--generated", metavar="STAMP", default="",
                        help="the generation timestamp stated in each file")
    args = parser.parse_args(argv)
    project = _load(args.project)
    try:
        with open(args.case_set, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        raise _InputError(f"{args.case_set}: {exc}") from exc
    try:
        csv_stamp, bdf_stamp = bundle_stamps(project, UnitSystem.IMPERIAL, args.generated)
        result = assessment.run_assessment(project, assessment.cases_from_data(data))
        texts = (assessment.cases_csv(result, csv_stamp),
                 assessment.wing_loads_csv(result, csv_stamp),
                 assessment.deck_text(result, bdf_stamp))
    except (MissingInputError, ValueError) as exc:
        raise _InputError(str(exc)) from exc
    try:
        os.makedirs(args.output, exist_ok=True)
        for name, text in zip(ASSESSMENT_FILES, texts):
            path = os.path.join(args.output, name)
            with open(path, "w", encoding="utf-8", newline="") as fh:
                fh.write(text)
            print(f"wrote {path}")
    except OSError as exc:
        raise _InputError(f"{args.output}: {exc}") from exc
    return 0


def _run(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["assess"]:
        return _assess(argv[1:])
    parser = argparse.ArgumentParser(
        description="Run a sloads module on a project.",
        epilog="A case of your own: 'sloads assess <project.json> <case-set.json> "
               "-o <folder>' runs stated flight cases (see 'sloads assess --help').")
    parser.add_argument("module", nargs="?", help="module name, e.g. 'engine'")
    parser.add_argument("project", nargs="?", help="path to project.json")
    parser.add_argument("-o", "--output", help="write load-case CSV to this path")
    parser.add_argument("--list", action="store_true", help="list registered modules and exit")
    parser.add_argument(
        "--export-sbeam", metavar="PREFIX",
        help="export loads to sbeam files prefixed with PREFIX; which loads is "
             "--export-target, which is required. PROJECT is then the second "
             "positional argument",
    )
    parser.add_argument(
        "--export-target",
        choices=EXPORT_TARGETS,
        default="lra",
        help="with --export-sbeam, which deliverable to export (default: lra). "
             "'lra' is the LRA beam model (step 12) -- the primary deliverable; "
             "'gear' is the landing gear interface load definition; 'mass' is "
             "the CONM2/MASSSET model, identical to --export-conm2",
    )
    parser.add_argument(
        "--lra-import", metavar="MODEL_BDF", default="",
        help="with --export-target lra: transfer the balanced-case loads onto "
             "this external GRID/CBAR beam model instead of the "
             "geometry-derived one -- the imported node line becomes the LRA "
             "and the cards are written under its own GIDs (the $ SLOADS-NODE "
             "named-node contract maps the families; nearest-node is the "
             "marked-assumed fallback)",
    )
    parser.add_argument(
        "--report", metavar="PATH",
        help="render the technical report to PATH (.tex; a .pdf path "
             "also compiles it when a TeX engine is available). PROJECT is then "
             "the second positional argument",
    )
    parser.add_argument(
        "--generated", metavar="STAMP", default="",
        help="the generation timestamp printed on the report title page and in "
             "every export's methods stamp (supplied by the caller so two runs "
             "stay byte-identical; omitted by default)",
    )
    parser.add_argument(
        "--export-conm2", metavar="PREFIX",
        help="write the CONM2/MASSSET mass model: PREFIX_mass.bdf (the model "
             "entire -- GRID at each item's CG + CONM2 + MASSSET) and "
             "PREFIX_mass_check.bdf (the same with case control and GRAV)",
    )
    parser.add_argument(
        "--units", choices=("imperial", "si"), default=None,
        help="unit system for the output; overrides the project's own preference "
             "for this run (default: the project's, else imperial)",
    )
    args = parser.parse_args(argv)

    if args.list:
        print("\n".join(registry.available()) or "(none registered)")
        return 0

    # --export-sbeam takes the project from the first positional (module slot) so
    # the module name is not required for an export-only run.
    if args.export_sbeam:
        project_path = args.module or args.project
        if not project_path:
            parser.error("--export-sbeam requires a project.json path")
        project = _load(project_path)
        system = resolve_units(project, args.units)
        # One error contract for every export route (review m2): an absent or
        # invalid input is a one-line `error:` on stderr and status 1, never a
        # traceback. The routes themselves catch nothing. The stamps are inside
        # the try: an invalid certification basis refuses there (note 80).
        try:
            refuse_never_zero(project)   # design note 93 D-93.3: every export is a delivery
            csv_stamp, bdf_stamp = bundle_stamps(project, system, args.generated)
            if args.export_target == "mass":
                return _export_conm2(project, args.export_sbeam, system, bdf_stamp)
            return _export_sbeam(project, args.export_sbeam,
                                 args.export_target,
                                 system, csv_stamp, bdf_stamp,
                                 lra_import=args.lra_import)
        except ValueError as exc:      # MissingInputError included -- it subclasses
            print(f"error: {exc}", file=sys.stderr)
            return 1

    # --export-conm2 follows --export-sbeam's shape: project from the first
    # positional, no module name needed. It is the same owner (and the same file
    # names) as `--export-target mass`; both spellings are kept because this one
    # shipped first.
    if args.export_conm2:
        project_path = args.module or args.project
        if not project_path:
            parser.error("--export-conm2 requires a project.json path")
        project = _load(project_path)
        system = resolve_units(project, args.units)
        try:
            refuse_never_zero(project)   # design note 93 D-93.3
            _, bdf_stamp = bundle_stamps(project, system, args.generated)
            return _export_conm2(project, args.export_conm2, system, bdf_stamp)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

    # --report likewise takes the project from the first positional, so no module
    # name is needed for a report-only run.
    if args.report:
        project_path = args.module or args.project
        if not project_path:
            parser.error("--report requires a project.json path")
        project = _load(project_path)
        return _write_report(project, args.report,
                             resolve_units(project, args.units), args.generated)

    if not args.module or not args.project:
        parser.error("module and project are required (or use --list / "
                     "--export-sbeam / --report)")

    try:
        run = registry.get(args.module)
    except KeyError as exc:
        parser.error(str(exc))

    project = _load(args.project)
    try:
        result = run(project)
    except ValueError as exc:          # same one contract as the export routes
        print(f"error: {exc}", file=sys.stderr)
        return 1
    system = resolve_units(project, args.units)
    # The two text reports take *converted* results plus a display label; the CSV
    # writer converts internally (M4-20 step 3), so it gets the raw results and
    # the system -- handing it ``conditions`` would be a double conversion.
    # All three render on the LIMIT channel (design note 48, OR-76/OR-79): the
    # CLI's per-module output is an analysis surface, so it states the calc's own
    # loads and names the factor without applying it -- as every delivered file
    # does since note 49 OR-116, the deck and the technical report included.
    conditions = convert_results(result.conditions, system)
    label = "Imperial" if system == UnitSystem.IMPERIAL else "SI"

    if args.output:
        # A downloaded CSV leaves the tool, so it owes the same G8.3 basis
        # statement the GUI's does -- the text report to stdout does not, being
        # a terminal view rather than an artifact.
        csv_stamp, _ = bundle_stamps(project, system, args.generated)
        io.write_load_cases_csv(result.conditions, args.output,
                                header_comment=csv_stamp, system=system)
        print(f"Wrote {len(conditions)} condition(s) to {args.output} ({label})")
    elif args.module == "engine" and project.engine is not None:
        print(text_report(project.engine, conditions, unit_system=label))
    else:
        print(module_text_report(result.module, conditions))

    return 0


if __name__ == "__main__":
    sys.exit(main())

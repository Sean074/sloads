"""The oracle technical report's content model (design note 44, §3 gates).

Assertions here are made against the **content model**, never by matching LaTeX
strings, for OR-6's reason: the document must be checkable independently of how
it is typeset, and a test that greps the ``.tex`` passes for the wrong reasons as
soon as the renderer changes a brace.

Gates covered: G-OR-2 (the derived section set), G-OR-6 (no concept content),
G-OR-7 (a half-filled project still yields a complete document), G-OR-10 (no
metadata reaches a number), G-OR-12 (the unit owner) and G-OR-18 (the gap states
stay distinguishable).
"""

import ast
import dataclasses
import datetime
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sloads import (
    io,
    registry,
)
from sloads import workflow as wf
from sloads.cg_cases import flight_case_ids
from sloads.derived_geometry import mac_reference, station_to_pct_mac
from sloads.field_registry import reduce_to_oracle_inputs
from sloads.models import (
    MissingInputError,
    Project,
)
from sloads.models.report import ReportSpec, SignatureRow
from sloads.report import content
from sloads.report import oracle_content as oc
from sloads.report import oracle_latex as ol
from sloads.report import oracle_sections as osec
from sloads.report.plots_tex import figure_body_tex
from sloads.report.render import format_value
from sloads.units import UnitSystem
from helpers import APPTEST_TIMEOUT_S  # noqa: E402

_EXAMPLES = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
_GA = os.path.join(_EXAMPLES, "ga6_normal.project.json")
_TWIN = os.path.join(_EXAMPLES, "baron_58.project.json")
_CONCEPT = os.path.join(_EXAMPLES, "concept_regional_jet.project.json")

_SOURCES = ("sloads/report/oracle_content.py", "sloads/report/oracle_latex.py",
            "sloads/report/oracle_package.py",
            "sloads/report/oracle_sections.py")


def _spec(**kwargs) -> ReportSpec:
    base = dict(title="FAR 23 Structural Design Loads", report_number="LR-0142",
                revision="B", abstract="An abstract.")
    base.update(kwargs)
    return ReportSpec(**base)


def _doc(path=_GA, spec=None, **kwargs):
    return oc.build_oracle_document(io.load_project(path), spec or _spec(),
                                    **kwargs)


def _flat(sections):
    """Every section of the document, subsections in place, depth-first.

    The document is a tree from iteration 2 on (section 2 groups four steps as
    subsections), while the plan stays a flat list of rows. Every test that pairs
    them flattens through here rather than each growing its own walk.
    """
    out = []
    for section in sections:
        out.append(section)
        out.extend(_flat(section.subsections))
    return out


def _section_keys(steps):
    """Every *section* key the plan will carry, splits expanded (OR-129)."""
    out = []
    for step in steps:
        splits = oc.splits_for(step.key)
        out.extend([s.key for s in splits] if splits else [step.key])
    return out


# --------------------------------------------------------------------------- #
# G-OR-2 -- the section set is derived, both directions
# --------------------------------------------------------------------------- #
def test_every_result_producing_oracle_step_is_covered_exactly_once():
    """G-OR-2 as amended by OR-129: one step, one declared *partition*.

    The original rule was one step, one section, asserted as list equality
    against ``oracle_steps()``. ``tail_loads`` broke it: TAILDIST publishes
    conditions for the horizontal and the vertical surface, and OR-128 prints
    them as two sections because an analyst reads by surface. So the rule
    becomes coverage rather than identity -- every result-producing step is
    covered by exactly one partition of sections, in workflow order -- and it is
    still asserted in both directions, which is the half that matters.

    It holds from the first commit rather than the last, which is what OR-32's
    third state buys: a section with no builder still *exists*, saying it is not
    implemented.
    """
    plan = oc.section_plan(io.load_project(_GA), _spec())
    keys = [entry.step_key for entry in plan if entry.step_key]
    assert len(keys) == len(set(keys)), "a section key is used twice"

    # Forward: every step maps to at least one section, splits expanded in place.
    expected = []
    for step in wf.oracle_steps():
        if not step.module:
            continue
        splits = oc.splits_for(step.key)
        expected.extend([s.key for s in splits] if splits else [step.key])
    assert keys == expected, "the analysis body is not oracle_steps() in order"

    # Backward: every section names a step that exists, and a split step is
    # never *also* printed as a section of its own.
    step_keys = {s.key for s in wf.oracle_steps() if s.module}
    for key in keys:
        split = oc.split_for(key)
        assert (split.step_key if split else key) in step_keys, key
        if split is None:
            assert not oc.splits_for(key), f"{key} is split and printed whole"


def test_an_input_only_step_gets_no_analysis_section():
    """A step that produces no result has nothing to report on.

    ``aero_coefficients`` is an oracle *page* (it feeds two modules) but not an
    analysis section, and a section set that included it would promise a result
    the analysis never produces.
    """
    input_only = [s.key for s in wf.oracle_steps() if not s.module]
    assert input_only, "the fixture for this rule has gone; check oracle_steps()"
    plan_keys = {e.step_key for e in oc.section_plan(io.load_project(_GA), _spec())}
    assert not (set(input_only) & plan_keys)


def test_every_cross_reference_names_a_key_the_full_plan_carries():
    """A ref key no plan row can ever match is a false claim, not a gap (#230).

    ``NOT_CARRIED`` was written for genuinely deselected or unbuilt targets. A
    key that never existed in the plan ("flight_envelope_cases") or was retired
    by a refactor ("tail_loads", OR-129) degrades to the same sentence, so every
    issue of every report told the reader content was missing that it carries.
    The sweep resolves literal keys, module-level constants and the declared
    composer, and **fails on an argument it cannot resolve**, so a new call
    site cannot opt out by indirection.
    """
    import inspect

    from sloads.report import oracle_package as opack

    valid = {e.step_key for e in oc.section_plan(io.load_project(_GA), _spec())}
    # The one dynamic composer: its whole range must be plan keys, after which
    # a call to it with a non-literal component is known good.
    composers = {"_tail_section_key"}
    for split in oc.SECTION_SPLITS:
        assert osec._tail_section_key(split.component) in valid

    checked = 0
    for module in (osec, opack):
        tree = ast.parse(inspect.getsource(module))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = (node.func.id if isinstance(node.func, ast.Name) else
                    node.func.attr if isinstance(node.func, ast.Attribute)
                    else "")
            if name not in ("section_ref", "subsection_ref"):
                continue
            assert len(node.args) >= 2, (
                f"{module.__name__}:{node.lineno} passes no key")
            arg = node.args[1]
            checked += 1
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                key = arg.value
            elif isinstance(arg, ast.Name):
                key = getattr(module, arg.id, None)
            elif (isinstance(arg, ast.Call) and isinstance(arg.func, ast.Name)
                    and arg.func.id in composers):
                continue  # range verified above
            else:
                key = None
            assert isinstance(key, str), (
                f"{module.__name__}:{node.lineno} passes a key this sweep "
                "cannot resolve; use a literal, a module constant, or a "
                "declared composer")
            assert key in valid, (
                f"{module.__name__}:{node.lineno} references {key!r}, which "
                "no row of the full plan carries -- the reader would be told "
                "the content is 'in a section this issue does not carry'")
    assert checked > 20, "the sweep stopped finding the call sites"


@pytest.mark.parametrize("path", [_GA, _TWIN])
def test_a_full_build_never_claims_its_own_content_is_missing(path):
    """The runtime half of the #230 guard, on both shipped examples.

    With nothing deselected every section renders, so every cross-reference
    must resolve to a number: a surviving ``NOT_CARRIED`` in a full build is a
    dangling key reached through a path the static sweep could not resolve.
    """
    doc = _doc(path)
    for section in _flat(doc.sections):
        for paragraph in section.body:
            assert oc.NOT_CARRIED not in paragraph, (section.title, paragraph)
        for table in section.tables:
            assert oc.NOT_CARRIED not in (table.note or ""), table.title


def test_section_numbers_come_from_the_owner_not_from_literals():
    """Numbering moves when a section is inserted above it (review F-R2).

    Asserted by construction: the front matter's length is what offsets the body,
    so a document that grew a front section renumbers rather than misreferencing.
    """
    plan = oc.section_plan(io.load_project(_GA), _spec())
    numbers = [e.number for e in plan if e.number]

    # Top-level numbers run 1..N with no hole...
    top = [n for n in numbers if "." not in n]
    assert top == [str(i + 1) for i in range(len(top))]
    first_body = plan[len(oc.FRONT_SECTIONS)]
    assert first_body.number == str(len(oc.FRONT_SECTIONS) + 1)

    # ...and every subsection is its own parent's next child, in order. Asserted
    # against `subsection_number` rather than against "2.1", so the scheme has
    # one owner here as well as in the code.
    seen = {}
    for number in numbers:
        parent, _, _child = number.rpartition(".")
        if not parent:
            continue
        index = seen.get(parent, 0)
        assert number == oc.subsection_number(parent, index), (
            f"{number} is not child {index} of {parent}")
        seen[parent] = index + 1
        assert parent in numbers, f"{number} has no parent section"


# --------------------------------------------------------------------------- #
# G-OR-18 -- the three gap states stay apart (OR-32)
# --------------------------------------------------------------------------- #
def test_the_gap_states_have_distinct_wording():
    """Each state says whose decision produced the gap; none may borrow another's
    wording, or the document asserts something untrue about the reader's data or
    about a colleague's editorial choice.

    **Both halves are checked, and the lead is the half that matters.** The first
    build of this document gave all three states distinct sentences and then
    printed every one of them under a bold "Not analysed" -- absence's wording --
    because that lead was hard-coded in the renderer. A reader skimming the
    document sees the lead and nothing else.
    """
    leads = [lead for lead, _text in oc.STATE_TEXT.values()]
    reasons = list(oc.STATE_REASON.values())
    assert len(leads) == len(set(leads)), f"two states share a lead: {leads}"
    assert len(reasons) == len(set(reasons))
    assert all(lead.strip() and text.strip()
               for lead, text in oc.STATE_TEXT.values())
    # The renderer prints the sentence after the bold lead and a full stop, so
    # a lower-case first word reads as a typesetting fault -- which is how it
    # reached the page: the sentences were written to follow a colon.
    for state, (_lead, text) in oc.STATE_TEXT.items():
        assert text[0].isupper(), (
            f"{state.value}'s sentence follows a full stop and must open a "
            f"sentence: {text!r}")


def test_the_default_introduction_claims_nothing_about_omitted_sections():
    """Deselection is silent now, so the introduction must not promise a list.

    Its predecessor said sections not carried were "listed on the title page",
    kept saying it after they moved to the introduction, and would have kept
    saying it after they stopped being printed at all -- a cross-reference a
    reader follows and finds nothing at. The text is the author's to edit, so
    what is guarded is the *default* the generator ships.
    """
    default = oc.default_introduction().lower()
    # Narrowly the *omission* claim. The airplane really is identified on the
    # title page, so banning that phrase outright would be wrong -- it is the
    # promise of a list of what is missing that has nothing left to point at.
    for claim in ("listed at the end", "does not carry", "not carried",
                  "silently omitted", "reduced document"):
        assert claim not in default, (
            f"the default introduction still promises {claim!r}, which no "
            "longer appears anywhere in the document")


def test_each_gap_state_renders_under_its_own_lead():
    """The end of that story: what the reader actually sees on the page.

    Asserted through the rendered ``.tex`` rather than the model, because the
    defect lived entirely in the renderer -- the model was already right.
    """
    step = oc.analysis_steps()[1]
    # EXCLUDED is not here: a deselected section is not printed at all, so it
    # has no rendered lead to be distinct from (owner's decision, 2026-08-30).
    #
    # NOT_IMPLEMENTED is **constructed**, not borrowed. It used to be read off a
    # shipped document, which carried an instance for free: the reserved
    # Appendix A input-echo slot. Note 44 §22 built the last analysis section and
    # §23 (OR-194) filled that last reserved slot, so no document sloads produces
    # has an unbuilt part any more -- which is the milestone, not a reason to
    # stop asserting the state renders. A project with everything present and
    # nothing implemented is the state's own cause, stated directly.
    cases = {
        oc.SectionState.NOT_IMPLEMENTED: oc.build_oracle_document(
            io.load_project(_GA), _spec(), implemented=frozenset()),
        oc.SectionState.ABSENT: oc.build_oracle_document(
            Project(), _spec(), implemented=frozenset({step.key})),
    }
    seen = {}
    for state, doc in cases.items():
        lead = oc.STATE_TEXT[state][0]
        tex = ol.render_oracle_document(doc)
        assert "\\textbf{" + lead + ".}" in tex, (
            f"{state.value} does not render under its own lead")
        seen[state] = lead
    # ...and no state's rendered lead is another's.
    assert len(set(seen.values())) == len(seen)


def test_deselection_is_decided_before_every_other_state():
    """Deselection outranks the rest, because it is the one that stops printing.

    Once a section is not printed there is no reader to owe a reason to, so the
    other three states have nothing to say about it. Before the 2026-08-30
    change this ordering was the opposite way round -- NOT_IMPLEMENTED first --
    and it mattered then because an excluded section still appeared.
    """
    steps = oc.analysis_steps()
    # Sections are deselected by *section* key, which for a split step is the
    # split's and not the step's (OR-129) -- so an analyst can drop the vertical
    # tail and keep the horizontal one.
    spec = _spec(excluded_steps=tuple(_section_keys(steps)))
    # Every state's cause is present at once: nothing implemented, no inputs,
    # and everything deselected.
    plan = oc.section_plan(Project(name="barely started"), spec)
    body = [e for e in plan if e.step_key]
    assert body and all(e.state is oc.SectionState.EXCLUDED for e in body)
    # The choice is still visible to the preflight, which is what the column
    # exists for -- the state hides the section, not the author's decision.
    assert all(e.selected is False for e in body)


def test_among_printed_sections_not_implemented_outranks_absence():
    """A section the tool cannot build must not claim the reader's inputs are
    missing. Once every section is implemented this ordering stops mattering,
    which is the point at which ABSENT is the only one left."""
    # The subject is any unsplit step that *declares inputs* -- implemented or
    # not -- and both states are produced by varying ``implemented`` rather than
    # by finding a step that happens to be unbuilt. The search used to require an
    # unimplemented one and ran dry the day Section 11 shipped: the only
    # unimplemented step left is Landing Gear Loads, which declares no
    # ``requires``, so it is INCLUDED on an empty project and can demonstrate
    # neither state. Toggling the set is what the test is actually about.
    step = next((s for s in oc.analysis_steps()
                 if s.requires and not oc.splits_for(s.key)), None)
    assert step is not None, "no analysis step declares inputs"
    empty = Project(name="empty")
    unbuilt = oc.section_plan(empty, _spec(), implemented=frozenset())
    assert next(e for e in unbuilt if e.step_key == step.key).state \
        is oc.SectionState.NOT_IMPLEMENTED
    built = oc.section_plan(empty, _spec(), implemented=frozenset({step.key}))
    entry = next(e for e in built if e.step_key == step.key)
    assert entry.state is oc.SectionState.ABSENT
    assert entry.inputs_present is False


def test_an_empty_required_collection_is_absent_not_present():
    """A slice that defaults to ``[]`` is not the same as a slice that is filled.

    ``engines`` is a list with an empty default, so a bare ``is not None`` test
    reported a project with no engine at all as carrying its engine inputs.
    Nothing printed wrongly while the sections that require it were unbuilt --
    NOT_IMPLEMENTED outranks ABSENT (OR-32) -- but the day one of them ships it
    would have told a reader their section was analysed when the analysis had
    nothing to run on. Found when sections 7-9 shipped and the step
    :func:`test_among_printed_sections_not_implemented_outranks_absence` picks
    changed under it (note 44 §19, `CLAUDE.md` rule 4).
    """
    step = next(s for s in oc.analysis_steps() if "engines" in s.requires)
    empty = oc.section_plan(Project(name="no engines"), _spec(),
                            implemented=frozenset({step.key}))
    entry = next(e for e in empty if e.step_key == step.key)
    assert entry.inputs_present is False
    assert entry.state is oc.SectionState.ABSENT


def test_a_deselected_section_is_omitted_entirely_and_numbering_closes_up():
    """A deselected section is not printed, and leaves no gap behind it.

    This **reverses** OR-19 and the filtered-export rule ``ORACLE_REPORT.md``
    inherits from ``SUMMARY_REPORT.md`` §3.4 (owner's decision, 2026-08-30):
    deselection is now silent. Recorded as a deviation in `ORACLE_REPORT.md` §3
    rather than by editing `SUMMARY_REPORT.md`, which governs a different
    document.

    The numbering half is the part that bites: sections are numbered by
    position among those that *render*, so dropping one must renumber the rest.
    Numbering by workflow position would leave a hole in the printed sequence
    and every reference after it would name the wrong section.
    """
    step = oc.analysis_steps()[0]
    doc = _doc(spec=_spec(excluded_steps=(step.key,)),
               implemented=frozenset({step.key}))
    title = oc.document_title(step)
    titles = [section.title for section in _flat(doc.sections)]
    assert not any(title in heading for heading in titles), (
        "a deselected section was printed")
    tex = ol.render_oracle_document(doc)
    assert "excluded by user selection" not in tex.lower()

    # The printed numbers close up at both levels: top-level 1..N with no hole,
    # and each group's surviving members renumbered from .1 -- the deselected
    # step here is a group member, so it is the sibling renumbering that bites.
    numbers = [e.number for e in doc.plan if e.number]
    top = [int(n) for n in numbers if "." not in n]
    assert top == list(range(1, len(top) + 1)), (
        f"deselection left a hole in the section numbering: {numbers}")
    for parent in top:
        children = [n for n in numbers if n.startswith(f"{parent}.")]
        assert children == [oc.subsection_number(str(parent), i)
                            for i in range(len(children))], (
            f"deselection left a hole under section {parent}: {children}")
    assert _plan_sections(doc) == numbers
    # The excluded step keeps its plan row, so the page's preflight can still
    # show the author that their choice registered.
    excluded = [e for e in doc.plan if e.step_key == step.key]
    assert len(excluded) == 1 and excluded[0].state is oc.SectionState.EXCLUDED
    assert excluded[0].number == ""


# --------------------------------------------------------------------------- #
# G-OR-7 -- absence is content
# --------------------------------------------------------------------------- #
def _number_of(section):
    """The number a rendered section's heading carries, or ``""``."""
    head = section.title.split(" ", 1)[0].rstrip(".")
    return head if head[:1].isdigit() else ""


def _numbered_sections(doc):
    """The number each rendered section carries, in document order.

    Every rendered section is a numbered plan row, a subsection a builder owns
    (section 3 renders four), or a lettered appendix -- so a count of sections
    against a count of plan rows stopped being the invariant when the first of
    those landed. What still holds, and is what the two callers assert, is that
    the *numbered* sections are exactly the numbered plan rows, in order.
    """
    return [n for n in (_number_of(s) for s in _flat(doc.sections)) if n]


def _plan_sections(doc):
    """The rendered numbers that are plan rows, in document order.

    A builder's own subsections are numbered too (section 3 renders 3.1 ... 3.4)
    and have no plan row, so a comparison against the plan filters to the rows
    the plan actually claims -- and still asserts their order and completeness.
    """
    wanted = {e.number for e in doc.plan if e.number}
    return [n for n in _numbered_sections(doc) if n in wanted]


def test_a_half_filled_project_yields_a_complete_document():
    """No traceback, and no silently missing section."""
    doc = oc.build_oracle_document(Project(name="half"), _spec())
    assert _plan_sections(doc) == [e.number for e in doc.plan if e.number]
    assert [s.title for s in doc.sections[-len(oc.APPENDICES):]] == [
        oc.appendix_heading(a.title) for a in oc.APPENDICES]
    body = [e for e in doc.plan if e.step_key]
    assert len(body) == len(_section_keys(oc.analysis_steps()))
    assert all(e.reason for e in body), "a gap with no reason is a silent gap"
    assert ol.render_oracle_document(doc)


def test_an_empty_project_still_renders():
    """The renderer is exercised too: a content model that builds but cannot be
    typeset is not a document."""
    tex = ol.render_oracle_document(
        oc.build_oracle_document(Project(), ReportSpec()))
    assert tex.startswith("\\documentclass")
    assert tex.rstrip().endswith("\\end{document}")


# --------------------------------------------------------------------------- #
# G-OR-6 -- no concept-mode or sloads-only content
# --------------------------------------------------------------------------- #
def test_concept_fields_cannot_reach_the_document():
    """The scope boundary is asserted, not described.

    Built from a concept project and from the same project reduced to what the
    oracle GUI can set: identical documents. This rides on the *same* owner the
    fingerprint uses, so G-OR-6 and G-OR-13 cannot drift into two different
    definitions of "oracle scope".

    One paragraph is the stated exception (#520): the fuel basis is a statement
    about the project as entered, as the case index of the same package makes
    it, so it reads the usable-fuel tags the reduction drops. It is cut from
    both sides here and held to the entered project in
    ``tests/test_report_fuel_basis.py``.
    """
    def less_fuel_basis(text: str) -> str:
        start = text.index("FUEL BASIS:")
        return text[:start] + text[text.index("INERTIA BASIS:", start):]

    project = io.load_project(_CONCEPT)
    full = ol.render_oracle_document(oc.build_oracle_document(project, _spec()))
    reduced = ol.render_oracle_document(
        oc.build_oracle_document(reduce_to_oracle_inputs(project), _spec()))
    assert full != reduced, "the concept project enters usable fuel the reduction drops"
    assert less_fuel_basis(full) == less_fuel_basis(reduced)


# --------------------------------------------------------------------------- #
# G-OR-10 -- document metadata cannot move a number
# --------------------------------------------------------------------------- #
def test_no_report_spec_field_reaches_a_module_result():
    """Metadata is metadata. A title that could change a load would be a defect
    of a kind no review catches by reading."""
    project = io.load_project(_GA)
    before = registry.run_all_modules(project)
    loud = _spec(title="ZZTOKEN", report_number="ZZTOKEN", revision="ZZTOKEN",
                 abstract="ZZTOKEN", marking="ZZTOKEN", distribution="ZZTOKEN",
                 organisation="ZZTOKEN", customer="ZZTOKEN",
                 prepared=SignatureRow(name="ZZTOKEN"))
    oc.build_oracle_document(project, loud)
    after = registry.run_all_modules(project)
    assert [repr(r) for r in before] == [repr(r) for r in after]


def test_metadata_does_not_leak_into_any_table_cell():
    """The other half: it may appear on the title page, and nowhere a number
    lives."""
    doc = _doc(spec=_spec(marking="ZZTOKEN"))
    for section in doc.sections:
        for table in section.tables:
            for row in table.rows:
                assert not any("ZZTOKEN" in str(cell) for cell in row)


# --------------------------------------------------------------------------- #
# G-OR-12 -- the document's unit owner is the spec
# --------------------------------------------------------------------------- #
#: Imperial tokens an SI issue must not print (#232), and the stated
#: carve-outs it may. The carve-outs are exact substrings, stripped before the
#: scan, so a paragraph that contains a carve-out AND a residue still fails.
_IMPERIAL_TOKENS = (
    r"\blb\b|\blbs\b|lb-in|lb/ft|lb/in|ft\^2|\bslug|in\^2|per inch"
    r"|\(in\)|\(ft\)|\bft/s\b|\bpsf\b|\bpsi\b \(")
_SI_CARVE_OUTS = (
    "Altitude (ft)",                     # aviation-standard, like KEAS
    "held between 7 and 10 ft/s",        # 23.473(d) quoted in its own units
    "4.4 (W/S)^0.25",                    # the same regulation's formula
    "(slug-ft^2 and lb-in^2)",           # 2.2 naming the conventions it converted
)


@pytest.mark.parametrize("path", [_GA, _TWIN])
def test_the_si_issue_carries_no_imperial_residue(path):
    """#232 / G-OR-12 extension: the SI build is SI everywhere it speaks.

    The 2026-09-08 review found the SI conversion reached the load tables but
    left residue a reader cannot tell from deliberate carve-outs: kg*m^2
    inertias labelled lb-in^2, a kg table beside "5990.0 lb" prose, areas in
    ft^2, wing loading and dynamic pressure in lb/ft^2, carry-through stations
    in inches, and Imperial -ULT marker examples in the limitations. Every
    fixed string now goes through the units owner; this sweep is what keeps
    the next one from surviving to an issue.
    """
    doc = _doc(path, spec=_spec(unit_system=UnitSystem.SI))
    pattern = __import__("re").compile(_IMPERIAL_TOKENS)

    def scrubbed(text):
        for carve in _SI_CARVE_OUTS:
            text = text.replace(carve, "")
        return text

    def texts():
        yield "limitations", doc.limitations
        yield "units_note", doc.units_note
        for section in _flat(doc.sections):
            yield section.title, " ".join(section.body)
            for table in section.tables:
                yield table.title, " ".join(table.columns)
                yield table.title, table.note or ""
                for row in table.rows:
                    yield table.title, " ".join(str(c) for c in row)
            for figure in section.figures:
                yield figure.title, figure.caption or ""
                if figure.data is not None:
                    yield figure.title, " ".join(
                        [figure.data.x_label, figure.data.y_label]
                        + [s.name for s in figure.data.series])

    for where, text in texts():
        match = pattern.search(scrubbed(text))
        assert match is None, (
            f"{where!r} still says {match.group(0)!r} in the SI issue: "
            f"...{text[max(0, match.start() - 60):match.end() + 60]}...")


def test_the_document_reads_the_spec_unit_system():
    imperial = _doc(spec=_spec(unit_system=UnitSystem.IMPERIAL))
    si = _doc(spec=_spec(unit_system=UnitSystem.SI))
    assert imperial.system is UnitSystem.IMPERIAL and si.system is UnitSystem.SI
    assert imperial.units_note != si.units_note


@pytest.mark.parametrize("relative", _SOURCES)
def test_the_report_builder_never_reads_the_sidebar_toggle(relative):
    """G-OR-12 made structural rather than remembered.

    ``active_system()`` is the app layer's single read of the sidebar toggle, and
    it governs what the *analysis pages* display. A report that consulted it
    would build a different document depending on where the user last clicked --
    and OR-20's whole point is that a spec plus a project is a complete recipe.
    """
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    source = _code_without_prose(os.path.join(root, relative))
    assert "active_system" not in source
    assert "app_shell" not in source


def _code_without_prose(path: str) -> str:
    """``path``'s source with its docstrings and comments removed.

    A source scan that reads prose finds every word the file uses to *explain*
    the rule it is being checked against -- this test failed first time round
    because the module docstring says "longtable" while describing the emitter it
    deliberately does not have. Blanking docstrings and comments makes the scan
    measure the code.
    """
    with open(path, encoding="utf-8") as fh:
        source = fh.read()
    tree = ast.parse(source)
    lines = source.splitlines()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                                 ast.AsyncFunctionDef)):
            continue
        body = getattr(node, "body", None)
        if not body:
            continue
        first = body[0]
        if (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)):
            for index in range(first.lineno - 1, (first.end_lineno or first.lineno)):
                lines[index] = ""
    return "\n".join(line for line in lines if not line.lstrip().startswith("#"))


def test_the_oracle_renderer_defines_no_table_emitter_of_its_own():
    """One table emitter, two documents.

    The oracle report owns its furniture and borrows every emitter from
    ``report.latex``. Duplicating them would let the two documents' tables drift
    for a milestone and turn the eventual main-report merge into a rewrite.
    """
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(root, "sloads/report/oracle_latex.py")
    source = _code_without_prose(path)
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    imported = {
        alias.name
        for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
        and (node.module or "").endswith("latex")
        for alias in node.names
    }
    assert "section_tex" in imported, (
        "the oracle renderer must reach tables and figures through the shared "
        "section emitter, not through machinery of its own")
    # Specifically the *content* table and plot machinery. Plain ``tabular`` and
    # booktabs rules are not on this list: the title page's control block and
    # signature block are furniture -- unnumbered, uncaptioned, absent from the
    # List of Tables -- and routing them through the content-table emitter would
    # put the signature block in the List of Tables, which is worse than the
    # duplication this rule exists to prevent.
    for banned in ("longtable", "tabcolsep", "addplot", "sltablewidth"):
        assert banned not in source, (
            f"{banned} means a second content-table emitter has appeared here")


def test_the_document_builder_does_not_run_the_analysis():
    """OR-6: nothing is recomputed. The preflight decides a section's state from
    slice presence, not by running a module -- a report that ran the analysis to
    decide what to print would be doing it twice, and could disagree with itself.
    """
    source = _code_without_prose(os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "sloads/report/oracle_content.py"))
    for banned in ("run_all_modules", "registry.get", "import registry"):
        assert banned not in source


def test_it_builds_for_both_example_airplanes():
    """OR-11: the single is the Appendix A oracle case; the twin exercises the
    engine-mount and one-engine-out sections as present rather than absent."""
    for path in (_GA, _TWIN):
        tex = ol.render_oracle_document(_doc(path))
        assert tex.startswith("\\documentclass"), path
        assert "\\tableofcontents" in tex and "\\listoffigures" in tex


def test_the_draft_mark_follows_the_signatures():
    """OR-18/OR-27: the same build button, and the document says which it is."""
    unsigned = _doc()
    assert unsigned.draft
    assert "\\sldraftmark" in ol.headers_tex(unsigned)
    assert "DRAFT" in ol.title_page_tex(unsigned)
    signed = _doc(spec=_spec(
        prepared=SignatureRow(name="A"), checked=SignatureRow(name="B"),
        approved=SignatureRow(name="C")))
    assert not signed.draft
    # The macro is always *defined* in the preamble; what changes is whether it
    # is ever called. Asserting on the call site rather than on the word keeps
    # this test measuring the behaviour instead of the comments around it.
    assert "\\sldraftmark" not in ol.headers_tex(signed)
    assert "DRAFT" not in ol.title_page_tex(signed)


def test_the_classification_marking_is_on_every_page():
    """A marking that appears only on the cover is one photocopied page away
    from being an unmarked document."""
    tex = ol.render_oracle_document(_doc(spec=_spec(marking="RESTRICTED")))
    assert "\\fancyfoot" in tex and "RESTRICTED" in tex


def test_the_watermark_adds_no_latex_package():
    """``SUMMARY_REPORT.md`` §2 limits the document to a standard distribution,
    and the preamble is shared with the summary report -- so DRAFT is TikZ
    machinery already loaded, not a new dependency."""
    assert "usepackage" not in ol.ORACLE_PREAMBLE_EXTRA


def test_two_builds_of_one_document_are_byte_identical():
    """G-OR-5 at the document level; G-OR-16 carries it to the whole package."""
    assert ol.render_oracle_document(_doc()) == ol.render_oracle_document(_doc())


def test_the_plan_and_the_sections_agree():
    """The preflight the page shows and the document it writes are built from one
    object, so they cannot describe different documents."""
    doc = _doc()
    printed = [e for e in doc.plan if e.number]
    # Paired by number, not by position: a builder's own subsections (section 3
    # renders four) and the lettered appendices are rendered sections with no
    # plan row of their own, so a positional zip stopped naming the same thing
    # on both sides.
    numbered = {_number_of(s): s for s in _flat(doc.sections) if _number_of(s)}
    assert [e.number for e in printed] == [n for n in numbered
                                           if n in {e.number for e in printed}]
    for entry in printed:
        section = numbered[entry.number]
        assert section.title == oc.heading(entry.number, entry.title)
        # A group row heads its members and has no state of its own; every other
        # printed row states a reason exactly when it is not included.
        if not entry.is_group:
            assert bool(section.absent_reason) is (not entry.included)


def test_the_spec_is_carried_whole_and_not_copied_field_by_field():
    """The document holds the spec itself, so a field added to ``ReportSpec``
    reaches the renderer without a second list to keep in step."""
    spec = _spec()
    assert _doc(spec=spec).spec is spec
    assert dataclasses.is_dataclass(spec)



def test_a_date_is_stored_as_an_iso_string_and_a_non_date_survives():
    """The spec is a JSON file a person edits, so a hand-typed value that is not
    a date must load rather than crash -- ``parse_date`` says which it is, and
    the page keeps what it cannot parse."""
    from sloads.models.report import parse_date

    assert parse_date("2026-08-30") == datetime.date(2026, 8, 30)
    for bad in ("TBD", "30/08/2026", "", "   ", "August 30"):
        assert parse_date(bad) is None


def test_an_unsigned_row_prints_no_date():
    """A date beside a ruled name blank asserts an approval that did not happen.

    The stored value is kept -- a planned date is legitimate -- but printing it
    against an absent name is not, and the picker added in the GUI review makes
    setting one without a name a single click.
    """
    spec = _spec(
        prepared=SignatureRow(name="A Engineer", role="Stress", date="2026-08-01"),
        checked=SignatureRow(name="", role="Stress", date="2026-08-02"),
        approved=SignatureRow(name="", role="", date="2026-08-03"))
    tex = ol.title_page_tex(_doc(spec=spec))
    assert "2026-08-01" in tex, "a signed row keeps its date"
    for orphan in ("2026-08-02", "2026-08-03"):
        assert orphan not in tex, (
            "an unsigned signature row printed a date, which reads as an "
            "approval that happened and was signed illegibly")
    # The role of an unsigned row is still shown: naming who is due to sign
    # claims nothing about whether they have.
    assert "Stress" in tex


def test_the_report_page_never_defaults_a_date_to_today():
    """``st.date_input`` defaults its value to *today*.

    Left alone, that stamps the current date onto an issue date and three
    signature dates nobody filled in, and the title page then states that the
    report was issued and signed today. Every call must pass ``value=``
    explicitly, which is what the shared ``_date`` helper is for.
    """
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "oracle_app/report.py"), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    calls = [node for node in ast.walk(tree)
             if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute)
             and node.func.attr == "date_input"]
    assert calls, "the date fields are no longer pickers -- retire this guard"
    for call in calls:
        assert any(kw.arg == "value" for kw in call.keywords), (
            "a date_input with no explicit value= silently defaults to today")


def test_the_cover_carries_identity_and_signatures_and_nothing_to_read_through():
    """The analysis basis and the not-carried list are in the introduction.

    On the cover they pushed the signature block onto a second sheet, so the
    approval record sat on a page carrying none of the document's identity --
    the one page that must never travel alone. The guard is on the *cover*
    rather than on the introduction because the failure is additive: a block
    added back here breaks the layout silently, and the page still renders.
    """
    spec = _spec(marking="COMMERCIAL IN CONFIDENCE",
                 distribution="Approved for programme use.",
                 excluded_steps=("wing_loads",))
    doc = _doc(spec=spec, anchors=[("Design weight", "3400 lb")],
               fingerprint="deadbeefdeadbeef", fingerprint_version=1)
    cover = ol.title_page_tex(doc)
    for banned, why in (("Analysis basis", "the anchors block"),
                        ("deadbeefdeadbeef", "the fingerprint"),
                        ("3400 lb", "an anchor value"),
                        ("Limitations and scope", "the limitations subsection")):
        assert banned not in cover, f"{why} is back on the cover"
    # ...and the things the cover exists for are still on it.
    assert "COMMERCIAL IN CONFIDENCE" in cover
    assert "Prepared by" in cover and "Approved by" in cover
    assert "Approved for programme use." in cover

    # The moved blocks are in the document, immediately after the introduction.
    tex = ol.render_oracle_document(doc)
    assert (tex.index("Introduction") < tex.index("Analysis basis")
            < tex.index("Limitations and scope")), (
        "the analysis basis and the limitations subsection must follow the "
        "introduction, ahead of any analysis section")


def test_an_empty_front_matter_list_says_so():
    """A heading with nothing under it is a *silent* absence.

    It is the one thing this document does not do anywhere else -- a section the
    generator cannot build still appears, saying so -- and a reader facing an
    empty "List of Figures" cannot tell "there are none" from "it failed to
    generate". The contents entry is asserted for the same reason the abstract
    has one: two kinds of front matter treated differently reads as an
    oversight.

    The emptiness is now *constructed*: since #278 every built document carries
    the sign-convention figures and the merged front-matter tables, so no
    project produces an empty list any more. The mechanism still has to hold --
    it is what a future document with a genuinely empty list depends on -- so
    the document under test is stripped rather than chosen.
    """
    tex = ol.render_oracle_document(
        dataclasses.replace(_doc(implemented=frozenset()), sections=[]))
    for title, noun in (("List of Figures", "figures"), ("List of Tables", "tables")):
        assert f"This issue contains no {noun}." in tex
        assert r"\addcontentsline{toc}{section}{" + title + "}" in tex


def test_a_populated_front_matter_list_does_not_claim_to_be_empty():
    """The emptiness test looks into subsections too: a table one level down
    still puts a line in the list, and the document would otherwise state the
    opposite of what the reader is looking at."""
    from sloads.report.content import Section, Table

    nested = Section("Nested", tables=[Table(title="A table", columns=["x"],
                                             rows=[["1"]])])
    doc = dataclasses.replace(
        _doc(implemented=frozenset()),
        sections=[Section("1. Introduction", subsections=[nested])])
    tex = ol.render_oracle_document(doc)
    assert "This issue contains no tables." not in tex
    assert "This issue contains no figures." in tex, (
        "the figures list is genuinely empty and must still say so")


def test_the_footer_names_the_issuing_organisation():
    """A loose page must say who issued it.

    The footer centre carried the load basis, which the introduction already
    states and which every units string carries as its ``-ULT`` marker -- so it
    restated something self-evident from the numbers, in the one slot that could
    carry something a reader cannot recover from a photocopied page.
    """
    tex = ol.headers_tex(_doc(spec=_spec(organisation="Sean Inv",
                                         marking="COMMERCIAL IN CONFIDENCE")))
    assert "Sean Inv" in tex
    assert "ULTIMATE loads" not in tex
    assert "COMMERCIAL IN CONFIDENCE" in tex, "the marking is still owed (§4)"
    # An empty organisation leaves the slot blank rather than printing a stand-in
    # that would name an issuer the spec never stated.
    blank = ol.headers_tex(_doc(spec=_spec(organisation="")))
    assert "&  &" in blank.replace("{}", "") or "& &" in blank


def test_the_limitations_prefill_drops_the_tool_blocks_but_the_owner_keeps_them():
    """Six blocks are filtered out of the report's pre-fill (owner, 2026-08-30).

    The filtering is asserted **in both places**: gone from the report's default,
    and still present in :func:`sloads.report.methods.methods_statement`. That
    second half is the one that matters -- the statement is the single owner for
    the CSV and deck exports too, and dropping blocks at the source would
    silently thin what a forwarded file carries, which is precisely what an
    in-band self-describing block exists to prevent.
    """
    from sloads.report.methods import methods_statement

    project = io.load_project(_GA)
    prefill = oc.default_limitations(project)
    shared = methods_statement(project)

    def labels(text):
        return {para.strip().split(":")[0].split("(")[0].strip()
                for para in text.split("\n\n") if para.strip()}

    dropped = {"PROVENANCE", "UNITS", "CATEGORY", "VERIFICATION", "MATH",
               "APPROVED CORRECTIONS"}
    # AXES is kept, unlike UNITS (#242): the units are already stated in the
    # manifest's opening statement, and the axis directions are stated nowhere
    # in this document -- the only axis-system section either front-end builds
    # is the summary report's, which #278 has yet to merge in.
    # FUEL BASIS is kept (#424, design note 75 D-75.11): the minimum-weight rule
    # and the zero-fuel assumption are a statement about every load, like BASIS.
    # POWER BASIS likewise (#226, design note 21 §10): which end of 25.321(b)'s
    # thrust range the flight cases carry.
    # INERTIA BASIS likewise (#487): whose inertia the tail loads use.
    assert labels(prefill) == {"STATUS", "BASIS", "FUEL BASIS", "INERTIA BASIS", "POWER BASIS",
                               "AXES", "KNOWN LIMITATIONS"}
    assert not (labels(prefill) & dropped)
    assert dropped <= labels(shared), (
        "a block was dropped from the shared statement instead of from the "
        "report's pre-fill -- the CSV and deck exports carry it too")
    # The statement's own banner is stripped: the subsection carries the title.
    assert "METHODS AND LIMITATIONS" not in prefill


def test_an_edited_limitations_text_is_used_verbatim():
    """Once written, it is the author's -- the generator does not merge into it.

    This is the snapshot the owner asked for: a signed issue keeps saying what
    it said when it was signed, so nothing may re-derive the text at render.
    """
    mine = "SCOPE: wing only.\n\nCAVEAT: preliminary."
    doc = _doc(spec=_spec(limitations=mine))
    assert doc.limitations == mine
    tex = ol.render_oracle_document(doc)
    assert "wing only" in tex and "KNOWN LIMITATIONS" not in tex


def test_the_analysis_basis_records_the_tool_and_the_schema_it_read():
    """Which build wrote the document, and which shape of input it read.

    Both are what a reader needs when a result cannot be reproduced years later.
    The version is *handed in*, never looked up here: reading installed package
    metadata is filesystem work this package does not do, and the build already
    resolves it once for ``build.json`` -- resolving it twice is how a document
    and its own stamp come to disagree.
    """
    from sloads.models.project import SCHEMA_VERSION
    from sloads.report import fingerprint as fpm

    project = io.load_project(_GA)
    rows = dict(fpm.anchors(project, tool_version="9.9.9"))
    assert rows["sloads version"] == "9.9.9"
    assert rows["Project schema"] == f"version {SCHEMA_VERSION}"
    # No version passed: the row is omitted rather than invented. A document
    # that names a build it did not come from is worse than one that is silent.
    assert "sloads version" not in dict(fpm.anchors(project))
    assert "Project schema" in dict(fpm.anchors(project))

def test_g_69_12_no_caption_says_the_analysis_carries_no_hinge_geometry():
    """G-69.12 (design note 69 D-69.16): the planform caption said the analysis
    carries a control's areas as scalars and "no hinge geometry" -- false since
    note 54 D-54.1 made ``SurfaceInput.hinge_line`` an input. A caption is a
    claim about the calc, so the stale sentence is refused at the source."""
    with open(osec.__file__, encoding="utf-8") as fh:
        source = fh.read()
    assert "no hinge geometry" not in source


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))


# --------------------------------------------------------------------------- #
# The page itself, headless
# --------------------------------------------------------------------------- #
def _page(project=None, state=None):
    """Run the report page the way ``Oracle.py``'s navigation runs it."""
    pytest.importorskip("streamlit.testing.v1")
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_string(
        "from oracle_app.report import render_report_page\nrender_report_page()\n",
        default_timeout=APPTEST_TIMEOUT_S)
    at.session_state["project"] = project or io.load_project(_GA)
    for key, value in (state or {}).items():
        at.session_state[key] = value
    at.run()
    return at


def test_the_report_page_renders_every_block():
    """Not merely "did not crash": a page that rendered its title and then died
    quietly would pass a no-exception test while being useless.

    The blocks are OR-16's, in order, and the build control is a button rather
    than a download (OR-22/OR-27).
    """
    at = _page()
    assert not at.exception, [e.message for e in at.exception]
    assert [w.value for w in at.title] == ["Report"]
    headings = [s.value for s in at.subheader]
    assert headings == ["Report package", "Document identity", "Abstract",
                        "Introduction", "Signatures",
                        "Distribution and marking", "Sections in this issue",
                        "Preflight", "Provenance", "Build", "PDF"]
    labels = [b.label for b in at.button]
    assert "Build issue package" in labels
    # #544: the compile is the last block, after the package it compiles.
    assert "Compile PDF" in labels


def test_the_report_page_renders_for_a_project_with_nothing_in_it():
    """The page is reachable before any analysis input exists, and must open
    rather than gate on data it does not need: a report's identity block can be
    filled in long before the loads are."""
    at = _page(project=Project())
    assert not at.exception, [e.message for e in at.exception]


def test_the_selection_caption_states_the_agreed_deselection_rule():
    """#237: the page's caption promised the safeguard §3.1 deliberately
    reverses -- "a deselected section is still printed, stating that it was
    excluded" -- over a build whose guarded behavior is silent omission with
    renumbering. The GUI must state the rule of the document it builds, not the
    one OR-19's reversal retired."""
    at = _page()
    captions = " ".join(c.value for c in at.caption)
    assert "not printed at all" in captions
    assert "still printed" not in captions


def test_the_page_offers_only_the_compiled_pdf():
    """OR-22/OR-27: the build writes a directory, and the page downloads none of
    its data. The one download (#544) is the package's own ``report.pdf``, read
    back from the package after a compile -- the gate in
    ``test_oracle_gui.py`` names it, and it carries no number ``data/`` lacks."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(root, "oracle_app/report.py")
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    calls = [node for node in ast.walk(tree)
             if isinstance(node, ast.Call)
             and getattr(node.func, "attr", "") == "download_button"]
    assert len(calls) == 1
    names = [kw.value for kw in calls[0].keywords if kw.arg == "file_name"]
    assert names and isinstance(names[0], ast.JoinedStr)
    assert names[0].values[-1].value == "_report.pdf"


def test_the_page_computes_no_path_hash_or_timestamp_itself():
    """Enforced by the oracle GUI's import gate, and asserted here as intent.

    Every path, hash and clock read belongs to ``sloads``. Without this the page
    would slowly acquire a second, divergent idea of where a report lives.
    """
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    source = _code_without_prose(os.path.join(root, "oracle_app/report.py"))
    for banned in ("import os", "import json", "import hashlib", "datetime",
                   "os.path", "open("):
        assert banned not in source, f"{banned} belongs in sloads, not the page"


def test_every_spec_widget_is_retired_when_a_package_is_opened():
    """The drift guard for a Streamlit trap that is invisible in review.

    A keyed widget is resolved from session state and ignores the ``value=``
    passed on later reruns. So opening a second issue redraws the first one's
    title and signatures over the spec just loaded -- and the next Save writes
    them back into it. The page retires its spec widgets on a switch; this
    asserts the retirement list still covers every widget it seeds, because the
    failure mode of forgetting one is silent data loss, not an error.
    """
    import oracle_app.report as page

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "oracle_app/report.py"), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    literals = {node.value for node in ast.walk(tree)
                if isinstance(node, ast.Constant) and isinstance(node.value, str)
                and node.value.startswith("report_")}
    # Session-state keys and controls that hold no spec field: they carry
    # nothing that a different issue would make stale. The folder picker's
    # controls are named in ``app_shell.folder_picker`` from the ``"report"``
    # prefix (note 67 D-67.7), so none of them is a literal here.
    not_spec = {"report_root", "report_dirname", "report_spec",
                "report_spec_saved", "report_open", "report_open_btn",
                "report_baseline", "report_save", "report_build", "report_sel_",
                "report_compile_pdf", "report_pdf_download"}
    retired = set(page._SPEC_WIDGETS)

    def covered(literal: str) -> bool:
        # A signature row is handed a *prefix* ("report_prepared") and builds
        # three keys from it, so a prefix counts as covered when the keys it
        # builds are.
        return literal in retired or any(k.startswith(literal + "_")
                                         for k in retired)

    missing = sorted(lit for lit in literals - not_spec if not covered(lit))
    assert not missing, (
        "these widgets seed from the report spec but are not retired when a "
        f"different package is opened: {missing}")
    # ...and nothing is retired that the page no longer builds, which would
    # quietly stop covering a widget that had been renamed.
    prefixes = {lit for lit in literals if any(k.startswith(lit + "_")
                                               for k in retired)}
    stale = sorted(key for key in retired
                   if key not in literals
                   and not any(key.startswith(p + "_") for p in prefixes))
    assert not stale, f"retired widgets that the page no longer has: {stale}"


# --------------------------------------------------------------------------- #
# Section 2 -- Loads Configuration (OR-8 iteration 2, ORACLE_REPORT.md 3.3)
# --------------------------------------------------------------------------- #
def _section_two(doc):
    """The Loads Configuration group section of ``doc``."""
    group = next(e for e in doc.plan if e.is_group)
    return next(s for s in _flat(doc.sections)
                if s.title == oc.heading(group.number, group.title))


def _envelope_section(doc):
    """Section 2.4, found by the figures it owns rather than by "has figures".

    2.1 grew planform figures in the same section group, so "the subsection with
    figures" stopped naming exactly one subsection. Selecting on the key is what
    the two subsections actually differ by.
    """
    return next(s for s in _flat([_section_two(doc)])
                if any(f.key.startswith("vn_") for f in s.figures))


def test_every_analysis_step_has_a_document_title_of_its_own():
    """The document never prints a workflow label.

    Both directions, so a new module-backed step fails the suite until somebody
    chooses what the *report* calls it. The inequality half is the one that
    matters: a title copied from the nav satisfies the mapping while leaving the
    document coupled to a name that exists for a different audience, and renaming
    the nav item would then retitle a report that has already been signed.
    """
    titled = set(oc.DOCUMENT_TITLES) | {s.step_key for s in oc.SECTION_SPLITS}
    keys = {step.key for step in oc.analysis_steps()}
    assert titled == keys, (
        "the document titles and the analysis steps disagree: "
        f"{titled ^ keys}")
    # A split step takes its headings from its splits and must not also carry a
    # step-level title, which nothing would print (OR-129).
    assert not (set(oc.DOCUMENT_TITLES) & {s.step_key for s in oc.SECTION_SPLITS})
    assert all(title.strip() for title in oc.DOCUMENT_TITLES.values())
    assert all(split.title.strip() for split in oc.SECTION_SPLITS)


def test_every_group_member_is_a_step_and_the_members_are_contiguous():
    """A group collects a *run* of the workflow, not a scatter of it.

    ``section_plan`` slices its members out of the step list, so a group whose
    members were not adjacent would silently collect whatever sat between them.
    """
    order = [step.key for step in oc.analysis_steps()]
    for group in oc.SECTION_GROUPS:
        assert group.members, f"{group.key} groups nothing"
        positions = [order.index(key) for key in group.members]
        assert positions == sorted(positions), f"{group.key} is out of order"
        assert positions == list(range(positions[0], positions[0] + len(positions))), (
            f"{group.key}'s members are not contiguous in workflow order")
        assert group.key in oc.GROUP_PROSE, f"{group.key} heads nothing"


def test_section_two_invents_no_number():
    """G-OR-3 through the content model: every printed number has a source.

    Three legitimate sources, and no fourth. Most of section 2 reproduces a
    ``ModuleResult``; the empennage and control-surface tables and the CG-case
    table echo the project **as entered**, because no module returns a
    control-surface area or a throw; and the CG-case table's ``% MAC`` column
    restates an entered station in the reference the entered CG limits use,
    through :func:`station_to_pct_mac`, which is a change of units and not a
    derivation. Echoing an input is not recomputation -- OR-6 forbids
    re-deriving a value, not reporting one -- but a number that is none of the
    three is invented, and this is what says so.

    Checked against the modules run independently of the report and against the
    project itself, so a builder that quietly rescaled, re-rounded or derived a
    value shows up here rather than in a reviewer's comparison against the
    analysis pages.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    doc = _doc()
    printed = {cell for section in _flat([_section_two(doc)])
               for table in section.tables for row in table.rows
               for cell in row}

    sourced = set()
    for step in oc.analysis_steps():
        if step.key not in oc.IMPLEMENTED:
            continue
        # Every module the step runs, not just its primary one: a page whose
        # ``bas`` says "WTESTIMA+WTONECG+WTENV" produces numbers from all three,
        # and 2.2's loading-envelope table is WTENV's. ``workflow.step_modules``
        # is the owner of that set (the same one the navigation reads), so this
        # cannot drift from what the report actually runs.
        for module in wf.step_modules(step.key):
            try:
                result = registry.get(module)(project)
            except MissingInputError:
                # A module may legitimately refuse this airplane: ``ga6_normal``
                # is single-engine and has no 23.367 condition at all. The
                # report's own runner catches the same way, and a refusal
                # contributes no numbers -- which is all this test collects. It
                # must not be what fails first.
                continue
            for condition in result.conditions:
                for value in condition.values:
                    sourced.add(format_value(value.value, value.units))

    empennage = project.geometry.empennage
    echoed = ((empennage.htail, osec._HTAIL_ROWS),
              (empennage.vtail, osec._VTAIL_ROWS),
              (project.aileron_loads, osec._AILERON_ROWS),
              (project.flap_loads, osec._FLAP_ROWS))
    echoed += tuple((tab, osec._TAB_ROWS) for tab in project.tab_loads.tabs)
    for source, rows in echoed:
        for attr, _label, units in rows:
            value = getattr(source, attr, None)
            if value is not None:
                sourced.add(format_value(value, units))
    mac_ref = mac_reference(project)
    for case in project.weight.cg_cases:
        sourced.add(format_value(case.weight_lb, "lb"))
        sourced.update(format_value(v, "in") for v in (case.xcg, case.zcg))
        # The %MAC column is the *same* station in another reference, so its
        # source is the entered station put through the one relation's owner.
        # Deliberately narrow: only a case's own xcg, only through
        # ``station_to_pct_mac``, only against the resolver's reference -- a
        # column derived any other way, or from a second reading of the wing,
        # still lands in ``unaccounted``.
        sourced.add(format_value(station_to_pct_mac(case.xcg, mac_ref), "%MAC"))

    numeric = {cell for cell in printed
               if cell and (cell[0].isdigit() or cell[0] == "-")
               and cell != "--"}
    unaccounted = numeric - sourced
    assert not unaccounted, (
        f"section 2 prints numbers from no source: {sorted(unaccounted)}")


def test_section_two_marks_nothing_ultimate_and_states_no_safety_factor():
    """G-OR-4's other half: a non-load must not be scaled or marked.

    Section 2 states no load in force or moment units, so the whole section is
    checked rather than a chosen sample. Its load factors *are* loads -- n is a
    limit load factor -- but they are dimensionless and LIMIT, so the boundary
    passes them through unscaled and unmarked. The modules stamp
    ``safety_factor=1.5`` on these conditions anyway (note 44 OR-14, frozen code,
    filed not fixed), which is exactly the claim that must not reach the page.
    """
    doc = _doc()
    # The **cells**, not the rendered section: the lead prose legitimately uses
    # the string "-ULT" to explain why no table carries it, and a guard that read
    # the whole section failed on the sentence written to prevent the confusion
    # it was guarding against.
    for sub in _flat([_section_two(doc)]):
        for table in sub.tables:
            assert "SF" not in table.columns
            for row in table.rows:
                for cell in row:
                    assert "-ULT" not in cell, (
                        f"section 2 marked a non-load as ultimate: {row}")
            assert "SF=" not in (table.note or "")


def test_no_table_claims_a_load_factor_is_not_a_load():
    """A load factor **is** a load: n is a limit load factor.

    An earlier draft carried a note under every section 2 table reading
    "geometry, mass, speeds and load factors are not loads". That is wrong, and
    the owner had it removed outright rather than reworded (2026-08-30). The
    marker guarantee it was trying to explain is asserted against the cells in
    ``test_section_two_marks_nothing_ultimate_and_states_no_safety_factor``,
    which is where it belongs -- an explanation is not a guard.
    """
    doc = _doc()
    prose = [p for s in _flat([_section_two(doc)]) for p in s.body]
    notes = [t.note or "" for s in _flat([_section_two(doc)]) for t in s.tables]
    for text in prose + notes:
        lowered = text.lower()
        assert "are not loads" not in lowered, text
        assert "is not a load" not in lowered, text
        assert "none of them is a load" not in lowered, text


def test_reported_load_factors_are_identified_as_limit():
    """Where section 2 reports a load factor, it says the factor is LIMIT.

    The document may not say a load factor is not a load; what it must say is
    which of limit and ultimate it is, at the point the number appears.

    The V-n figures carry no caption of their own since 2026-08-31 -- four
    figures differing only in loading were printing one identical paragraph --
    so for them the identification is required of the subsection prose that
    governs all four, and their captions are required to stay empty rather than
    the rule becoming "a caption states it if it has one". Every other figure
    states it in its own caption, and every table in its note.

    **Or says it is not a load at all.** The static margin (#267, note 60 §7) is
    the first figure in this subsection that reports no load: it is a geometric
    relation between the neutral point and the centre of gravity, nothing is
    sized to it and no safety factor applies to it. ``CONVENTIONS.md``'s rule is
    that a quantity states *which* it is, and "not a load" is one of the
    answers -- the same answer ``safety_factors.prescribes_factor`` gives for a
    non-load condition (#154). What is forbidden is a load-bearing number that
    leaves its basis to be inferred, so the assertion is the disjunction and not
    a carve-out by key.
    """
    envelope = _envelope_section(_doc())
    vn = _vn_figures(envelope)
    assert vn, "section 2.4 produced no V-n figure"
    assert any("LIMIT" in text for text in envelope.body), envelope.body
    for figure in envelope.figures:
        if figure.key.startswith("vn_"):
            assert figure.caption == "", figure.key
        else:
            assert ("LIMIT" in figure.caption
                    or "not a load" in figure.caption), figure.key
    for table in envelope.tables:
        assert "LIMIT" in (table.note or ""), table.title


def test_the_envelope_boundary_order_is_the_analysis_order():
    """The declared traversal cannot drift from the module's own case order.

    ``_BOUNDARY_CASES`` is a hand-written closed traversal of the envelope. If
    FLTLOADS ever emits its corners in a different order, joining them in this
    one would draw a boundary that crosses itself -- visibly wrong, but only to
    somebody looking at the figure.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    result = registry.get("flight_envelope")(project)
    emitted = [osec._split_case(c.title) for c in result.conditions]
    emitted = [(block, case) for block, case in emitted if block]
    first = emitted[0][0]
    order = [case for block, case in emitted if block == first]
    boundary = [case for case in order if case in osec._BOUNDARY_CASES]
    assert boundary == list(osec._BOUNDARY_CASES), (
        "the declared envelope traversal disagrees with the analysis: "
        f"{boundary}")
    gusts = [case for case in order if case in osec._GUST_CASES]
    assert sorted(gusts) == sorted(osec._GUST_CASES)


def _vn_figures(section):
    """2.4's V-n diagrams -- the section also opens with the speed/altitude
    envelope, which is one figure of a different kind and not a block."""
    return [f for f in section.figures if f.key.startswith("vn_")]


def test_the_envelope_figures_plot_only_produced_design_points():
    """Every plotted vertex is a case the analysis returned (OR-6).

    The figure is the one place the report could invent a number without it
    appearing in a table, so the coordinates are checked against the cases
    themselves rather than against the corner table built from them.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    result = registry.get("flight_envelope")(project)
    produced = set()
    for condition in result.conditions:
        values = {v.key: v.value for v in condition.values}
        if "v_eas" in values and "load_factor_nz" in values:
            produced.add((values["v_eas"], values["load_factor_nz"]))

    figures = _vn_figures(_envelope_section(_doc()))
    assert figures, "section 2.4 produced no envelope figure"
    for figure in figures:
        for series in figure.data.series:
            for point in zip(series.x, series.y):
                assert point in produced, f"{figure.key} plots an invented point"
        for _label, x, y in figure.data.points:
            assert (x, y) in produced


def test_the_speed_altitude_envelope_opens_2_4_and_reaches_sea_level():
    """The envelope before its slices, and the whole of it.

    The V-n diagrams are cuts through the operating envelope at a stated
    altitude, so the envelope comes first. It is drawn from sea level rather
    than from the shoulder altitude, because the sub-shoulder half is where the
    boundaries are EAS-limited and the kink at the shoulder is the figure's
    point -- MACHLIM tabulates only the Mach-limited half, and a figure that
    started where the table starts would show a boundary with no beginning.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    section = _envelope_section(_doc())
    first = section.figures[0]
    assert first.key == "speed_altitude"
    # The envelope opens the subsection and its cuts follow it; the two trim
    # figures (#267, note 60 §7) close it, because the balancing tail load
    # against CG explains the sign the loads above it carry rather than
    # delivering one of them.
    assert [f.key for f in section.figures[1:-2]] == [
        f.key for f in _vn_figures(section)]
    assert [f.key for f in section.figures[-2:]] == [
        "trim_tail_load", "static_margin"]

    shoulder = project.speeds.shoulder_altitude_ft
    assert shoulder > 0
    for series in first.data.series:
        assert min(series.y) == 0.0, series.name
        assert max(series.y) == project.speeds.mach_limit.max_operating_altitude_ft
        # Constant in EAS below the shoulder: the sea-level point and the
        # shoulder point are one speed, and it is MACHLIM's own first row.
        at = dict(zip(series.y, series.x))
        assert at[0.0] == at[shoulder]


def test_the_speed_altitude_envelope_plots_only_machlim_s_own_speeds():
    """G-OR-3 through the figure: no speed on it is the report's arithmetic.

    The sub-shoulder segment is the shoulder row held constant, not a second
    evaluation of it, so every x-coordinate must appear in MACHLIM's result.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    produced = {v.value for c in registry.get("mach_limit")(project).conditions
                for v in c.values}
    figure = _envelope_section(_doc()).figures[0]
    for series in figure.data.series:
        for x in series.x:
            assert x in produced, f"{series.name} plots an invented speed"


def test_vh_is_marked_at_sea_level_and_is_not_drawn_as_a_boundary():
    """Vh is entered at sea level and has no altitude behaviour here.

    ``speeds.vh_kt`` is the maximum level-flight speed at sea level; the
    analysis carries no variation of it with altitude. Drawn as a full-height
    line it would assert a boundary nothing computed, so it is a marker -- and
    it is not a limit speed, which the caption says.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    figure = _envelope_section(_doc()).figures[0]
    assert figure.data.points == [("Vh", float(project.speeds.vh_kt), 0.0)]
    assert "Vh" not in {s.name for s in figure.data.series}
    assert "not a limit" in figure.caption


def test_the_speed_altitude_envelope_has_one_builder_for_both_reports():
    """OR-7: the summary report and the oracle report draw one figure.

    Two documents drawing one airplane two ways is the defect the shared-owner
    rule exists to prevent, and this figure had a second construction in the
    summary report until 2026-08-31.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    shared = content.speed_altitude_plot_data(project)
    assert _envelope_section(_doc()).figures[0].data == shared


def test_an_airplane_with_no_mach_inputs_says_so_instead_of_drawing():
    """OR-32: an absent boundary is stated, never an empty axis."""
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    stripped = dataclasses.replace(
        project, speeds=dataclasses.replace(project.speeds, mach_limit=None))
    figure = osec._speed_altitude_figure(stripped)
    assert figure.data is None
    assert "no MACHLIM inputs are entered" in figure.absent_reason


def test_the_flaps_down_envelope_is_drawn_through_its_own_cases():
    """#491: before, a flaps-down block found none of the flaps-up case names and
    printed an empty axis, with VA, VC and VD on it."""
    figures = [f for f in _vn_figures(_envelope_section(_doc())) if "LANDING" in f.title]
    assert figures
    for f in figures:
        (boundary,) = f.data.series
        assert len(boundary.x) == len(osec._FLAPS_DOWN_BOUNDARY_CASES)
        assert max(boundary.y) == pytest.approx(2.0, abs=0.01)
        assert [name for name, *_ in f.data.points] == ["GUST VF", "GUST -VF"]
        assert [name for name, _ in f.data.vlines] == ["VF"]
    corners = next(t for t in _envelope_section(_doc()).tables
                   if t.title.startswith("Manoeuvre envelope corner"))
    assert all("LANDING" not in row[0] and all(row) for row in corners.rows)


def test_one_envelope_figure_per_loading_and_altitude():
    """Every block analysed is shown, and none is shown twice.

    The alternative considered was one overlaid diagram; it was rejected because
    a block that governs one component must not be the one a reader cannot see
    (owner's decision, 2026-08-30).
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    result = registry.get("flight_envelope")(project)
    blocks = {osec._split_case(c.title)[0] for c in result.conditions}
    blocks.discard("")
    figures = _vn_figures(_envelope_section(_doc()))
    assert len(figures) == len(blocks)
    assert len({f.key for f in figures}) == len(figures), "duplicate figure keys"
    for block in blocks:
        assert any(block in f.title for f in figures), f"{block} has no figure"


def test_a_paired_table_drops_a_units_column_no_row_fills():
    """A dimensionless pairing prints three columns, not a blank fourth.

    The limit manoeuvre load factors have no unit: n is dimensionless, which
    the section body states, and "g" would name an acceleration the table does
    not state. An empty ``Units`` column beside them reads as a unit somebody
    forgot to enter. The speeds table in the same subsection keeps its column,
    which is what says this is a blank-column rule and not a special case.
    """
    doc = _doc()
    speeds = [s for s in _flat([_section_two(doc)]) if s.tables][2]
    factors = next(t for t in speeds.tables if "load factors" in t.title)
    assert "Units" not in factors.columns
    assert all(len(row) == len(factors.columns) for row in factors.rows)

    design = next(t for t in speeds.tables if "design speeds" in t.title)
    assert design.columns[-1] == "Units"
    assert all(row[-1] for row in design.rows)

def test_the_paired_tables_pair_keys_the_modules_actually_produce():
    """A renamed result key must fail here, not empty a compliance column.

    The as-computed-beside-the-minimum pairing is the whole point of section
    2.3; a pair whose minimum key had gone stale would print a blank cell that
    reads as "no minimum applies".
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    keys = {v.key
            for condition in registry.get("structural_speeds")(project).conditions
            for v in condition.values}
    for _name, computed, minimum in osec._FACTOR_PAIRS + osec._SPEED_PAIRS:
        assert computed in keys, f"{computed} is not produced any more"
        assert minimum in keys, f"{minimum} is not produced any more"


def test_a_wing_area_is_stated_once_in_the_whole_section():
    """No number appears in two tables.

    Wing area is produced by the speeds module and printed under geometry, where
    a reader looks for it. It is skipped in 2.3 for that reason, and this is what
    stops the skip being quietly dropped.
    """
    doc = _doc()
    labels = [row[0] for section in _flat([_section_two(doc)])
              for table in section.tables for row in table.rows]
    assert labels.count("Wing area S") == 1


def test_a_far_reference_that_is_not_a_regulation_is_not_printed_as_one():
    """The configuration module's reference is ``"configuration"``.

    Printed through the normal path it produced "Certification basis: 14 CFR
    configuration" (GUI review, 2026-08-30). A citation a reader cannot look up
    is worse than none.
    """
    doc = _doc()
    prose = "\n".join(p for s in _flat([_section_two(doc)]) for p in s.body)
    assert "14 CFR configuration" not in prose
    assert "14 CFR 23.335" in prose, "a real citation was dropped with it"


def test_a_figure_lists_its_title_not_its_whole_caption():
    """The List of Figures is a list.

    Captions in a report a reviewer signs have to explain the figure, and without
    a short form every word of every caption was repeated in the front matter --
    four near-identical paragraphs for four envelopes (GUI review, 2026-08-30).
    """
    tex = ol.render_oracle_document(_doc())
    assert r"\caption[Flight envelope" in tex, "no short caption for the list"
    # The short form carries the title alone: the explanatory sentence appears
    # only inside the braces that follow it, never in the bracketed entry.
    for start in (i for i in range(len(tex)) if tex.startswith(r"\caption[", i)):
        entry = tex[start + len(r"\caption["):tex.index("]{", start)]
        assert "boundary is drawn" not in entry, (
            f"the list of figures carries a whole caption: {entry[:60]}...")


def test_the_echoed_surface_inputs_are_the_fields_the_project_still_has():
    """A renamed or dropped input field fails here, not silently in the PDF.

    Section 2.1's empennage and control-surface tables are the first values the
    report reads straight from the project rather than from a ``ModuleResult``.
    Nothing computes them, so nothing else would notice them going missing --
    the row would simply stop appearing, and a reader has no way to know a
    surface definition was dropped from a document that never claimed it.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    empennage = project.geometry.empennage
    sources = (
        (empennage.htail, osec._HTAIL_ROWS),
        (empennage.vtail, osec._VTAIL_ROWS),
        (project.aileron_loads, osec._AILERON_ROWS),
        (project.flap_loads, osec._FLAP_ROWS),
        (project.tab_loads.tabs[0], osec._TAB_ROWS),
    )
    for source, rows in sources:
        assert rows, "a surface with no declared rows prints nothing"
        for attr, label, _units in rows:
            assert hasattr(source, attr), (
                f"{type(source).__name__} no longer has {attr!r}")
            assert label.strip()


def test_every_control_surface_the_project_defines_gets_a_table():
    """Both tails, the aileron, the flap and each trim tab are stated."""
    section = _section_two(_doc())
    geometry = next(s for s in _flat([section]) if s.tables)
    titles = " | ".join(t.title for t in geometry.tables)
    for expected in ("Wing planform", "Horizontal tail", "Vertical tail",
                     "Aileron", "Flap", "Trim tab"):
        assert expected in titles, f"{expected} has no table: {titles}"
    # The tab names its surface in words, not by the analysis's own key.
    assert "htail" not in titles, "a surface key leaked into a table title"


def test_the_as_entered_statement_is_made_once():
    """Six surface tables each carrying it would read as boilerplate.

    Same finding as the units note earlier in this review: a note repeated under
    every table is one a reader learns to skip.
    """
    section = _section_two(_doc())
    geometry = next(s for s in _flat([section]) if s.tables)
    fragment = "as entered"
    assert sum(fragment in p for p in geometry.body) == 1
    for table in geometry.tables:
        assert fragment not in (table.note or ""), table.title


def test_the_cg_case_table_states_every_case_and_its_role_and_analysis():
    """Section 2.2 lists the weight and CG cases the analysis was given."""
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    section = _section_two(_doc())
    weights = [s for s in _flat([section]) if s.tables][1]
    table = next(t for t in weights.tables if "centre-of-gravity cases" in t.title)

    assert len(table.rows) == len(project.weight.cg_cases)
    # The CG ordinal Appendix A indexes its conditions by (note 44 OR-199), read
    # from its owner rather than restated -- a flight case has one, a
    # ground-only case has none, and the two tables cannot disagree.
    ids = flight_case_ids(project)
    for row, case in zip(table.rows, project.weight.cg_cases):
        assert row[0] == ids.get(case.name, "--")
        assert row[1] == case.name
        # A flight case has no role, and says so rather than showing a blank
        # cell that reads as a value somebody forgot to enter.
        assert row[2] != ""
        if case.role is None:
            assert row[2] == "--"
        else:
            assert case.role.value.replace("_", " ") == row[2]
        analysis = row[table.columns.index("Analysis")]
        for kind in case.analyses:
            assert kind.value in analysis
    assert "ANALYSIS is" in (table.note or "")
    assert "ROLE applies to ground cases only" in (table.note or "")
    assert "CG is the positional id" in (table.note or "")



def _cg_case_table(project):
    return osec._cg_case_table(project, UnitSystem.IMPERIAL)


def test_the_cg_case_table_states_xcg_in_percent_mac_from_the_one_reference():
    """A station and its %MAC name the same point, measured one way.

    The entered CG limits are given in %MAC and the cases in stations, so
    without this column the reader converts by hand -- against whichever
    XLEMAC and MAC they can find. The column is required to come from
    ``derived_geometry.mac_reference``, the single resolver the limit lines
    already use (C210-13), so a case and a limit on the page cannot end up
    measured from two different wings.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    table = _cg_case_table(project)
    column = table.columns.index("Xcg (% MAC)")
    ref = mac_reference(project)
    assert ref is not None
    for row, case in zip(table.rows, project.weight.cg_cases):
        assert row[column] == format_value(station_to_pct_mac(case.xcg, ref))

    # And the relation closes against the entered limit rather than only
    # against itself: CG1 sits on the aft gross CG limit, which is entered in
    # %MAC, so the column must reproduce that number.
    aft = project.weight.envelope.aft_gross_pct_mac
    cg1 = table.rows[[r[0] for r in table.rows].index("CG1")][column]
    assert abs(float(cg1) - aft) < 0.05, (cg1, aft)


def test_the_cg_case_table_prints_the_percent_mac_relation_and_its_reference():
    """The equation is stated, both ways round, with the pair it uses.

    A percentage of MAC is not checkable without the XLEMAC and MAC behind it,
    and this suite resolves that pair two ways (typed override, else the
    planform). The note therefore names the relation, its inverse and the
    source, so section 2.2 can be re-derived on paper.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    note = _cg_case_table(project).note or ""
    assert "%MAC = 100 (X - XLEMAC) / MAC" in note
    assert "X = XLEMAC + (%MAC / 100) MAC" in note
    ref = mac_reference(project)
    assert format_value(ref.xlemac, "in") in note and format_value(ref.mac, "in") in note
    assert "planform" in note


def test_the_planform_table_prints_the_pair_every_pct_mac_is_measured_from():
    """2.1's MAC and XLEMAC are the %MAC reference's own numbers (#234).

    Table 1 used to print WINGGEOM's integration of the parametric cross-check
    trapezoid (XLEMAC 56.73 on the GA-6) while 2.2's %MAC note printed the
    stored polylines' pair (63.62) and attributed it to "the wing planform
    stated in 2.1" -- two answers, one claimed provenance, and a reader
    converting %MAC with Table 1's numbers landed inches away from the
    document's own stations. The table must print the pair ``mac_reference``
    resolves from the planform, and 2.2's note must attribute its pair to the
    planform it actually read.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    section = _section_two(_doc())
    geometry = next(s for s in _flat([section]) if s.tables)
    table = next(t for t in geometry.tables
                 if t.title == "Wing planform geometry")
    rows = {row[0]: row[1] for row in table.rows}
    ref = mac_reference(project)
    assert ref is not None and ref.source == "planform"
    assert rows["MAC"] == format_value(ref.mac, "in")
    assert rows["XLE(MAC) station of MAC LE"] == format_value(ref.xlemac, "in")
    # Since design note 69 D-69.2 the configuration module integrates the same
    # stored planform (the parametric trapezoid that used to put XLEMAC at 56.73
    # on this cranked wing is gone), so its pair IS the printed pair.
    from sloads.modules.configuration import _wing_geometry
    own = _wing_geometry(project)
    assert format_value(own["XLE(MAC) station of MAC LE"], "in") == rows["XLE(MAC) station of MAC LE"]
    assert format_value(own["MAC"], "in") == rows["MAC"]
    # 2.2 prints the same pair and attributes it to the planform of 2.1.
    note = _cg_case_table(project).note or ""
    assert format_value(ref.xlemac, "in") in note and format_value(ref.mac, "in") in note
    assert "planform stated in 2.1" in note


def test_a_case_table_with_no_mac_reference_says_so_instead_of_printing_zero():
    """G-OR-32: an unresolvable %MAC is stated absent, never printed as 0.

    ``station_to_pct_mac`` answers 0.0 on a degenerate MAC by contract, which
    is the right answer for a divide and the wrong one for a page: a column of
    zeroes reads as a centre of gravity at the leading edge.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    stripped = dataclasses.replace(
        project,
        geometry=None,
        weight=dataclasses.replace(
            project.weight,
            envelope=dataclasses.replace(project.weight.envelope,
                                         xlemac=None, mac=None)))
    assert mac_reference(stripped) is None
    table = _cg_case_table(stripped)
    column = table.columns.index("Xcg (% MAC)")
    assert {row[column] for row in table.rows} == {"--"}
    assert "not stated in %MAC" in (table.note or "")
    assert "%MAC = 100" not in (table.note or "")

def test_the_analysis_column_is_ordered_not_set_ordered():
    """``CgCase.analyses`` is a set, and set order is not a document property.

    Printing it directly would put the byte-determinism gates at the mercy of
    hash ordering -- which is exactly the kind of defect that passes locally and
    fails on another interpreter.
    """
    from sloads.models.enums import AnalysisKind

    assert set(osec._ANALYSIS_ORDER) == set(AnalysisKind), (
        "an AnalysisKind was added without a place in the printed order")
    both = [k for k in osec._ANALYSIS_ORDER
            if k in {AnalysisKind.GROUND, AnalysisKind.FLIGHT}]
    assert both == list(osec._ANALYSIS_ORDER)


def test_a_tail_table_states_where_its_planform_came_from():
    """Asked of the owner, never asserted.

    The empennage carries oracle-authoritative **scalars** (area, span) because
    that is all SELECT, TAILDIST and BALLOADS need; a spanwise distribution
    needs polylines, which a project may or may not enter (plan 09, T-1). A
    first draft of section 2.1 told every reader both tails were rectangles,
    which would be false for a project that had entered them -- the document
    stating an assumption the analysis did not make.
    """
    from sloads.tail_geometry import resolve_tail_planform

    project = reduce_to_oracle_inputs(io.load_project(_GA))
    section = _section_two(_doc())
    geometry = next(s for s in _flat([section]) if s.tables)

    for component, title in (("htail", "Horizontal tail"),
                             ("vtail", "Vertical tail")):
        planform = resolve_tail_planform(project, component)
        table = next(t for t in geometry.tables if t.title.startswith(title))
        basis = next(r for r in table.rows if r[0] == "Planform basis")
        assert basis[1] == osec._PLANFORM_BASIS[planform.assumed]
        # A derived planform says so in a word a reader cannot miss.
        assert ("DERIVED" in basis[1]) is planform.assumed

    # The prose warns about the rectangle only where one is actually used.
    warned = "treated as a rectangle" in " ".join(geometry.body)
    assumed = any(resolve_tail_planform(project, c).assumed
                  for c in ("htail", "vtail"))
    assert warned is assumed


def test_provenance_words_follow_the_supplied_flag_in_both_directions():
    """No fixed 'entered'/'DERIVED' can outlive the state it describes (#235).

    The reviewed Baron report derived both tail planforms and still said
    "entered" in every caption, because each surface's provenance word was a
    fixed string; the reviewed GA-6 said "generated" over entered polylines
    for the mirror reason. Both example fixtures now enter their polylines
    (#160 gave the Baron real tail geometry), so the derived direction is
    exercised on the reviewed state itself: the Baron with its tail surfaces
    stripped. Every provenance word must follow the supplied-flag through the
    one wording owner, in both directions.
    """
    # Entered direction: GA-6, polylines supplied for all three surfaces.
    section = _section_two(_doc())
    geometry = next(s for s in _flat([section]) if s.tables)
    for title in ("Horizontal tail", "Vertical tail"):
        table = next(t for t in geometry.tables if t.title.startswith(title))
        basis = next(r for r in table.rows if r[0] == "Planform basis")
        assert basis[1].startswith("entered"), basis
        assert "DERIVED" not in basis[1]
    drawn = [f for f in geometry.figures if f.key.startswith("planform_")]
    assert len(drawn) == 3
    for figure in drawn:
        assert figure.caption and "as entered" in figure.caption, figure.key
        assert "DERIVED" not in (figure.caption or ""), figure.key
    assert "DERIVED" not in " ".join(geometry.body)

    # Derived direction: the Baron as reviewed -- no tail polylines entered.
    project = io.load_project(os.path.join(_EXAMPLES, "baron_58.project.json"))
    stripped = dataclasses.replace(
        project,
        geometry=dataclasses.replace(
            project.geometry,
            surfaces=[s for s in project.geometry.surfaces
                      if s.name not in ("htail", "vtail")]))
    doc = oc.build_oracle_document(stripped, _spec())
    section = _section_two(doc)
    geometry = next(s for s in _flat([section]) if s.tables)
    for title in ("Horizontal tail", "Vertical tail"):
        table = next(t for t in geometry.tables if t.title.startswith(title))
        basis = next(r for r in table.rows if r[0] == "Planform basis")
        assert basis[1].startswith("DERIVED"), basis
        assert "entered" not in basis[1]
    for key in ("planform_htail", "planform_vtail"):
        figure = next(f for f in geometry.figures if f.key == key)
        assert figure.caption is None or figure.caption == ""
        reason = figure.absent_reason or ""
        assert "DERIVED" in reason, (key, reason)
        assert "as entered" not in reason, (key, reason)
    assert "DERIVED" in " ".join(geometry.body)


# --------------------------------------------------------------------------- #
# 2.1's planform figures (OR-45: "each carries ... its planform figures")
# --------------------------------------------------------------------------- #
def _geometry_section(doc):
    """Section 2.1, which is the first subsection of the group that has tables."""
    return next(s for s in _flat([_section_two(doc)]) if s.tables)


def _planforms(doc):
    """``{figure key: figure}`` for 2.1's planform figures."""
    return {f.key: f for f in _geometry_section(doc).figures
            if f.key.startswith("planform_")}


def test_every_main_surface_has_a_planform_figure():
    """One figure per spec row, and the spec is the three main surfaces.

    Both directions. A surface added to ``_PLANFORM_FIGURES`` without a drawing,
    or a drawing that appears without a spec row, is the same defect from either
    side: the section's figures stop being derived from a declaration and start
    being whatever the builder happened to append.
    """
    figures = _planforms(_doc())
    expected = [key for key, _p, _t, _c, _f in osec._PLANFORM_FIGURES]
    assert list(figures) == expected
    assert expected == ["planform_wing", "planform_htail", "planform_vtail"]


def test_a_planform_key_reaches_its_own_emitter():
    """The registered keys and the minted keys are the same set.

    This is a guard against a specific near-miss already in the file: the V-n
    figures key themselves ``vn_<index>``, which never matches
    ``plots_tex._EMITTERS["vn"]`` and silently falls through to the default
    emitter. It is harmless there. A planform that fell through would lose
    ``axis equal image`` and be drawn to the wrong shape -- a figure that is
    wrong about geometry while looking entirely plausible.
    """
    from sloads.report.planform_tex import PLANFORM_KEYS

    doc = _doc()
    minted = {key for key, _p, _t, _c, _f in osec._PLANFORM_FIGURES}
    # 3.1's loads-reference-axis figure is a planform too: same emitter, same
    # equal axes, minted by its own builder rather than from the 2.1 table.
    minted.add(next(f.key for s in _flat(doc.sections) for f in s.figures
                    if f.key == "planform_wing_lra"))
    assert minted == set(PLANFORM_KEYS)
    for figure in list(_planforms(doc).values()) + [
            f for s in _flat(doc.sections) for f in s.figures
            if f.key == "planform_wing_lra"]:
        assert "axis equal image" in figure_body_tex(figure)


def test_a_planform_has_a_fill_for_every_control_surface_it_draws():
    """No spec may declare more children than there are fills to tell them apart.

    ``_planform_figure`` zips the children against ``REGION_STYLES``, and a zip
    stops at the shorter: a third control surface on one parent would be dropped
    from the drawing without a word. The bound is asserted here rather than
    guarded with a runtime branch, because the fix is to add a fill, not to
    degrade the figure.
    """
    from sloads.report.planform_tex import REGION_STYLES

    for _key, _parent, _title, children, _frame in osec._PLANFORM_FIGURES:
        assert len(children) <= len(REGION_STYLES)


def test_a_surface_without_polylines_states_why_instead_of_drawing():
    """§3.4: an absent figure says why; it never renders an empty axis.

    Asserted by taking the polylines away rather than by finding a project that
    happens to lack them, so the state is reachable in the test whatever the
    shipped examples grow.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    project.geometry.surfaces = [s for s in project.geometry.surfaces
                                 if s.name != "vtail"]
    doc = oc.build_oracle_document(project, _spec())
    figure = _planforms(doc)["planform_vtail"]
    assert figure.data is None
    assert "no vertical tail leading- and trailing-edge polylines" in \
        figure.absent_reason
    assert figure_body_tex(figure) == "", "an absent figure drew an axis anyway"


def test_the_vertical_tail_is_drawn_in_its_own_frame_and_never_mirrored():
    """The fin's second coordinate is a waterline, not a butt line.

    A figure that mirrored on ``SurfaceInput.symmetric`` would draw a second fin
    hanging below the airplane, so the frame decides and the flag does not. Every
    shipped fin now enters ``symmetric: false`` -- until 2026-09-06 five of them
    said ``true`` and WINGGEOM reported each one at twice its own area and span
    (#160) -- so the flag is set here rather than borrowed from a fixture defect:
    a guard whose premise is a bug elsewhere dies when the bug is fixed.

    The waterlines are checked against the fin's own root, not against zero. The
    other half of #160 was five fins entered root-relative, which drew each one on
    the airplane centreline -- 110 in below the airplane on this project -- and
    ``y >= 0`` is true of a fin lying on the datum.
    """
    project = io.load_project(_TWIN)
    fin = project.geometry.by_name("vtail")
    assert not fin.symmetric, "a shipped fin is a single surface (#160)"
    root = min(fin.leading_edge[0][1], fin.trailing_edge[0][1])
    assert root > 0, "the fin is entered on the fuselage, not on the datum (#160)"
    project.geometry.surfaces = [
        dataclasses.replace(s, symmetric=True) if s.name == "vtail" else s
        for s in project.geometry.surfaces]

    document = oc.build_oracle_document(project, _spec())
    figure = _planforms(document)["planform_vtail"]
    assert "Waterline" in figure.data.y_label
    assert "Fuselage station" in figure.data.x_label
    # One fin outline, not two (the rudder region beside it is its own series
    # since design note 69 D-69.17 entered one), and every plotted waterline is
    # on the fin.
    outlines = [s for s in figure.data.series if s.name.startswith("Vertical tail")]
    assert len(outlines) == 1, [s.name for s in figure.data.series]
    assert all(y >= root for series in figure.data.series for y in series.y)


def test_a_planform_plots_only_entered_vertices():
    """OR-6 for a drawing: every vertex is a point the project states.

    The same assertion the envelope figures carry, for the same reason -- a
    figure is the one place the report could put a number on the page without it
    appearing in a table.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    doc = oc.build_oracle_document(project, _spec())
    for key, parent, _title, _children, frame in osec._PLANFORM_FIGURES:
        surface = project.geometry.by_name(parent)
        entered = set(surface.leading_edge) | set(surface.trailing_edge)
        if frame == "butt":
            entered |= {(x, -y) for x, y in entered}
        plotted = {osec._oriented(frame, x, y) for x, y in entered}
        for _label, x, y in _planforms(doc)[key].data.points:
            assert (x, y) in plotted, f"{key} marks a vertex nobody entered"


def test_a_planform_labels_a_region_with_the_area_its_table_prints():
    """"A number is printed once" (§3.3), extended to the figures.

    A figure that quoted an area from a second owner could disagree with the
    table directly beneath it, and the reader would have no way to tell which
    was the analysis.
    """
    section = _geometry_section(_doc())
    cells = {cell for table in section.tables for row in table.rows
             for cell in row}
    labelled = 0
    for figure in _planforms(_doc()).values():
        for series in figure.data.series:
            if ":" not in series.name:
                continue          # a region whose total area is not tabulated
            value = series.name.split(":", 1)[1].strip().split(" ")[0]
            assert value in cells, f"{series.name} quotes an untabulated number"
            labelled += 1
    assert labelled >= 4, "no figure labelled an area; the check proved nothing"


def test_a_planform_states_no_load_and_no_safety_factor():
    """G-OR-4 for the figures: section 2 marks nothing ultimate.

    The captions say so in words; this asserts it of the content, so a caption
    edited into a claim the numbers do not support fails here.
    """
    for figure in _planforms(_doc()).values():
        text = " ".join([figure.title, figure.caption]
                        + [s.name for s in figure.data.series]
                        + [figure.data.x_label, figure.data.y_label])
        assert "-ULT" not in text
        assert "SF=" not in text
        # Parenthesised: a bare "N" matches "Nothing" in the caption, and the
        # markers these used to spell (``lbs-ULT`` ...) no longer exist since
        # note 49 OR-116 -- the check is that no *load unit* appears at all.
        for unit in ("(lb)", "(lbs)", "(lb-in)", "(ft-lb)", "(N)", "(N·m)"):
            assert unit not in text


def test_a_half_entered_planform_is_refused_rather_than_drawn():
    """The figure asks the precondition owner, and says so instead of drawing.

    A one-point edge is the state the oracle GUI's curve editor persists after
    the first complete row (#71/PB-21), so it reaches a report built mid-entry.
    ``derived_geometry.require_integrable_planform`` is the single owner of that
    precondition and every other edge-polyline consumer asks it; a figure that
    did not would draw a shape nobody entered, which is worse than a traceback
    because it looks like an answer. G-OR-7 keeps the rest of the document
    building around it.
    """
    from sloads.units import UnitSystem

    project = reduce_to_oracle_inputs(io.load_project(_GA))
    wing = project.geometry.by_name("wing")
    wing.leading_edge = wing.leading_edge[:1]

    # Since design note 69 D-69.2 the configuration module integrates this same
    # planform, so 2.1's program refuses on the same precondition and the
    # section states that refusal by name (G-OR-7); the figures themselves,
    # drawn from the entered data, answer for the surface that cannot be drawn.
    doc = oc.build_oracle_document(project, _spec())
    geometry = next(s for s in _flat([_section_two(doc)]) if "Geometry" in s.title)
    assert "surface 'wing' needs >= 2 LE and TE points" in geometry.absent_reason
    figures = {f.key: f for f in osec.geometry_figures(project, system=UnitSystem.IMPERIAL)}
    assert figures["planform_wing"].data is None
    assert "cannot be drawn as entered" in figures["planform_wing"].absent_reason
    assert figure_body_tex(figures["planform_wing"]) == ""
    # The other surfaces are untouched: one bad slice does not empty the set.
    assert figures["planform_htail"].data is not None
    assert figures["planform_vtail"].data is not None


# --------------------------------------------------------------------------- #
# 2.2's weight/CG envelope figure (design note 45 WE-8)
# --------------------------------------------------------------------------- #
def _weights_section(doc):
    """Section 2.2, selected by the figure key it owns."""
    return next(s for s in _flat([_section_two(doc)])
                if any(f.key == "weight_cg" for f in s.figures))


def _weight_cg(doc):
    return next(f for f in _weights_section(doc).figures if f.key == "weight_cg")


def test_the_weight_cg_figure_draws_both_loading_edges():
    """The reason note 45 exists: half the envelope is the misleading half.

    On the GA6 the forward edge never leaves the structural box while the aft
    edge runs 2.2 in past the aft-gross limit, so a figure carrying only the
    forward one reads as containment where there is none."""
    data = _weight_cg(_doc()).data
    names = [s.name for s in data.series]
    assert "Forward loading envelope" in names and "Aft loading envelope" in names
    forward = next(s for s in data.series if s.name.startswith("Forward"))
    aft = next(s for s in data.series if s.name.startswith("Aft"))
    assert max(aft.x) > max(forward.x)
    # Both edges start at the minimum flight weight and end at the full loading.
    assert (forward.x[0], forward.y[0]) == (aft.x[0], aft.y[0])
    assert (forward.x[-1], forward.y[-1]) == (aft.x[-1], aft.y[-1])


def test_the_weight_cg_figure_reaches_its_own_emitter_and_closes_its_limits():
    """The limit envelope is drawn closed, not as three loose rules.

    Guards the ``vn_{index}`` fall-through class the planform figures were
    written against: ``weight_cg`` must hit ``_EMITTERS["weight_cg"]`` exactly."""
    figure = _weight_cg(_doc())
    tex = figure_body_tex(figure)
    assert tex and tex.count("addplot") >= 4
    polygon = next(s for s in figure.data.series if s.name == "Structural limits")
    assert (polygon.x[0], polygon.y[0]) == (polygon.x[-1], polygon.y[-1])


def test_the_weight_cg_figure_states_its_limits_in_pct_mac_and_draws_the_reach():
    """#386 (review B6 / C4): a reference line per structural limit labelled
    in % MAC through the one resolver, and the closed band of CG the data base
    can reach at each entered weight, under the limit polygon."""
    from sloads.derived_geometry import mac_reference, station_to_pct_mac
    from sloads.mass_distribution import envelope_point_reach

    project = reduce_to_oracle_inputs(io.load_project(_GA))
    figure = _weight_cg(_doc())
    data = figure.data
    ref = mac_reference(project)
    labels = {label.split(" ")[0] + " " + label.split(" ")[1]: x for label, x in data.vlines}
    assert set(labels) == {"fwd regardless", "fwd gross", "aft gross"}
    for label, x in data.vlines:
        pct = float(label.split("% MAC")[0].split()[-1])
        assert abs(station_to_pct_mac(x, ref) - pct) < 0.01, label
    band = next(s for s in data.series if s.name == "Reachable CG of the data base")
    assert band.closed and band.marker is False
    reach = sorted((r for r in envelope_point_reach(project) if r.fwd_x is not None),
                   key=lambda r: r.weight_lb)
    assert len(band.x) == 2 * len(reach)
    assert band.x[:len(reach)] == [r.fwd_x for r in reach]
    assert band.y[:len(reach)] == [r.weight_lb for r in reach]
    tex = figure_body_tex(figure)
    assert "% MAC" in tex.replace("\\%", "%") or "MAC" in tex


def test_the_weight_cg_figure_marks_every_entered_case_once():
    """Every CG case is marked; cases sharing a point share one marker.

    On the GA6 ``fwd light`` and ``CG3`` are the same loading (2800 lb @ 72.64),
    and two labels on one diamond is a smudge rather than information. The
    merge is ``PlotData.marked_points``, which both renderers draw (#256)."""
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    marked = _weight_cg(_doc()).data.marked_points()
    entered = {(c.xcg, c.weight_lb) for c in project.weight.cg_cases}
    assert len(marked) == len(entered)
    named = {n for label, _x, _y in marked for n in label.split(" / ")}
    assert named == {c.name for c in project.weight.cg_cases}
    assert any(" / " in label for label, _x, _y in marked)


def test_the_envelope_vertex_table_is_wtenv_s_own_result():
    """G-OR-3: the table reproduces WTENV, it does not re-sweep the loadings."""
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    table = next(t for t in _weights_section(_doc()).tables
                 if t.title == "Loading envelope vertices")
    result = registry.get("weight_envelope")(project)
    printed = {row[0]: row[1:] for row in table.rows}
    for title, prefix, edge in (("Forward loading envelope", "point", "Forward"),
                                ("Aft loading envelope", "aft_point", "Aft")):
        condition = next(c for c in result.conditions if c.title.startswith(title))
        values = {v.key: v.value for v in condition.values}
        count = sum(1 for k in values if k.endswith("_weight"))
        assert count and sum(1 for r in table.rows if r[0].startswith(edge)) == count
        for i in range(1, count + 1):
            assert printed[f"{edge} {i}"] == [
                format_value(values[f"{prefix}_{i}_weight"], "lb"),
                format_value(values[f"{prefix}_{i}_station"], "in"),
                format_value(values[f"{prefix}_{i}_waterline"], "in")]


def test_the_weight_cg_figure_states_no_load_and_no_safety_factor():
    """G-OR-4: section 2 marks nothing ultimate and states no safety factor."""
    figure = _weight_cg(_doc())
    text = f"{figure.caption} {figure.data.x_label} {figure.data.y_label}"
    assert "-ULT" not in text and "SF" not in text
    assert "lb" in figure.data.y_label and "in" in figure.data.x_label


def test_a_project_with_no_weight_database_says_why_instead_of_drawing():
    """G-OR-7 / §3.4: an absent figure states its reason, never an empty axis.

    Tested at the builder, because through the *document* an empty weight data
    base takes WTONECG down with it and 2.2 goes ABSENT as a whole — OR-32's
    business, asserted below, not this figure's. The branch still earns its
    keep: the figure is built from a project, and a caller that reaches it with
    no loadings must get the sentence rather than an axis with nothing in it."""
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    project.weight.items = []
    figure = osec._weight_cg_figure(project, UnitSystem.IMPERIAL)
    assert figure.data is None
    assert "no itemized weight data base" in figure.absent_reason
    assert figure_body_tex(figure) == ""
    assert osec._envelope_vertex_table(None, UnitSystem.IMPERIAL) is None

    # And the document-level truth: the subsection is absent, figure and all.
    doc = oc.build_oracle_document(project, _spec())
    entry = next(e for e in doc.plan if e.title == "Weight and Mass Properties")
    assert entry.state is oc.SectionState.ABSENT
    assert not [f for s in _flat(doc.sections) for f in s.figures
                if f.key == "weight_cg"]
    assert "Loading envelope vertices" not in [
        t.title for s in _flat(doc.sections) for t in s.tables]


def test_the_limit_envelope_is_omitted_rather_than_half_drawn():
    """A limit envelope missing a side reads as permission.

    With no entered CG limits the loading edges still draw and the caption says
    the limits are absent -- the one way this figure could actively mislead is
    by showing a boundary that is not the airplane's."""
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    project.weight.envelope = None
    figure = _weight_cg(oc.build_oracle_document(project, _spec()))
    assert figure.data is not None
    assert [s.name for s in figure.data.series] == [
        "Forward loading envelope", "Aft loading envelope"]
    assert "CG limits are not entered" in figure.caption


# --------------------------------------------------------------------------- #
# Section 3 -- Wing Loads (OR-8 iteration 3, note 44 §11, ORACLE_REPORT.md 3.4)
# --------------------------------------------------------------------------- #
def _section_three(doc):
    """The Wing Loads section of ``doc``."""
    entry = next(e for e in doc.plan if e.step_key == "wing_loads")
    return next(s for s in _flat(doc.sections)
                if s.title == oc.heading(entry.number, entry.title))


def _appendix(doc, title):
    """The appendix section carrying ``title``."""
    return next(s for s in doc.sections
                if s.title == oc.appendix_heading(title))


def _wing_tables(doc):
    """Every table section 3 and its appendix print."""
    return ([t for s in _flat([_section_three(doc)]) for t in s.tables]
            + [t for s in _flat([_appendix(doc, oc.WING_LOAD_STATIONS)])
               for t in s.tables])


def test_the_wing_section_renders_its_five_subsections_numbered_by_the_owner():
    """3.1 ... 3.5, and the numbers come from the numbering owner. The rolling
    conditions went in at 3.3 (design note 52, D-52.6) and moved the two after
    it without a single hand-typed number changing.

    A builder that titled its own subsections "3.1" would be a second numbering
    scheme -- one that cannot renumber itself when a section is inserted above
    it, which is exactly the defect ``section_number`` exists to prevent one
    level up (F-R2).
    """
    doc = _doc()
    section = _section_three(doc)
    entry = next(e for e in doc.plan if e.step_key == "wing_loads")
    assert [s.title for s in section.subsections] == [
        oc.heading(oc.subsection_number(entry.number, index), title)
        for index, title in enumerate(
            ["Wing input data", "Load cases and sign convention",
             "Rolling conditions", "Load cases assessed",
             "Critical load distributions"])]


def test_wing_loads_is_appendix_b_and_the_reservation_held_its_place():
    """G-OR-22/G-OR-131 -- the reserved slot letters the appendix that follows it.

    The whole point of OR-50: shipping the wing-load appendix into an empty tuple
    would have printed it as Appendix A and moved it to B the moment slot A
    landed, so an issue signed in between would have disagreed with its own
    reissue. OR-194 **filled** that slot rather than vacating it, which is the
    other half of the same argument and the reason this assertion is unchanged
    in its second clause: B is still B.
    """
    assert oc.appendix_letter(oc.VN_CONDITIONS) == "A"
    assert oc.appendix_letter(oc.WING_LOAD_STATIONS) == "B"
    titles = [s.title for s in _doc().sections]
    # Sliced from the first appendix rather than from the end of the document:
    # a later iteration adds a slot behind these two, and the fact under test is
    # that slot A holds the V-n register and the wing follows it -- not how many
    # appendices there happen to be.
    first = titles.index(oc.appendix_heading(oc.VN_CONDITIONS))
    assert titles[first:first + 2] == [oc.appendix_heading(oc.VN_CONDITIONS),
                                       "Appendix B: Wing loads by station"]


def test_the_input_echo_is_gone_and_nothing_points_at_it():
    """OR-194: the echo is retired, and the project file is named in its place.

    The reservation is spent, so the two facts that used to be asserted about a
    *reserved* slot become one about a retired one: no symbol, no dangling
    reference, and the sentence that used to carry the forward reference now
    points at slot A's real contents instead.
    """
    doc = _doc()
    assert not hasattr(oc, "INPUT_ECHO")
    assert "Input echo" not in [a.title for a in oc.APPENDICES]
    prose = "\n".join(oc.group_prose("loads_configuration"))
    assert "project file" in prose, "the echo is dropped but not replaced"
    # The reference resolves now that slot A is built -- and it is the *report's*
    # own Appendix A, not the theory manual's, which the introduction cites by
    # name and must go on citing.
    assert "(see Appendix A)" in prose
    assert oc.appendix_ref(oc.VN_CONDITIONS) == "Appendix A"
    vn = _appendix(doc, oc.VN_CONDITIONS)
    assert vn.tables and not vn.absent_reason


def _htail_lra_table(doc):
    """§5.1's loads-reference-axis station table (the h-tail's, not the fin's)."""
    return next(t for s in _flat(doc.sections) for t in s.tables
                if t.title.startswith("Loads reference axis by station")
                and "butt line is the coordinate" in (t.note or ""))


def test_the_htail_station_waterline_states_its_provenance_in_both_directions():
    """#236 (2026-09-08 review R12): no placeholder printed as a coordinate.

    The reviewed GA-6 printed WL 78.5 -- the wing root -- for every h-tail load
    station in §5.1 and Appendix D under a note calling it airplane axes, while
    the airplane's h-tail sits at WL 111; an analyst importing the points placed
    the tail 32.5 in low with no way to know. ``h_tail_z`` is now a real input
    read by the one owner (``tail_geometry.h_tail_waterline``), and both tables
    state the waterline's provenance from that owner: entered where it is,
    ASSUMED-and-said where it is not.
    """
    # Entered direction: the GA-6 enters h_tail_z = 32.5 -> WL 111.
    doc = _doc()
    table = _htail_lra_table(doc)
    assert all(row[3] == format_value(111.0) for row in table.rows), table.rows
    assert "entered h-tail offset (h_tail_z)" in table.note
    assert "ASSUMED" not in table.note
    appendix = _appendix(doc, oc.HTAIL_LOAD_STATIONS)
    note = appendix.tables[0].note
    assert "entered h-tail offset (h_tail_z)" in note
    # The fin's twin table says nothing about h_tail_z -- the sentence is the
    # h-tail's alone.
    vtail_table = next(t for s in _flat(doc.sections) for t in s.tables
                     if t.title.startswith("Loads reference axis by station")
                     and t is not table)
    assert "h_tail_z" not in (vtail_table.note or "")

    # Assumed direction: the reviewed state -- no h_tail_z entered. Since
    # D-54.4 the GA-6 cannot reproduce the reviewed defect at all: its own
    # h-tail mass item (WL 111) outranks the wing-root plane, so blanking
    # h_tail_z moves the *provenance* to ASSUMED mass-item while the printed
    # coordinate stays the surface's true height, not 78.5.
    project = io.load_project(_GA)
    blank = dataclasses.replace(
        project, geometry=dataclasses.replace(
            project.geometry, parametric=dataclasses.replace(
                project.geometry.parametric, h_tail_z=0.0)))
    doc = oc.build_oracle_document(blank, _spec())
    table = _htail_lra_table(doc)
    assert all(row[3] == format_value(111.0) for row in table.rows), table.rows
    assert "ASSUMED" in table.note
    assert "h-tail mass" in table.note
    note = _appendix(doc, oc.HTAIL_LOAD_STATIONS).tables[0].note
    assert "ASSUMED" in note and "h-tail mass" in note


def test_no_load_the_wing_section_prints_is_marked_ultimate():
    """G-OR-20/G-OR-21, inverted by note 49 OR-89/OR-116/OR-94a.

    Section 3 delivers LIMIT: the value is the analysis's own and the case's
    factor is stated in the ``SF`` column. So the assertion is the mirror of
    what it was -- **no** load column carries ``-ULT`` -- which is what makes
    the section readable against Appendix A, itself a limit oracle. The marker
    survives only on a case computed already ultimate (OR-118), and no wing case
    is one, which ``test_applied`` asserts from the applied-load side.
    """
    doc = _doc()
    for table in _wing_tables(doc):
        for column in table.columns:
            assert "-ULT" not in column, (table.title, column)


def test_the_wing_root_loads_are_the_limit_result_with_the_factor_stated():
    """G-OR-21 -- the printed value is the analysis's own, unscaled.

    Renamed and inverted with note 49 OR-116: the report prints the calc's
    number and states the factor beside it, rather than multiplying once.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    result = registry.get("net_loads")(project)
    table = next(t for t in _wing_tables(_doc())
                 if t.title.startswith("Wing root loads"))
    column = table.columns.index("Root shear Sz (lb)")
    for row, condition in zip(table.rows, result.conditions):
        limit = next(v.value for v in condition.values
                     if v.key == "root_shear_sz")
        assert row[column] == format_value(limit)
        assert row[table.columns.index("SF")] == format_value(
            condition.safety_factor)


def test_every_wing_torsion_names_the_axis_it_is_stated_about():
    """G-OR-23 -- a torsion whose axis is unstated is not a load (OR-51).

    **Corrected 2026-09-07.** This gate asserted ``25% chord`` and explained it
    as a ruling: *"the oracle projection resets the loads reference axis to the
    quarter chord... the report cannot print a 40 % chord torsion."* That was
    not a ruling, it was a defect being described. OR-51 says the opposite in
    its own words -- *"``ga6_normal`` enters ``ref_axis: 0.4``, so its wing
    torsion is delivered about the LRA 40 % chord with the 25 %-chord oracle
    value beside it -- the report must not print one and call it the other"* --
    and the reason the document printed 25 % was that
    ``geometry.surfaces[].ref_axis_pct`` sat outside the oracle input set and
    was reset to its default before the report read it (found building section
    6, note 44 section 17; the field is ``supplied`` now).

    So the axis is read from the **project**, not typed here: a literal would
    only re-pin whichever value the reduction happens to leave behind.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    wing = project.geometry.by_name("wing")
    axis = f"{wing.ref_axis * 100:.0f}% chord"
    assert axis == "40% chord", (
        "the fixture no longer enters a loads reference axis away from the "
        "quarter chord, so this gate can no longer tell the two apart")
    doc = _doc()
    torsions = [c for t in _wing_tables(doc) for c in t.columns
                if c.startswith("Root torsion") or c.startswith("Myy")]
    assert torsions
    assert any(axis in c for c in torsions) or all(
        axis in (t.note or "") for t in _wing_tables(doc)
        if any(c.startswith("Myy") for c in t.columns))
    figure = next(f for s in _flat([_section_three(doc)]) for f in s.figures
                  if f.key == "wing_torsion_myy")
    assert axis in figure.title


def test_the_span_load_is_drawn_at_zero_unit_and_the_airplanes_own_clmax():
    """G-OR-24 -- three curves, and CLmax is an owner rather than a constant."""
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    clmax = project.aero_coeffs.cruise.stall_cl
    figure = next(f for s in _flat([_section_three(_doc())]) for f in s.figures
                  if f.key == "wing_span_load")
    names = [s.name for s in figure.data.series]
    assert names[:2] == ["CL = 0 (basic distribution)", "CL = 1.0"]
    assert names[2] == f"CL = CLmax = {format_value(clmax)}"
    assert "LIMIT" in figure.title and "LIMIT" in figure.caption


def test_the_span_load_curves_are_airloads_own_distribution():
    """OR-52 -- the report calls the owner once per CL, it does not combine.

    Asserted by equality with the module's own table rather than by inspecting
    the call: a report that reproduced the additive/basic sum itself would drift
    from AIRLOADS the first time the method moved, and would pass any test that
    only checked the shape of the curve.
    """
    import dataclasses as _dc

    from sloads.modules.airloads import resolve_aero_surfaces, schrenk_distribution

    project = reduce_to_oracle_inputs(io.load_project(_GA))
    surface = project.geometry.by_name("wing")
    aero = next(a for a in resolve_aero_surfaces(project) if a.name == "wing")
    figure = next(f for s in _flat([_section_three(_doc())]) for f in s.figures
                  if f.key == "wing_span_load")
    for series, cl in zip(figure.data.series,
                          [0.0, 1.0, project.aero_coeffs.cruise.stall_cl]):
        table = schrenk_distribution(surface, _dc.replace(aero, target_cl=cl))
        assert series.y == pytest.approx(table.ccl_total)
        assert series.x == pytest.approx(table.ye)


def test_a_project_with_no_landing_section_data_says_so_and_draws_nothing():
    """G-OR-25 -- the missing half is stated, never filled with the clean set.

    Printing the clean curves under a flaps-down heading would be the one failure
    mode that matters here (OR-53).
    """
    from fixtures import clean_project

    figure = osec.wing_span_load_figures(clean_project(), system=UnitSystem.IMPERIAL)[1]
    assert figure.key == "wing_span_load_flaps" and figure.data is None
    assert "enters no landing section data" in figure.absent_reason


def test_the_flaps_down_span_load_is_the_landing_wings_own():
    """Design note 89: AIRLOADS' distribution on the landing section data at 0, 1.0
    and the flaps-down set's own ``stall_cl``, stepping at the flap's end."""
    import dataclasses as _dc

    from sloads.modules.airloads import flaps_down_aero, schrenk_distribution

    project = io.load_project(_GA)
    figures = osec.wing_span_load_figures(project, system=UnitSystem.IMPERIAL)
    clean, flaps = figures
    landing = flaps_down_aero(project.aero.by_name("wing"))
    for series, cl in zip(flaps.data.series, [0.0, 1.0, project.aero_coeffs.flaps_down.stall_cl],
                          strict=True):
        table = schrenk_distribution(project.geometry.by_name("wing"),
                                     _dc.replace(landing, target_cl=cl))
        assert series.y == pytest.approx(table.ccl_total)
    assert flaps.data.series[0].y != pytest.approx(clean.data.series[0].y)


def test_the_flaps_down_conditions_are_tabled_with_what_they_are_the_extreme_of():
    from fixtures import clean_project, on_half_chord

    def titles(project):
        _, envelope = osec._wing_selection(project)
        return osec._flaps_down_table(project, envelope, UnitSystem.IMPERIAL)

    assert titles(clean_project()) is None
    rows = titles(io.load_project(_GA)).rows
    assert [r[0] for r in rows] == ["FDUP", "FDDN / FDTN", "FDAF"]
    # [MCMASTER-1996]'s airplane, design note 89 section 3: -77,684 lb-in about the LRA,
    # found with the wing panel on the 50 % chord line (#508).
    rows = titles(on_half_chord(io.load_project(_GA))).rows
    assert float(rows[1][6].replace(",", "")) == pytest.approx(-77_684, rel=1e-3)


def test_the_wing_cases_are_one_set_seen_four_ways():
    """G-OR-26 -- 3.2, 3.3, 3.4 and the appendix state the same cases.

    Four projections of SELECT's own subset (OR-55). A section that registered
    three cases and plotted two would be describing an analysis nobody ran.
    """
    doc = _doc()
    register = next(t for t in _wing_tables(doc)
                    if t.title == "Wing load cases run")
    summary = next(t for t in _wing_tables(doc)
                   if t.title.startswith("Wing root loads"))
    stations = next(t for t in _wing_tables(doc)
                    if t.title.startswith("Applied wing loads by station"))
    cases = [row[0] for row in register.rows]
    assert cases and [row[0] for row in summary.rows] == cases
    assert sorted({row[0] for row in stations.rows}) == sorted(cases)
    for figure in [f for s in _flat([_section_three(doc)]) for f in s.figures
                   if f.key.startswith("wing_") and f.data is not None
                   # Three input figures, not case projections: the span load, flaps
                   # up and down, and the spanwise mass (design note 71 D-71.10).
                   and f.key not in ("wing_span_load", "wing_span_load_flaps",
                                     "wing_mass_span")]:
        assert [s.name.split()[0] for s in figure.data.series] == cases


def _appendix_tables(doc):
    """``(B.1 applied, B.2 cumulative)``."""
    subs = _appendix(doc, oc.WING_LOAD_STATIONS).subsections
    return subs[0].tables[0], subs[1].tables[0]


def test_the_appendix_separates_the_applied_loads_from_the_carried_ones():
    """OR-56, restated 2026-09-03 -- B.1 is a deck, B.2 is what it should return.

    They were one table with both sets of columns, which invited exactly the
    reading that put this section's purpose at risk: a difference of the
    cumulative column taken for an applied load. Two tables, two headings.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    from sloads.modules.net_loads import build_net_loads, loads_ref_axis_results
    net = loads_ref_axis_results(project, build_net_loads(project).wing_net)
    applied, carried = _appendix_tables(_doc())

    for column in ("Fx (lb)", "Fy (lb)", "Fz (lb)",
                   "Mx (lb-in)", "My (lb-in)", "Mz (lb-in)"):
        assert column in applied.columns
        assert column not in carried.columns
    for column in ("Sz (lb)", "Mxx (lb-in)", "Myy (lb-in)"):
        assert column in carried.columns
        assert column not in applied.columns

    # B.2 is the cumulative table and is still station-for-station: its first
    # row is the root station's carried shear.
    station = net[0].stations[0]
    assert carried.rows[0][carried.columns.index("Sz (lb)")] == format_value(
        station.sz, "lb")
    # B.1 is the **delivered** applied set, which note 56 D-56.9 states at the
    # beam's grids -- so its first row is a grid's summed load, not the root
    # station's own. Checked against the owner rather than against a station,
    # which is the point of the separation this test is named for: reading a
    # B.1 row as a station quantity is the confusion it exists to prevent, and
    # asserting one here would have re-introduced it from the test side.
    from sloads.report import applied as ap

    first = ap.applied_loads("wing", net, project)[0]
    assert applied.rows[0][applied.columns.index("Fz (lb)")] == format_value(first.fz, "lb")


def test_the_cumulative_table_carries_the_chord_bending():
    """OR-71 -- B.2 prints Mzz, the fifth column the closure gate names.

    It was omitted as "not delivered by this analysis", which was never true of
    the number: ``net_loads`` publishes it, the root value is oracle-locked
    (Appendix A p222), ``wing_span_loads.csv`` prints it, and at the root it is
    larger than the torsion beside it on four of the five example cases.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    from sloads.modules.net_loads import build_net_loads, loads_ref_axis_results
    net = loads_ref_axis_results(project, build_net_loads(project).wing_net)
    _applied, carried = _appendix_tables(_doc())

    assert "Mzz (lb-in)" in carried.columns
    column = carried.columns.index("Mzz (lb-in)")
    row = 0
    for result in net:
        for station in result.stations:
            assert carried.rows[row][column] == format_value(
                station.mzz, "lb-in")
            row += 1
    assert row == len(carried.rows)


def test_the_cumulative_table_says_its_moments_are_the_beams_own():
    """OR-73 -- B.2's note restates the sign rather than only cross-referencing.

    B.2's Mzz and B.1's Mz are opposite in sense, and B.1's Mz is identically
    zero, so a reader who never reaches the notation table has nothing on the
    page to warn them. The note states it and names 3.2 as the definition.
    """
    _applied, carried = _appendix_tables(_doc())
    assert "negation of a body-axis Mz" in carried.note
    assert "positive-magnitude bending integrals" in carried.note


def test_the_cumulative_table_states_each_cases_factor_in_its_own_row():
    """G-OR-20's per-row half for B.2 (#229 defect 2).

    B.2 was the one station table without an ``SF`` column, and its note ended
    in the fragment *"...Its safety factor."* -- a claim of statement with no
    statement. The column is read back against the owner case by case, like its
    fuselage twin's.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    from sloads.modules.net_loads import build_net_loads, loads_ref_axis_results
    net = loads_ref_axis_results(project, build_net_loads(project).wing_net)
    _applied, carried = _appendix_tables(_doc())

    assert carried.columns[-1] == "SF"
    row = 0
    for result in net:
        for _station in result.stations:
            assert carried.rows[row][-1] == format_value(result.safety_factor)
            row += 1
    assert row == len(carried.rows)
    # The dangling fragment is gone and the claim is the complete sentence.
    assert "Its safety factor." not in carried.note
    assert "states in its own row the factor it does not apply" in carried.note


def test_the_appendix_intro_claims_the_run_set_and_states_the_envelope_gap():
    """#229 defect 1 -- Appendix B describes its own tables, honestly.

    The intro claimed *"every selected case"* while the tables carry the entered
    set, which replaced the selection (C210-30) -- W-02/03/04 are selection-named
    in the registers and have no station tables here. And the appendix repeats
    3.2's not-enveloping sentence through the same owner, because the reader of
    an appendix must not need 3.2 to learn the document holds no down-bending
    wing case (#165).
    """
    for path in (_GA, _TWIN):
        project = reduce_to_oracle_inputs(io.load_project(path))
        from sloads.modules.net_loads import (
            build_net_loads,
            loads_ref_axis_results,
        )
        net = loads_ref_axis_results(project, build_net_loads(project).wing_net)
        body = _appendix(_doc(path), oc.WING_LOAD_STATIONS).body
        text = " ".join(body)
        assert "every selected case" not in text, path
        assert "every case run" in text, path
        sentence = osec._negative_case_sentence(net, where="appendix")
        assert sentence and sentence in body, path
        # Both shipped sets are positive-only (#165), so what the owner returns
        # here is the warning, not the roster -- the case this gate exists for.
        assert "do not envelop the wing" in sentence, path


def test_every_load_table_states_the_factor_it_does_not_apply():
    """G-OR-20/G-OR-4 swept over the whole document (#229, rule 4).

    Every table delivering loads -- marked ``(LIMIT)`` in its title, which
    G-OR-74's rendered-band gate makes the reliable marker -- states the 14 CFR
    23.303 factor: an ``SF`` column when it varies by case, or a note stating
    the value and that it is applied to nothing. The sweep found B.2 and
    the ground moment table claiming statement without stating anything.

    The note's value is read from the table's own rows (#528,
    ``_stated_factor_phrase``): "the safety factor 1.500 of its load type", or
    the range where the rows differ. It is never a number written in the
    sentence.
    """
    import re

    for path in (_GA, _TWIN):
        doc = _doc(path)
        limit_tables = [t for s in _flat(doc.sections) for t in s.tables
                        if "LIMIT" in t.title]
        assert len(limit_tables) > 20, path
        for table in limit_tables:
            note = table.note or ""
            in_column = "SF" in table.columns
            in_note = bool(re.search(r"the safety factor (of its load type, from )?"
                                     r"[0-9]\.[0-9]{3}", note)
                           and ("applied to none" in note
                                or "applied to nothing" in note))
            assert in_column or in_note, (path, table.title)


def test_every_cumulative_column_is_also_plotted():
    """OR-72, superseding OR-55 -- the five columns of B.2 are 3.4's five figures.

    OR-55 left chord bending unplotted as a load "nobody reads off a plot"; at
    the root it exceeds the torsion that does get a figure on four of the five
    example cases. Tying the figure list to the column list keeps the next
    column from arriving unplotted by omission rather than by decision.
    """
    doc = _doc()
    _applied, carried = _appendix_tables(doc)
    tabulated = [c.split(" (")[0] for c in carried.columns
                 if c.split(" (")[0] not in ("Case", "Station", "Y", "SF")]
    plotted = [f.title.split(" (")[0].split()[-1]
               for s in _flat([_section_three(doc)]) for f in s.figures
               if f.key.startswith(("wing_shear", "wing_bending",
                                    "wing_torsion", "wing_chord"))]
    assert tabulated == ["Sz", "Sx", "Mxx", "Myy", "Mzz"]
    assert sorted(plotted) == sorted(tabulated)


def test_the_applied_table_carries_the_point_every_load_acts_at():
    """A force without its point is half a load definition (owner review).

    X and Z were dropped to 3.1 when the table overflowed; an appendix a
    structural model is built from cannot make the reader fetch half the load
    definition from another section.
    """
    applied, carried = _appendix_tables(_doc())
    for axis in ("X (in)", "Y (in)", "Z (in)"):
        assert axis in applied.columns
    # The cumulative table keys on the station and does not repeat them.
    assert "X (in)" not in carried.columns


def test_the_appendix_table_and_the_exported_csv_are_one_load_set():
    """The SSOT gate: B.1 and ``wing_applied_loads.csv`` are two views of one list.

    The stress analyst reads the appendix and loads the CSV; if the two were
    built by separate row assemblers they could disagree about what is applied,
    and nothing would say which one the deck was solved from. Both go through
    ``applied.applied_load_rows``, and this asserts they still do -- row
    for row, value for value.
    """
    import csv as _csv

    from sloads.report.applied import applied_load_csv

    project = reduce_to_oracle_inputs(io.load_project(_TWIN))
    from sloads.modules.net_loads import build_net_loads, loads_ref_axis_results
    net = loads_ref_axis_results(project, build_net_loads(project).wing_net)

    applied, _carried = _appendix_tables(_doc(_TWIN))
    from sloads.report.methods import strip_comment_lines

    rows = list(_csv.DictReader(
        strip_comment_lines(applied_load_csv(net, project=project)).splitlines()))
    assert len(rows) == len(applied.rows)
    ci = {c: applied.columns.index(c) for c in applied.columns}
    for table_row, csv_row in zip(applied.rows, rows):
        assert table_row[ci["Station"]] == csv_row["Station"]
        for col in ("X (in)", "Fx (lb)", "Fy (lb)", "Fz (lb)",
                    "Mx (lb-in)", "My (lb-in)", "Mz (lb-in)"):
            key = col
            # ``rel_tol`` as well as ``abs_tol``: the appendix cell is rendered
            # by ``format_value`` at four significant figures and the CSV
            # carries the full value, so a large component cannot agree to 1.0
            # -- ``-14464`` prints as ``-1.446e+04``. Invisible until note 56
            # D-56.9, because Mx was identically zero on every row before the
            # set was summed onto the beam's grids; the lever-arm couples made
            # it large enough for the display precision to show. The rendering
            # itself is #161's row. Both sides are still one list -- that is
            # what this gate is for, and 5e-4 cannot hide a second assembler.
            assert math.isclose(float(table_row[ci[col]].replace(",", "")),
                                float(csv_row[key]), rel_tol=5e-4, abs_tol=1.0), (
                f"{col} disagrees on station {csv_row['Station']}")


def test_every_concentrated_wing_mass_reaches_the_applied_set():
    """The Baron's four wing masses, in the set the deliverable states.

    Without them the applied set is short by most of the inertia relief -- the
    defect the OR-15 admission of 2026-09-03 was granted to fix, #166 -- and a
    short deck reads exactly like a complete one. **That** is what this gate is
    for, and it is unchanged.

    **What changed is the labelling, and it is a real loss worth naming.** Until
    note 56 D-56.9 each mass was its own appendix row, captioned with its own
    name ("Engine+prop+nacelle"), because the appendix was the station-level
    set. The delivered set is now summed onto the beam's grids, so a mass is
    added into the row of the grid nearest it and its *name* is no longer a row
    caption anywhere in the appendix. The mass's identity, position and weight
    are in the weights input tables, which is where a reader looks for an item;
    what the appendix promises is the load a model is given, and that is exactly
    what a grid row now is.

    So the gate is asserted where the claim lives: the masses are named in the
    station-level set, and their force is present in the delivered one. A set
    that dropped them fails the second assertion by their whole weight, which is
    the failure #166 was about.
    """
    project = reduce_to_oracle_inputs(io.load_project(_TWIN))
    from sloads.modules.net_loads import build_net_loads, loads_ref_axis_results
    from sloads.report import applied as ap

    net = loads_ref_axis_results(project, build_net_loads(project).wing_net)
    points = [pl for r in net for pl in r.point_loads]
    assert points, "the Baron enters concentrated wing masses"

    station = ap.station_applied_loads("wing", net, project)
    named = {r.label for r in station}
    for pl in points:
        assert pl.name in named, pl.name

    # The delivered set carries their force -- summed, not dropped. Compared
    # against the station set's own total, so this cannot pass by both sides
    # losing the masses together.
    delivered = ap.applied_loads("wing", net, project)
    assert math.isclose(math.fsum(r.fz for r in delivered),
                        math.fsum(r.fz for r in station), rel_tol=1e-9)
    without = math.fsum(r.fz for r in station if r.label not in {p.name for p in points})
    assert not math.isclose(math.fsum(r.fz for r in delivered), without, rel_tol=1e-6), (
        "the delivered set matches the station set with the masses removed -- "
        "the concentrated masses are not reaching it (#166)")


def test_the_appendix_is_landscape_and_starts_a_fresh_page():
    """Back matter a reader turns to, not one that trails the section before it."""
    doc = _doc()
    station_appendix = _appendix(doc, oc.WING_LOAD_STATIONS)
    assert station_appendix.landscape and station_appendix.page_break
    vn = _appendix(doc, oc.VN_CONDITIONS)
    assert vn.landscape and vn.page_break, (
        "Appendix A carries nineteen columns (note 44 OR-196) and starts a page "
        "like every other appendix")

    tex = ol.render_oracle_document(doc)
    assert r"\usepackage{pdflscape}" in tex
    # Balanced, and one block per landscape section **plus** each body table that
    # had to be turned to hold its own columns (2026-09-07, owner: a table that
    # cannot be set upright is turned rather than made to overprint itself).
    # Asserted as a floor and a balance rather than an equality, so a turned
    # table is not a failure here -- `test_report_latex.py` owns which tables
    # are turned and why.
    landscape = [s for s in _flat(doc.sections) if s.landscape]
    assert landscape
    opens = tex.count(r"\begin{landscape}")
    assert opens == tex.count(r"\end{landscape}")
    assert opens >= len(landscape)


def test_the_appendix_subsections_are_lettered_from_their_parent():
    """B.1 and B.2 -- composed by the numbering owner, never typed (F-R2)."""
    subs = _appendix(_doc(), oc.WING_LOAD_STATIONS).subsections
    letter = oc.appendix_letter(oc.WING_LOAD_STATIONS)
    assert [s.title.split()[0] for s in subs] == [f"{letter}.1", f"{letter}.2"]


def test_section_three_defines_every_symbol_its_tables_use():
    """The notation table is the one owner of increment-versus-cumulative.

    A column heading anywhere in section 3 or its appendix names a symbol from
    it; a heading that named something else would be a definition living only in
    the reader's head.
    """
    doc = _doc()
    notation = next(t for t in _wing_tables(doc) if t.title == "Notation")
    defined = {row[0] for row in notation.rows}
    assert {"X", "Y", "Z", "Fx", "Fy", "Fz", "Mx", "My", "Mz",
            "Sz", "Sx", "Mxx", "Myy", "Mzz"} <= defined
    senses = {row[0]: row[3] for row in notation.rows}
    assert senses["Fz"] == "increment" and senses["Sz"] == "cumulative"
    assert senses["My"] == "increment" and senses["Myy"] == "cumulative"
    assert senses["Mzz"] == "cumulative"

    applied, carried = _appendix_tables(doc)
    for table in (applied, carried):
        for column in table.columns:
            symbol = column.split(" (")[0]
            # Identifiers and the in-band factor, not load symbols: they name a
            # row, they do not name a quantity the notation has to define.
            if symbol in ("Case", "Station", "GID", "SF"):
                continue
            assert symbol in defined, f"{symbol!r} is used but not defined"

    # 3.3's headings are prose built from ``LoadValue.label``, so the symbol they
    # name is read off the value's own ``symbol`` field rather than parsed back
    # out of the text (OR-74). Parsing was never a usable rule -- "Root torsion
    # Myy (25% chord)" does not end in its symbol -- which is how "Root chord
    # bending Mzz" shipped naming a symbol the notation did not define.
    result = registry.get("net_loads")(io.load_project(_GA))
    for condition in result.conditions:
        for value in condition.values:
            assert value.symbol, f"{value.label!r} states no notation symbol"
            assert value.symbol in defined, (
                f"{value.label!r} names {value.symbol!r}, which 3.2 does not "
                "define")
            assert value.symbol in value.label, (
                f"{value.label!r} does not print the symbol it declares, "
                f"{value.symbol!r}")


def test_section_three_states_how_the_cumulative_loads_are_built():
    """The recurrences, printed -- including which terms are transfer.

    A reader assembling a model from the appendix has to know that the Sz and Sx
    terms of Myy are position transfers the model generates for itself; there is
    no way to tell that from a column heading.
    """
    body = " ".join(_section_three(_doc()).subsections[1].body)
    assert "Sz(i) = Sz(i+1) + Fz(i)" in body
    assert "Mxx(i) = Mxx(i+1) + Sz(i+1) dy" in body
    # Every column B.2 prints is built by a recurrence printed here (OR-71).
    assert "Mzz(i) = Mzz(i+1) + Sx(i+1) dy" in body
    assert "transfer" in body
    assert "only My is non-zero" in body


def test_the_point_mass_rule_is_stated_only_where_there_is_one():
    """Stated for the Baron, absent for the GA6, which enters none."""
    def _text(path):
        return " ".join(_section_three(_doc(path)).subsections[1].body)

    assert "A concentrated wing mass" in _text(_TWIN)
    assert "A concentrated wing mass" not in _text(_GA)


def test_the_reference_axis_is_drawn_open_on_a_closed_planform():
    """OR-51 -- the axis is a line through the wing, not a region of it.

    Closing it would cut a chord from tip back to root that no part of the
    airplane follows, so the emitter draws a closed series and an open one
    differently and the content layer says which each is.
    """
    figure = next(f for s in _flat([_section_three(_doc())]) for f in s.figures
                  if f.key == "planform_wing_lra")
    outlines = [s for s in figure.data.series if s.closed]
    axes = [s for s in figure.data.series if not s.closed]
    assert outlines and axes
    assert all("Loads reference axis" in s.name or not s.name for s in axes)
    body = figure_body_tex(figure)
    drawn = [line for line in body.splitlines() if line.startswith("\\addplot")]
    assert sum(1 for line in drawn if line.rstrip().endswith("--cycle;")) == len(outlines)


def test_a_project_with_no_wing_loads_states_the_absence_and_still_builds():
    """G-OR-7 -- a half-filled project yields a complete document.

    Both halves are asserted: the section and its appendix have to say the same
    thing about the same missing analysis, because it is one absence seen twice
    and not two facts.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    project.wing_mass = None
    doc = oc.build_oracle_document(project, _spec())
    entry = next(e for e in doc.plan if e.step_key == "wing_loads")
    assert entry.state is oc.SectionState.ABSENT
    appendix = _appendix(doc, oc.WING_LOAD_STATIONS)
    assert appendix.absent_reason == oc.STATE_REASON[oc.SectionState.ABSENT]
    assert not appendix.tables


def _case_section(doc):
    """3.2, the run register."""
    return _section_three(doc).subsections[1]


def test_the_register_states_the_matrix_the_selection_actually_searched():
    """G-OR-27 -- a V-n point is a loading and an altitude, not just a speed.

    The reader's question this answers is a fair one: a V-n diagram states a
    speed and a load factor and says nothing about weight, centre of gravity or
    altitude, so a register that named twenty conditions would read as though
    the selection had twenty points to choose between rather than every
    combination of them.
    """
    from sloads.modules.flight_envelope import build_envelope

    project = reduce_to_oracle_inputs(io.load_project(_GA))
    points = build_envelope(project).vn
    body = " ".join(_case_section(_doc()).body)
    assert f"{len(points)} points" in body
    for cg in sorted({p.cg for p in points}):
        assert cg in body
    for altitude in sorted({p.altitude_ft for p in points}):
        assert f"{format_value(altitude, 'ft')} ft" in body


def test_an_entered_wing_case_list_is_not_reported_as_the_selections_result():
    """OR-57 -- the register says where its cases came from.

    ``ga6_normal`` enters three wing cases, which filter the ten slots the
    selection finds (design note 63 D-63.7, #292); a section that presented
    those three as the outcome of a search would be describing an analysis
    nobody ran. Both the sentence and the table that
    marks each named condition run or not are asserted, because the case a
    section does *not* carry is the one a reader has no other way of finding.
    """
    doc = _doc()
    body = " ".join(_case_section(doc).body)
    assert "entered in this project: a filter on the selection's slots" in body
    for name in ("PLAA", "PMAA", "NMAA"):
        assert name in body
    table = next(t for t in _case_section(doc).tables
                 if t.title.startswith("Critical wing conditions"))
    run = dict(zip([row[1] for row in table.rows],
                   [row[-1] for row in table.rows]))
    # Note 62's four slots (#288) are named by the selection on the GA6 and,
    # like the three .BAS slots the fixture does not enter, are not run here.
    assert run == {"PHAA": "yes", "PLAA": "no", "PMAA": "no", "NMAA": "no",
                   "ACRL": "yes", "TORS": "yes",
                   "NHAA": "no", "NLAA": "no", "PNZ": "no", "NNZ": "no",
                   "FDUP": "no", "FDDN": "no", "FDAF": "no"}


def test_a_project_that_enters_no_wing_cases_reports_the_selections_own_result():
    """The other half of OR-57, and the state the suite is designed for.

    With the entered override removed the wing runs every condition the
    selection names, and the register says so instead of explaining an override
    that is not there.
    """
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    project.wing_mass.cases = []
    doc = oc.build_oracle_document(project, _spec())
    body = " ".join(_case_section(doc).body)
    assert "the critical-load selection's own result" in body
    assert "not the selection's own result" not in body
    table = next(t for t in _case_section(doc).tables
                 if t.title.startswith("Critical wing conditions"))
    assert {row[-1] for row in table.rows} == {"yes"}


def test_the_register_states_what_the_sign_of_a_load_factor_means():
    """OR-58 -- `Nz = -3.8` is a +3.8 g condition, and the table says so.

    ``Nz`` in the wing case list is the **inertia** load factor, the negative of
    the airplane's flight load factor, because the inertia opposes the air load.
    A reader who does not know that reads a table of positive-g conditions as a
    table of negative ones -- which is what happened in the owner's review of
    this section.
    """
    table = next(t for t in _case_section(_doc()).tables
                 if t.title == "Wing load cases run")
    assert "negative of the airplane's flight load factor" in table.note
    assert "Nz = -3.8 is a +3.8 g condition" in table.note


def test_a_case_set_with_no_negative_load_factor_says_it_does_not_envelop():
    """OR-58 -- a set of positive-g cases alone does not envelop the wing.

    Invisible at a glance on the printed sign convention: every load factor in
    the table is a negative number whichever kind of condition it is. So it is
    stated, and it is stated from the data rather than asserted -- a project
    whose set does carry a negative case gets the other sentence.
    """
    body = " ".join(_case_section(_doc()).body)
    assert "no negative-load-factor case" in body
    assert "do not envelop the wing" in body
    assert "23.333(c)" in body

    # The other branch, from a set that does carry one: the sentence names it
    # rather than repeating the warning.
    project = reduce_to_oracle_inputs(io.load_project(_GA))
    project.wing_mass.cases = []
    other = " ".join(_case_section(
        oc.build_oracle_document(project, _spec())).body)
    assert "negative-load-factor condition" in other
    assert "do not envelop the wing" not in other

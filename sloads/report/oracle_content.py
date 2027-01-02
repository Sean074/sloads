"""What the **oracle technical report** says, in the renderer-agnostic model.

Design note 44. This module owns the report's *content*: which sections exist,
what state each is in, and the front matter's prose. It emits no LaTeX -- that is
:mod:`sloads.report.oracle_latex` -- and it recomputes nothing: every number it
will eventually show comes from a ``ModuleResult`` the analysis already produced
(OR-6). Iteration 1 delivers the front matter (OR-31); the analysis sections
exist from the first commit as stated placeholders (OR-32).

**The section set is derived, never listed** (OR-2, gate G-OR-2). The owner is
:func:`sloads.workflow.oracle_steps`, and the rule is *a step is an analysis
section iff it produces a result* -- it has a ``module``. An input-only step
(``aero_coefficients`` today) has nothing to report and belongs to the input
sections, not to the analysis body. Adding a module-backed step to the workflow
therefore adds a section here with no edit to this file, which is the same
property note 32's G2 gives the GUI's page set.

**Numbering has one owner** and it is :func:`section_number`, derived from
position. Section references are built from it and never written as a literal --
a reference that does not move when a section is inserted above it is a reference
to the wrong section (``SUMMARY_REPORT.md`` §4.7, review F-R2).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import (
    TYPE_CHECKING,
    Dict,
    FrozenSet,
    List,
    Mapping,
    Optional,
    Sequence,
    Tuple,
)

from .. import workflow as wf
from ..models import REFUSALS, MissingInputError, Project
from ..models.report import ReportSpec, is_draft
from ..models.results import ModuleResult
from ..safety_factors import ENGINE_FAILURE_NOUN
from ..units import UnitSystem
from .content import Section

if TYPE_CHECKING:  # pragma: no cover - typing only
    from .oracle_package import MemberInfo
    from .package_data import DataFile

#: Step keys whose analysis section the generator can actually build.
#:
#: Each agreed OR-8 iteration adds its keys here, which is what turns a
#: placeholder into a section. Keeping it a set rather than a code branch means
#: the preflight table and the document agree by construction about what is
#: built. Iteration 1 was empty (front matter only); iteration 2 adds the four
#: steps of section 2, Loads Configuration.
IMPLEMENTED: FrozenSet[str] = frozenset({
    "configuration_layout", "weight_mass", "structural_speeds",
    "flight_envelope", "wing_loads", "fuselage_loads",
    # Sections 5 and 6. *Split* section keys, not step keys (OR-129):
    # ``tail_loads`` fans out into the horizontal and the vertical tail, and
    # each half is implemented on its own, which is what let Section 5 ship a
    # day ahead of Section 6.
    "htail_loads", "vtail_loads",
    # Sections 7, 8 and 9 -- the control-surface pressures. They add no
    # appendix: a control surface delivers a pressure over a surface Section 2
    # already carries, not a distributed set a structures model integrates
    # station by station (note 44 §19, OR-147).
    "aileron_loads", "flap_loads", "tab_loads",
    # Section 10 -- the engine mount. Six components at one point, so no
    # appendix of its own either (note 44 §20, OR-158).
    "engine_mount",
    # Section 11 -- the engine-failure transient. No appendix of its own because
    # its recovered cases are *fin* conditions and travel in the vertical tail's
    # (note 44 §21, OR-172); the section states the march that produced them.
    "one_engine_out",
    # Section 12 -- the ground loads, and the last analysis-body section. With it
    # this set covers the whole of ``analysis_steps()``: there is no longer a
    # step whose section is a stated placeholder (note 44 §22, OR-183).
    "landing_loads",
})

@dataclass(frozen=True)
class FrontSection:
    """One numbered section of the document's fixed front matter.

    ``key`` is how the rest of the code names it -- cross-references
    (:func:`front_ref`) and the builder's own dispatch -- so no caller writes a
    front-matter title as a literal and none writes its number at all.
    """

    key: str
    title: str


#: The document's fixed front matter, in order, ahead of the analysis body.
#:
#: **The designed slot for a declared non-step section** (note 32 OG-2 / gate
#: G-OR-2 as amended by note 60 D-60.9). The analysis sections stay derived from
#: the workflow -- that is the rule G-OR-2 states and this table does not touch
#: it; what lives here is the cross-cutting matter that belongs to no step, and
#: numbering renumbers the body around it because :func:`section_number` is
#: positional.
#:
#: The four after the introduction arrived with #278, when the summary report
#: was merged into this one (design note 60 D-60.8): they are the only statement
#: of the axis system either front end makes, the governing safety-factor table,
#: the FAR 23 Subpart C coverage matrix and the bundle manifest. They are front
#: matter and not appendices because an appendix is appended, never inserted
#: (OR-50), and a section stating the frame every later number is in belongs
#: **before** what it governs.
FRONT_SECTIONS: Tuple[FrontSection, ...] = (
    FrontSection("introduction", "Introduction"),
    FrontSection("conventions", "Axes and sign conventions"),
    FrontSection("factors", "Governing safety factors"),
    FrontSection("coverage", "Conditions analysed and FAR coverage"),
    FrontSection("package_files", "Files in this issue package"),
)


def front_index(key: str) -> int:
    """The position of front section ``key`` in the document's section list."""
    for index, front in enumerate(FRONT_SECTIONS):
        if front.key == key:
            return index
    raise KeyError(key)


def front_ref(plan: Sequence["SectionPlan"], key: str) -> str:
    """``"section 3"`` -- a cross-reference to a front-matter section.

    The front rows carry no step key, so :func:`section_ref` cannot find them by
    one; they are looked up by position instead, which is where they always are.
    Written as a function for the reason every other reference here is: a "3"
    typed into prose is a reference that will not move when a section is
    inserted above it (F-R2).
    """
    index = front_index(key)
    if index < len(plan) and plan[index].number:
        return f"section {plan[index].number}"
    return NOT_CARRIED

#: Step key -> the heading the **document** prints for it.
#:
#: Separate from :attr:`sloads.workflow.WorkflowStep.title`, which is the oracle
#: GUI's navigation label, and the two are not the same kind of name (owner, GUI
#: review 2026-08-30). A reader of the PDF has no concept of sloads or its steps
#: -- the workflow is our machinery, not their subject -- and with the step title
#: used directly, renaming a nav item would silently retitle a report somebody
#: has already signed. Both directions are guarded against
#: :func:`analysis_steps`, so a new module-backed step fails the suite until its
#: document title is chosen deliberately.
DOCUMENT_TITLES = {
    "configuration_layout": "Geometry",
    "weight_mass": "Weight and Mass Properties",
    "structural_speeds": "Structural Design Speeds",
    "flight_envelope": "Flight Envelope",
    "wing_loads": "Wing Loads",
    "fuselage_loads": "Fuselage Loads",
    # ``tail_loads`` is absent deliberately: it is a *split* step (OR-129) and
    # its two sections take their headings from :data:`SECTION_SPLITS`, which is
    # where a reader of this table should be sent rather than to a third title
    # that nothing prints. The guard covers both tables together.
    "aileron_loads": "Aileron Loads",
    "flap_loads": "Flap Loads",
    "tab_loads": "Tab Loads",
    "engine_mount": "Engine Mount Loads",
    "one_engine_out": "One Engine Inoperative",
    "landing_loads": "Landing Gear Loads",
}


@dataclass(frozen=True)
class SectionGroup:
    """Several steps printed as subsections of one numbered section."""

    key: str
    title: str
    members: Tuple[str, ...]


#: The groupings the document prints, in order.
#:
#: Declared as data rather than as a branch in :func:`section_plan`, so a later
#: grouping needs no new logic and the guard tests read the same table the
#: builder does. Members must be **contiguous in workflow order** -- a group
#: that skipped over a step would print that step before or after its own
#: siblings while claiming to collect them, and :func:`section_plan` has no
#: honest number to give it. Guarded.
SECTION_GROUPS: Tuple[SectionGroup, ...] = (
    SectionGroup(
        key="loads_configuration",
        title="Loads Configuration",
        members=("configuration_layout", "weight_mass", "structural_speeds",
                 "flight_envelope"),
    ),
)

#: The appendix carrying the balanced V-n conditions the whole analysis selects
#: from (note 44 OR-194/OR-196). It replaces the reserved "Input echo" slot: a
#: project file is already an exact, machine-readable echo of the inputs, and a
#: table transcribing it is a second copy that can disagree with the first.
VN_CONDITIONS = "Balanced flight conditions (V-n)"

#: The appendix carrying the wing loads station by station (OR-56).
WING_LOAD_STATIONS = "Wing loads by station"

#: The appendix carrying the fuselage loads station by station (OR-101).
BODY_LOAD_STATIONS = "Fuselage loads by station"

#: The appendix carrying the horizontal tail's spanwise loads (OR-130a/OR-136).
HTAIL_LOAD_STATIONS = "Horizontal tail loads by station"

#: The appendix carrying the vertical tail's spanwise loads (OR-130a/OR-136).
VTAIL_LOAD_STATIONS = "Vertical tail loads by station"

#: The appendix carrying every ground load case, leg by leg (OR-188).
#:
#: Not "by station": the gear is the one element of the airframe whose applied
#: set is indexed by *case*, because a gear leg is a point and 33 conditions act
#: at it. The title says so rather than borrowing a word that would promise a
#: distribution this appendix does not have.
GEAR_LOAD_CASES = "Landing gear loads by case"

#: The appendix stating what summing the applied set onto the beam's grids costs
#: the distribution (note 56 D-56.10, ruling 14).
#:
#: Appended, never inserted: the letter is the slot's position, so a new
#: appendix goes on the end or every letter after it moves and an issue signed
#: last week disagrees with its own reissue (OR-50).
#:
#: It has no analysis step of its own -- it is a property of the export, and it
#: is a property of four components at once. It follows ``wing_loads`` because
#: the beam model cannot be built without a wing, so a project with no wing
#: loads has no comparison to state, and the four figures degrade one at a time
#: from there.
LUMPING_COMPARISON = "Internal loads: the beam grids against the load stations"


@dataclass(frozen=True)
class SectionSplit:
    """One section of a step that fans out into several, by component (OR-129).

    G-OR-2's original rule was *one result-producing step, one analysis section*.
    The tail breaks it: ``tail_loads`` (TAILDIST) publishes conditions for the
    horizontal **and** the vertical surface, and OR-128 prints them as two
    sections, because an analyst reads by surface -- the horizontal tail's
    totals, its chordwise profile and its span loads are one story and the
    vertical tail's are another.

    The rule becomes *one step, one declared partition of sections*, with
    ``component`` the partition key -- already a field on ``TailChordResult`` and
    ``TailSpanResult``, so no new concept enters the analysis to serve the
    report. The gate that replaces the positional one is stronger than counting:
    every published condition must land in **exactly one** section, so a
    condition that lands in none, or in two, fails the suite (G-OR-81).

    ``requires`` names the ``Project`` slices this component needs, so a project
    with a horizontal tail and no vertical one gets one built section and one
    ``ABSENT`` section rather than a section of empty tables.
    """

    key: str
    title: str
    step_key: str
    component: str
    requires: Tuple[str, ...] = ()


#: The declared partitions, in printed order (OR-128).
#:
#: Data rather than a branch in :func:`section_plan`, for the reason
#: :data:`SECTION_GROUPS` is: the guard tests read the same table the builder
#: does. A step named here is consumed by its splits and never printed as a
#: section of its own.
SECTION_SPLITS: Tuple[SectionSplit, ...] = (
    SectionSplit(key="htail_loads", title="Horizontal Tail and Elevator Loads",
                 step_key="tail_loads", component="htail",
                 requires=("tail_loads",)),
    SectionSplit(key="vtail_loads", title="Vertical Tail and Rudder Loads",
                 step_key="tail_loads", component="vtail",
                 requires=("vtail_loads",)),
)


def splits_for(step_key: str) -> Tuple[SectionSplit, ...]:
    """The splits ``step_key`` fans out into, or ``()`` for an ordinary step."""
    return tuple(s for s in SECTION_SPLITS if s.step_key == step_key)


def split_for(section_key: str) -> Optional[SectionSplit]:
    """The :class:`SectionSplit` a section key names, or ``None``."""
    return next((s for s in SECTION_SPLITS if s.key == section_key), None)


def step_is_implemented(step_key: str, implemented: FrozenSet[str]) -> bool:
    """Whether anything built from ``step_key`` is implemented.

    A split step is implemented when **any** of its sections is, because the
    module has to run for that section to have results -- which is what lets
    Section 5 ship before Section 6 without the horizontal tail waiting on the
    vertical one.
    """
    splits = splits_for(step_key)
    if splits:
        return any(split.key in implemented for split in splits)
    return step_key in implemented

#: The lead paragraphs a group prints under its own heading, before its
#: subsections. Keyed by :attr:`SectionGroup.key`.
#:
#: ``{vn_conditions}`` is filled by :func:`group_prose` from what the document
#: actually carries; a literal "Appendix A" here would be a cross-reference
#: written as a literal, which is the thing :func:`section_number` exists to
#: prevent one level up -- and it would collide with the theory manual's own
#: Appendix A that the introduction cites by name.
GROUP_PROSE = {
    "loads_configuration": (
        # The owner's wording, 2026-08-30. Corrected on the way in: the first
        # sentence carried both verbs ("states summarizes"), and "and payloads"
        # promised a breakdown section 2.2 does not print -- ``weight_onecg``
        # returns weight, CG and inertias per loading, not payloads.
        "This section summarizes airplane configuration for the loads analysis. "
        "Provided are the wing geometry distributed over, the weight and mass "
        "properties assessed, the structural design speeds and limit manoeuvre "
        "load factors, and the flight envelope those speeds and factors bound. "
        "This defines the loads configuration for this analysis.",

        # The inputs are no longer echoed into an appendix (note 44 OR-194):
        # the project file is the echo, and is named as such rather than
        # transcribed into a table that can drift from it.
        "Every value below is reproduced from the analysis as computed; nothing "
        "in this section is re-derived. The inputs themselves are not restated: "
        "the project file the analysis was run from is the record of them. The "
        "balanced flight conditions the envelope produces are tabulated in "
        "full{vn_conditions}.",
    ),
}


class SectionState(Enum):
    """Why a section is, or is not, showing its analysis.

    Five states, and keeping them apart is the point (OR-32). Each answers a
    different question about *whose* decision produced the gap, and collapsing
    any two would make the document assert something untrue about the reader's
    own data or about a colleague's editorial choice.
    """

    INCLUDED = "included"
    #: The tool cannot produce it yet -- nobody's decision, and not a data gap.
    NOT_IMPLEMENTED = "not yet implemented"
    #: A person deselected it for this issue (OR-19).
    EXCLUDED = "excluded"
    #: The **airplane** has no such condition -- nothing is missing and nothing is
    #: owed (OR-178). Added when Section 11 was built: a single-engine airplane
    #: rendered ``ABSENT`` for One Engine Inoperative, telling its reader to go and
    #: enter inputs for a condition 23.367 does not give them. The reason is read
    #: from ``applicability.step_not_applicable``, the predicate the module refuses
    #: on and the coverage table cites, so the rule has one owner and no copy.
    NOT_APPLICABLE = "not applicable"
    #: The inputs it needs are missing from the project (OR-5).
    ABSENT = "absent"


#: The lead phrase and sentence each non-included state renders, owned once so
#: the document and the page's preflight cannot word the same state two ways.
#:
#: The **lead** matters as much as the sentence. The renderer prints it in bold
#: ahead of the reason, and it is the part a reader skimming the document
#: actually takes in -- so three states sharing one lead would say the same thing
#: three times however carefully the sentences differ. The first build of this
#: document did exactly that: every placeholder read "Not analysed", which is
#: *absence*'s wording, telling the reader their inputs were missing when it was
#: the generator that was incomplete.
#:
#: The sentences open a sentence, capitalised: the renderer prints them after
#: the bold lead and a full stop, so a lower-case first word reads as a
#: typesetting fault on the page a reader is being asked to trust.
STATE_TEXT = {
    SectionState.NOT_IMPLEMENTED: (
        "Not yet implemented",
        "This revision of the report generator does not yet produce this "
        "section. Nothing about this project or this issue is missing."),
    SectionState.EXCLUDED: (
        "Not included in this issue",
        "Excluded by user selection at report generation."),
    SectionState.NOT_APPLICABLE: (
        "Not applicable",
        "These cases are not applicable to this airplane."),
    SectionState.ABSENT: (
        "Not analysed",
        "The inputs this section needs are not present in the project."),
}

#: Just the sentences, for the preflight table and anything showing one alone.
STATE_REASON = {state: text for state, (_lead, text) in STATE_TEXT.items()}


@dataclass(frozen=True)
class SectionPlan:
    """One row of the document's plan: what the section is and why.

    ``selected`` and ``inputs_present`` are carried alongside ``state`` rather
    than folded into it, because the preflight table must keep showing both even
    where a higher-precedence state hides them. An analyst who deselected a
    section wants to see that their choice registered, even in a build where the
    generator could not have produced it anyway.
    """

    step_key: str
    number: str
    title: str
    state: SectionState
    reason: str
    #: The bold lead the document prints ahead of :attr:`reason`.
    lead: str = ""
    selected: bool = True
    inputs_present: bool = True
    #: The :class:`SectionGroup` this row belongs to, on the group's own row and
    #: on each of its members; empty for an ungrouped step.
    group_key: str = ""
    #: True on the group's own row, which carries no step and no state of its
    #: own -- the states belong to its members.
    is_group: bool = False

    @property
    def included(self) -> bool:
        return self.state is SectionState.INCLUDED


def analysis_steps() -> List[wf.WorkflowStep]:
    """The oracle steps that produce a result, in workflow order (G-OR-2)."""
    return [step for step in wf.oracle_steps() if step.module]


def section_number(index: int) -> str:
    """The printed number of the ``index``-th numbered section, 0-based.

    The single numbering owner. Front matter occupies the first slots, so the
    analysis body starts after it and renumbers itself when a front section is
    added -- which is the whole reason this is a function and not a literal.
    """
    return str(index + 1)


def subsection_number(parent: str, index: int) -> str:
    """``("2", 0) -> "2.1"`` -- the numbering owner's child form.

    Here rather than inlined at the one call site so that the parent and child
    schemes cannot drift apart, and so a test can assert the relationship
    without reproducing it.
    """
    return f"{parent}.{index + 1}"


def heading(number: str, title: str) -> str:
    """The printed heading text: ``"2. Loads Configuration"``, ``"2.1 Geometry"``.

    Top-level numbers take a full stop, subsection numbers do not -- ordinary
    technical-report typography, owned once so a section and its own
    cross-reference cannot be styled two ways.
    """
    return f"{number} {title}" if "." in number else f"{number}. {title}"


def group_for(step_key: str) -> Optional[SectionGroup]:
    """The :class:`SectionGroup` ``step_key`` belongs to, or ``None``."""
    for group in SECTION_GROUPS:
        if step_key in group.members:
            return group
    return None


def document_title(step: wf.WorkflowStep) -> str:
    """The heading the document prints for ``step`` (:data:`DOCUMENT_TITLES`).

    Falls back to the workflow title only so that a step added without a
    document title still *renders*; the guard test is what stops it shipping.
    """
    return DOCUMENT_TITLES.get(step.key, step.title)


#: What a reference to something this issue does not carry reads as.
#:
#: One wording for both kinds of dangling reference -- a deselected or unbuilt
#: section, and an appendix that does not exist yet -- so the document cannot
#: describe the same situation two ways.
NOT_CARRIED = "a section this issue does not carry"

@dataclass(frozen=True)
class Appendix:
    """One appendix slot: what it holds, and whether the generator builds it yet.

    ``step_key`` names the analysis step the appendix is a second projection of,
    so its state follows that step's -- an appendix of wing loads for a project
    with no wing loads must say the same thing the section says, not print an
    empty table. Empty for an appendix that stands on its own.
    """

    title: str
    step_key: str = ""
    built: bool = False


#: The appendices the document prints, in order. **Position is the letter.**
#:
#: Slot A was reserved, unbuilt, for an input echo from note 44 §339 to OR-194
#: (OR-50): lettering is derived from position, so shipping the wing-load appendix
#: into an empty tuple would have printed it as Appendix A and moved it to B the
#: moment the echo landed, and an issue signed in between would have disagreed
#: with its own reissue. OR-194 **fills** that slot rather than vacating it -- with
#: the V-n condition register, the matrix every section selects from -- so the
#: reservation did its job and B through F never moved.
APPENDICES: Tuple[Appendix, ...] = (
    Appendix(VN_CONDITIONS, step_key="flight_envelope", built=True),
    Appendix(WING_LOAD_STATIONS, step_key="wing_loads", built=True),
    Appendix(BODY_LOAD_STATIONS, step_key="fuselage_loads", built=True),
    Appendix(HTAIL_LOAD_STATIONS, step_key="htail_loads", built=True),
    Appendix(VTAIL_LOAD_STATIONS, step_key="vtail_loads", built=True),
    Appendix(GEAR_LOAD_CASES, step_key="landing_loads", built=True),
    Appendix(LUMPING_COMPARISON, step_key="wing_loads", built=True),
)


def appendix_letter(title: str) -> str:
    """``"B"`` -- the letter position gives ``title``, built or not."""
    for index, appendix in enumerate(APPENDICES):
        if appendix.title == title:
            return chr(ord("A") + index)
    return ""


def appendix_ref(title: str) -> str:
    """``"Appendix B"`` once ``title`` is **built**, else ``""``.

    Reserving a slot letters an appendix; it does not make it referable. A
    sentence pointing the reader at a page that says "not yet implemented" is
    worse than one that points nowhere, so the reservation is visible in the
    lettering and invisible in the prose until there is something to read.
    """
    for appendix in APPENDICES:
        if appendix.title == title:
            return f"Appendix {appendix_letter(title)}" if appendix.built else ""
    return ""


def see_appendix(title: str) -> str:
    """``" (see Appendix A)"``, or nothing at all when it is not carried.

    The **whole parenthetical** is conditional, not just the name inside it: a
    sentence ending "...as computed (see a section this issue does not carry)"
    is worse than one that simply does not point anywhere. A forward reference
    to a *section* reads well degraded because it stands as its own clause; a
    parenthetical aside does not.
    """
    name = appendix_ref(title)
    return f" (see {name})" if name else ""


def appendix_heading(title: str) -> str:
    """``"Appendix B: Wing loads by station"`` -- the printed heading.

    An appendix is lettered and never renumbers, which is why it is not in
    :func:`section_number`'s sequence; the heading form still has one owner so a
    reserved slot and a built one cannot be styled two ways.
    """
    return f"Appendix {appendix_letter(title)}: {title}"


def group_prose(group_key: str) -> List[str]:
    """A group's lead paragraphs, with its references resolved.

    Resolved here rather than written into :data:`GROUP_PROSE` because the
    reference depends on what the document actually carries, and a paragraph
    stating its own cross-reference as a literal is the defect
    :func:`section_number` exists to prevent, one level up.
    """
    return [paragraph.format(vn_conditions=see_appendix(VN_CONDITIONS))
            for paragraph in GROUP_PROSE.get(group_key, ())]


def section_ref(plan: Sequence[SectionPlan], step_key: str) -> str:
    """``"section 4"`` for a step, or a plain description if it has none.

    A deselected section has no number, so it is named the same way a section
    this issue never carried is: the reader is not told about a choice the
    author made (GUI review, 2026-08-30).
    """
    for entry in plan:
        if entry.step_key == step_key and entry.number:
            return f"section {entry.number}"
    return NOT_CARRIED


def subsection_ref(plan: Sequence[SectionPlan], step_key: str,
                   index: int) -> str:
    """``"section 3.1"`` -- a cross-reference to one subsection of a step.

    A step that renders as subsections is still one plan row, so its children
    have no rows of their own to look up; the number is composed from the
    parent's through the same owner that printed it. Written as a function for
    the reason :func:`section_ref` is: a "3.1" typed into prose is a reference
    that will not move when a section is inserted above it (F-R2).
    """
    for entry in plan:
        if entry.step_key == step_key and entry.number:
            return f"section {subsection_number(entry.number, index)}"
    return NOT_CARRIED


def _inputs_present(project: Project, step: wf.WorkflowStep) -> bool:
    """Whether every slice ``step`` declares it requires is populated.

    Deliberately a *slice presence* test and not a trial run: OR-6 forbids this
    module from computing anything, and a preflight that ran every module to
    decide what to print would be doing the analysis twice.

    **An empty collection is absent, not present.** Some required slices are
    lists that default to ``[]`` rather than to ``None`` -- ``engines`` is the
    one that surfaced this -- so a bare ``is not None`` reported a project with
    no engine at all as carrying its engine inputs. Nothing printed wrongly
    while those sections were unbuilt, because NOT_IMPLEMENTED outranks ABSENT
    (OR-32); it would have the day one of them shipped, telling a reader their
    section was analysed when the analysis had nothing to run on. Found by
    ``test_among_printed_sections_not_implemented_outranks_absence`` when
    sections 7-9 shipped and the step it happened to pick changed under it.
    """
    return all(_slice_present(project, attr) for attr in step.requires)


def _slice_present(project: Project, attr: str) -> bool:
    """Whether one required slice is populated -- the one owner of that test."""
    value = getattr(project, attr, None)
    if value is None:
        return False
    return not (isinstance(value, (list, tuple, dict, set)) and not value)


def _not_applicable_reason(project: Project, step_key: str) -> Optional[str]:
    """Why this airplane has no such condition, or ``None`` if it has one.

    A thin read of ``applicability.step_not_applicable`` (OR-178): the predicate
    the module refuses on, the coverage table cites and the GUI withholds on. The
    document adds the state and the lead; it does not add a second copy of the
    rule, and the sentence it prints is the predicate's own words -- which name
    the regulation, because a reader checking a certification basis needs to see
    that the condition was considered and ruled out rather than merely absent.
    """
    from ..applicability import step_not_applicable

    try:
        return step_not_applicable(step_key, project)
    except REFUSALS:             # a predicate asked of a half-entered project
        return None


#: An ``ABSENT`` section whose inputs are present and were refused (#316). The
#: module's own message follows it: "not present" would be false.
REFUSED_REASON = "The inputs this section needs are present, and the analysis refused them:"


def _state_reason(state: SectionState, na: Optional[str],
                  refused: Optional[str] = None) -> str:
    """The sentence a state renders, with the applicability or refusal reason."""
    base = STATE_REASON.get(state, "")
    if state is SectionState.NOT_APPLICABLE and na:
        return f"{base} {na}"
    if state is SectionState.ABSENT and refused:
        return f"{REFUSED_REASON} {refused.rstrip('.')}."
    return base


def _plan_row(project: Project, spec: ReportSpec, step: wf.WorkflowStep,
              implemented: FrozenSet[str],
              results: Optional[Mapping[str, Optional[ModuleResult]]] = None,
              ) -> SectionPlan:
    """One step's row, everything but its number -- which position decides.

    ``present`` stays the cheap slice test even when ``results`` is available:
    it is what the preflight shows about the *project*, and a module that ran
    and returned nothing is a different fact from an input that is missing.
    """
    selected = step.key not in spec.excluded_steps
    present = _inputs_present(project, step)
    produced = present if results is None else results.get(step.key) is not None
    # NOT_APPLICABLE outranks ABSENT and is outranked by NOT_IMPLEMENTED, which
    # is the existing ordering extended by one (OR-178): a section the tool
    # cannot produce must not claim the airplane has no such condition, and a
    # section the airplane has no condition for must not claim the reader's
    # inputs are missing.
    na = _not_applicable_reason(project, step.key)
    if not selected:
        state = SectionState.EXCLUDED
    elif step.key not in implemented:
        state = SectionState.NOT_IMPLEMENTED
    elif na:
        state = SectionState.NOT_APPLICABLE
    elif not produced:
        state = SectionState.ABSENT
    else:
        state = SectionState.INCLUDED
    return SectionPlan(
        step_key=step.key, number="", title=document_title(step), state=state,
        reason=_state_reason(state, na, _refusal(results, step.key)),
        lead=STATE_TEXT.get(state, ("", ""))[0],
        selected=selected, inputs_present=present)


def _split_row(project: Project, spec: ReportSpec, step: wf.WorkflowStep,
               split: SectionSplit, implemented: FrozenSet[str],
               results: Optional[Mapping[str, Optional[ModuleResult]]] = None,
               ) -> SectionPlan:
    """One split section's row (OR-129), on the same states as an ordinary step.

    ``present`` is the step's own slice test **and** the component's: a project
    that enters a horizontal tail and no vertical one has the inputs for one
    section and not the other, and saying so is the difference between an
    ``ABSENT`` section and a section of empty tables (OR-5, absence-is-content).
    Selection is keyed by the *section*, not the step, so an analyst can
    deselect the vertical tail and keep the horizontal one.
    """
    selected = split.key not in spec.excluded_steps
    present = (_inputs_present(project, step)
               and all(_slice_present(project, attr)
                       for attr in split.requires))
    produced = present if results is None else (
        present and results.get(split.step_key) is not None)
    # The same five-state ordering an ordinary step takes (OR-178). A split
    # section's condition is its *step's*, so the predicate is asked with the
    # step key: no split step declares one today, and the sweep is here so that
    # the first one to do so cannot silently take the ABSENT branch instead.
    na = _not_applicable_reason(project, step.key)
    if not selected:
        state = SectionState.EXCLUDED
    elif split.key not in implemented:
        state = SectionState.NOT_IMPLEMENTED
    elif na:
        state = SectionState.NOT_APPLICABLE
    elif not produced:
        state = SectionState.ABSENT
    else:
        state = SectionState.INCLUDED
    return SectionPlan(
        step_key=split.key, number="", title=split.title, state=state,
        reason=_state_reason(state, na, _refusal(results, split.step_key)),
        lead=STATE_TEXT.get(state, ("", ""))[0],
        selected=selected, inputs_present=present)


class SectionResults(Dict[str, Optional[ModuleResult]]):
    """``step key -> result or None``, and why a step that ran produced nothing.

    :attr:`refused` maps a key to the module's own message when the module
    refused inputs that *are* present (a plain ``ValueError``): a curve half
    entered, an area typed as zero. The section still reads as ``ABSENT`` --
    G-OR-7 keeps a report built mid-entry building -- but its reason is that
    message, not "the inputs are not present", which would be false (#316).
    """

    def __init__(self) -> None:
        super().__init__()
        self.refused: Dict[str, str] = {}


def _refusal(results: Optional[Mapping[str, Optional[ModuleResult]]],
             key: str) -> Optional[str]:
    """The module's refusal of present inputs for ``key``, if it refused them."""
    return results.refused.get(key) if isinstance(results, SectionResults) else None


def run_sections(project: Project, spec: ReportSpec, *,
                 implemented: FrozenSet[str] = IMPLEMENTED,
                 ) -> SectionResults:
    """Run each implemented, selected step once: ``step key -> result or None``.

    The **one** place a module is run for the report, so the preflight and the
    document can never describe different analyses (the same reasoning that has
    ``package_members`` accept an already-built document). ``None`` records a
    step that could not produce a result, and :func:`section_plan` reads it as
    ``ABSENT``. Two refusals are caught, and they are told apart (#316):

    * :class:`~sloads.models.MissingInputError` -- the inputs are not there,
      the contract :func:`sloads.registry.run_all_modules` keeps; the section
      says so.
    * a plain ``ValueError`` -- the inputs are there and the module refused
      them (``00_program_overview.md`` §Error handling): a curve half entered,
      an area typed as zero. G-OR-7 keeps a report built mid-entry building
      (#71), so the section is ``ABSENT``, and its reason is the module's own
      message (:attr:`SectionResults.refused`), never "not present".

    Nothing else is caught. :class:`~sloads.report.render.NonFiniteValue` is
    not a ``ValueError``: a NaN on its way to print stops the build by name,
    as does any other exception.

    **A step's folded modules are run too**, keyed by *module name* beside the
    step keys. A page that names three programs in its ``bas`` -- Weight & Mass
    Properties says ``WTESTIMA+WTONECG+WTENV`` -- produces numbers from all
    three, and section 2.2's loading-envelope table is WTENV's. Running them
    here rather than in the section builder keeps this the single run point;
    :func:`sloads.workflow.step_modules` owns which modules a step runs, so the
    set cannot drift from the navigation's own claim. The primary module is not
    re-run under its own name: it is already under the step key.
    """
    from ..registry import get as get_module
    from ..workflow import step_modules

    results = SectionResults()
    for step in analysis_steps():
        # A split step runs when *any* of its sections is implemented and
        # selected (OR-129), which is what lets Section 5 ship while Section 6 is
        # still a placeholder without the horizontal tail waiting on it.
        splits = splits_for(step.key)
        if splits:
            live = [s for s in splits
                    if s.key in implemented and s.key not in spec.excluded_steps]
            if not live:
                continue
        elif step.key not in implemented or step.key in spec.excluded_steps:
            continue
        if not step.module or not _inputs_present(project, step):
            results[step.key] = None
            continue
        for name in step_modules(step.key):
            key = step.key if name == step.module else name
            try:
                results[key] = get_module(name)(project)
            except REFUSALS as exc:           # see the docstring
                results[key] = None
                if not isinstance(exc, MissingInputError):
                    results.refused[key] = str(exc)   # present, refused: stated
    return results


def section_plan(project: Project, spec: ReportSpec, *,
                 implemented: FrozenSet[str] = IMPLEMENTED,
                 results: Optional[Mapping[str, Optional[ModuleResult]]] = None,
                 ) -> List[SectionPlan]:
    """The whole document's sections, front matter first (G-OR-2).

    **Precedence.** ``EXCLUDED`` is decided first, because a deselected section
    is not printed at all and there is no reader to owe a reason to (GUI review,
    2026-08-30). Among the states that *do* print, ``NOT_IMPLEMENTED`` outranks
    ``ABSENT``: a section the tool cannot produce must not claim the reader's
    inputs are missing. Once every section is implemented that ordering stops
    mattering and ``ABSENT`` is the only one left.
    """
    plan: List[SectionPlan] = []
    for offset, front in enumerate(FRONT_SECTIONS):
        plan.append(SectionPlan(step_key="", number=section_number(offset),
                                title=front.title, state=SectionState.INCLUDED,
                                reason=""))
    # The number is assigned from position among the sections that will
    # *render*, not from position in the workflow. A deselected section is
    # omitted entirely (GUI review, 2026-08-30), so numbering by workflow
    # position would leave a gap in the printed sequence and every cross
    # reference after it would name the wrong section.
    printed = len(FRONT_SECTIONS)
    steps = analysis_steps()
    index = 0
    while index < len(steps):
        step = steps[index]
        splits = splits_for(step.key)
        if splits:
            # A split step prints one numbered section per declared component
            # and never a section of its own (OR-129). Ordinary numbering: each
            # section that renders takes the next number, so a deselected or
            # not-yet-built half leaves no gap and moves nothing below it.
            for split in splits:
                row = _split_row(project, spec, step, split, implemented, results)
                number = ""
                if row.state is not SectionState.EXCLUDED:
                    number = section_number(printed)
                    printed += 1
                plan.append(replace(row, number=number))
            index += 1
            continue
        group = group_for(step.key)
        if group is None:
            row = _plan_row(project, spec, step, implemented, results)
            number = ""
            if row.state is not SectionState.EXCLUDED:
                number = section_number(printed)
                printed += 1
            plan.append(replace(row, number=number))
            index += 1
            continue
        # A group consumes its members as one run. Contiguity is a guarded
        # property of SECTION_GROUPS, so slicing is safe here and the slice is
        # what makes the members' order the workflow's order rather than the
        # declaration's -- one ordering owner, not two.
        members = steps[index:index + len(group.members)]
        rows = [_plan_row(project, spec, member, implemented, results)
                for member in members]
        shown = [row for row in rows if row.state is not SectionState.EXCLUDED]
        if shown:
            parent = section_number(printed)
            printed += 1
            plan.append(SectionPlan(
                step_key="", number=parent, title=group.title,
                state=SectionState.INCLUDED, reason="",
                group_key=group.key, is_group=True))
        else:
            # Every member deselected: the group has nothing to head, so it is
            # not printed at all and takes no number. Its member rows stay in
            # the plan so the page's preflight still shows the choices.
            parent = ""
        child = 0
        for row in rows:
            number = ""
            if parent and row.state is not SectionState.EXCLUDED:
                number = subsection_number(parent, child)
                child += 1
            plan.append(replace(row, number=number, group_key=group.key))
        index += len(members)
    return plan


def appendix_plan(plan: Sequence[SectionPlan]) -> List[SectionPlan]:
    """One row per appendix slot, lettered by position, with the state it renders.

    A built appendix **inherits its step's state**: an appendix of wing loads for
    a project that produced none has to say what its section says, because it is
    the same absence seen twice and not a second fact. An appendix whose section
    was deselected is dropped with it -- and dropping it does not relabel
    anything, because the letter comes from the slot's position and not from
    what is printed (OR-50).
    """
    rows: List[SectionPlan] = []
    for appendix in APPENDICES:
        state = SectionState.NOT_IMPLEMENTED
        if appendix.built:
            source = next((row for row in plan
                           if row.step_key == appendix.step_key), None)
            if source is not None:
                if source.state is SectionState.EXCLUDED:
                    continue
                state = source.state
        rows.append(SectionPlan(
            step_key=appendix.step_key,
            number=appendix_letter(appendix.title),
            title=appendix.title, state=state,
            reason=STATE_REASON.get(state, ""),
            lead=STATE_TEXT.get(state, ("", ""))[0]))
    return rows


@dataclass(frozen=True)
class OracleDocument:
    """The whole oracle report, ready for :mod:`sloads.report.oracle_latex`."""

    title: str
    spec: ReportSpec
    draft: bool
    #: (label, value) rows of the title page's document-control block.
    control: List[Tuple[str, str]] = field(default_factory=list)
    #: (label, value) human identity rows (OR-21), computed at build time.
    anchors: List[Tuple[str, str]] = field(default_factory=list)
    fingerprint: str = ""
    fingerprint_version: int = 0
    #: The package's build stamp, ``build.json``'s ``built``, printed beside the
    #: fingerprint (#544). Set by the packager when it writes the package, so a
    #: compiled ``report.pdf`` can be matched to the build it came from: the
    #: fingerprint ignores the report spec by design (``ORACLE_REPORT.md`` §5),
    #: so a PDF compiled before a spec edit and a rebuild would otherwise show
    #: the same fingerprint as the new build. Blank off the package path (the
    #: standalone ``sloads --report`` document), where no build stamp exists.
    built: str = ""
    abstract: str = ""
    #: The limitations and scope subsection's text, already resolved to either
    #: the author's version or the generator's default.
    limitations: str = ""
    units_note: str = ""
    plan: List[SectionPlan] = field(default_factory=list)
    sections: List[Section] = field(default_factory=list)
    system: UnitSystem = UnitSystem.IMPERIAL
    #: The project the document was built from -- the **oracle projection**, not
    #: the file (#245).
    #:
    #: Carried so the figure and appendix-table files are built from the same
    #: object the pages were. The load and index files are not: they match the
    #: deck, and are built on :attr:`entered` (design note 87).
    project: Optional[Project] = None
    #: The module results the sections were built from, keyed as
    #: :func:`run_sections` keys them: step key for a step's own module, module
    #: name for a folded one (#245).
    #:
    #: Here for the same reason :attr:`project` is.
    results: Dict[str, Optional[ModuleResult]] = field(default_factory=dict)
    #: The project **as entered**, which the exported deck is built on, and one
    #: run of every module against it (design note 87 D-87.4, #482). The
    #: package's load and index files read these two; the pages, their figures
    #: and their tables read :attr:`project` and :attr:`results`.
    entered: Optional[Project] = None
    entered_results: Dict[str, Optional[ModuleResult]] = field(default_factory=dict)
    #: The ``data/`` files this issue ships, in write order (#245, listed by the
    #: bundle-manifest section since #278).
    #:
    #: Computed by :func:`build_oracle_document` and not by the packager, for
    #: the reason the two fields above are carried: the document states what
    #: travels with it, so the list and the pages must come from one build of
    #: one analysis. It also keeps the section that prints them an ordinary
    #: built section -- a document whose file list appeared only when packaged
    #: would have a section that is INCLUDED in the plan and absent in the
    #: render, which is the disagreement the plan exists to make impossible.
    data: Tuple["DataFile", ...] = ()


#: One fixed text on either basis: the report is built on the oracle reduction,
#: which the basis is not part of, and G-OR-6 forbids it reading the basis
#: (design note 80 Q9). So it names the method's part and points at the basis
#: row, and never says the basis is Part 23 (#529 F2); it points too at the
#: exported deck's header, whose CERTIFICATION BASIS line states the project's
#: basis and the Part 25 rules applied, in one fixed sentence (#542).
_INTRODUCTION = [
    "This report presents the FAR Part 23 Subpart C structural design loads "
    "computed for the airplane identified on the title page. It is generated "
    "directly from the analysis model: every number it contains is a value the "
    "analysis produced, reproduced here without recomputation, so that the "
    "document and the tool cannot disagree.",

    "The method is the FAR 23 LOADS suite of Hal C. McMaster (Aero Science "
    "Software), developed for the FAA under Grant 93-G-051 and replicated by "
    "sloads. The governing equations, and the worked example the replication "
    "is held to within 0.1 per cent, are given in the theory manual "
    "(Reference 1, Appendix A); the module data flow is described in "
    "DOT/FAA/AR-96/46 (Reference 2, Table 2.2). The loads are those of the "
    "14 CFR Part 23 Subpart C method on either certification basis; the "
    "control table's basis row states where a Part 25 project's own rows are "
    "delivered. The header of the exported sbeam deck states the project's "
    "certification basis and the Part 25 rules applied (its CERTIFICATION "
    "BASIS line).",

    "All delivered loads in this report are LIMIT. Every load case states the "
    "safety factor 14 CFR 23.303 prescribes for it and the basis of that "
    "factor; sloads applies it nowhere, here or in the exported deck, so it is "
    "the sizing analysis that applies it. The -ULT marker appears only on the "
    "family the regulation prescribes already ultimate that this analysis "
    f"computes — 23.367(a)(2) {ENGINE_FAILURE_NOUN} — which asks for nothing "
    "further. Quantities that are not loads take no factor at all.",

]


def default_introduction() -> str:
    """The introduction the GUI pre-fills, as editable text.

    Returned as one string rather than the paragraph list because that is what
    the author edits and what the spec stores. The generator's copy is a
    *starting point*: once a report is issued, its introduction is whatever its
    author wrote, and a later improvement here must not silently reword a
    document somebody has already signed.
    """
    return "\n\n".join(_INTRODUCTION)


#: The statement's own heading, stripped from the report's copy.
_LIMITATIONS_BANNER = "METHODS AND LIMITATIONS"

#: Blocks of the shared statement the report does not pre-fill (owner's
#: decision, 2026-08-30). Four of them describe the *tool* -- how it is verified,
#: how its arithmetic is done, which oracle deviations are approved, where it
#: came from -- rather than the limits of this issue; the other two are already
#: stated in the document, the category in the analysis basis and the units in
#: the manifest's opening statement.
#:
#: **Filtered here, never in** :mod:`sloads.report.methods`. That statement is
#: the single owner for the CSV and deck exports as well, and dropping blocks at
#: the source would silently thin what a forwarded file carries -- which is the
#: one thing an in-band self-describing block exists to prevent. This is the
#: report's *pre-fill*, and the author can put any of it back.
_LIMITATIONS_DROPPED = (
    "PROVENANCE", "UNITS", "CATEGORY", "VERIFICATION", "MATH",
    "APPROVED CORRECTIONS",
    # Stated in the generated control table instead (design note 80 Q9): a
    # basis line in this author-owned snapshot could go stale or be deleted.
    "CERTIFICATION BASIS",
)


def default_limitations(project: Project,
                        system: UnitSystem = UnitSystem.IMPERIAL, *,
                        entered: Optional[Project] = None) -> str:
    """The limitations and scope text the GUI pre-fills.

    ``entered`` is the project as entered when ``project`` is already its
    reduction; left out, ``project`` is the entered one.

    Taken from :func:`sloads.report.methods.methods_statement` -- the single
    owner of that statement across every export channel -- so the report opens
    saying the same thing the CSVs and the decks say. Its own
    "METHODS AND LIMITATIONS" banner is stripped: the subsection already carries
    that title, and printing it twice reads as a paste.

    ``system`` is the issue's own (#232): the statement quotes the ``-ULT``
    marker examples and the unit channels, and an SI report that pre-filled
    the Imperial statement advertised markers (``lbs-ULT``...) none of its
    files carry.

    From then on the author owns the text (owner's decision, 2026-08-30). That
    makes it a **snapshot**: it will not track a later change to the project or
    to the shared statement, which is the price of a signed issue continuing to
    say what it said when it was signed.
    """
    from ..field_registry import reduce_to_oracle_inputs
    from .methods import methods_statement

    # The statement of the project this report is built on: the oracle
    # reduction, which carries no Part 25 basis (design note 80 Q9).
    # The fuel basis is the exception (#520): it states what the entered project
    # holds and what was run, as the case index of the same package does.
    text = methods_statement(reduce_to_oracle_inputs(project), system=system,
                             entered=entered if entered is not None else project)
    kept = [para for para in text.split("\n\n")
            if para.strip()
            and not para.lstrip().startswith(_LIMITATIONS_BANNER)
            and not para.lstrip().startswith(_LIMITATIONS_DROPPED)]
    return "\n\n".join(kept).strip()


#: Where a reader of the oracle report finds the per-case safety factors.
#:
#: The summary report cited its own case-index section here; this document
#: identifies cases in the sections that compute them and ships the index as a
#: file of the package, so the reference names the file (#278).
_CASE_INDEX_REF = "the case index shipped as data/case_index.csv"

#: What the bundle-manifest section says when the document is rendered outside a
#: package and the file list therefore does not exist yet.
#:
#: The same mechanism every other unbuildable section uses: it states why rather
#: than printing an empty table, which would read as "this issue ships no data"
#: -- the opposite of the truth. The packaged document, which is the only one
#: delivered, always carries the list: :func:`sloads.report.oracle_package.
#: package_members` decides the files and fills this section in before the
#: ``.tex`` is rendered.
FILES_OUTSIDE_PACKAGE = (
    "This document was rendered on its own rather than assembled into an issue "
    "package, so the files that travel with it have not been decided yet. A "
    "packaged issue lists them here and again, with a SHA-256 for each, in its "
    "MANIFEST.txt.")


def package_control_files(plan: Sequence[SectionPlan]) -> List["MemberInfo"]:
    """The package's non-data files, as the packager describes them.

    Read from :mod:`.oracle_package`, which owns the package's shape, rather
    than described a second time here: the document's file table and
    ``MANIFEST.txt`` state the same facts about the same files, so they come
    from one table (#278). Imported inside the function because that module
    imports this one.
    """
    from .oracle_package import control_members

    return list(control_members(front_ref(plan, "introduction")))


def front_matter(project: Project, plan: Sequence[SectionPlan],
                 results: Mapping[str, Optional[ModuleResult]]) -> List[Section]:
    """The front-matter sections after the introduction (#278, D-60.8/D-60.9).

    Built here rather than in :mod:`.oracle_sections` because these sections
    belong to no analysis step: they state the frame every later number is in,
    the factor every later number is not scaled by, what the run did and did not
    cover, and what travels with the document. Each builder is
    :mod:`.front_sections`', shared with the summary report until that document
    retires at #270 -- one builder, two documents, so the merge cannot drift
    from the thing it merged.
    """
    from . import front_sections as fs

    def title(key: str) -> str:
        index = front_index(key)
        return heading(plan[index].number, FRONT_SECTIONS[index].title)

    live = [r for r in results.values() if r is not None]
    files = Section(title("package_files"))
    files.absent_reason = FILES_OUTSIDE_PACKAGE
    files.absent_lead = "Not packaged"
    return [
        fs.conventions_section(title("conventions")),
        fs.governing_factors_section(
            title("factors"), project, [r.conditions for r in live],
            case_index_ref=_CASE_INDEX_REF),
        fs.coverage_section(title("coverage"), project, live,
                            getattr(results, "refused", None)),
        files,
    ]


def _basis_row(project: Project, system: UnitSystem) -> str:
    """The control table's basis row (design note 80 D-80.7, D-80.10, Q9).

    Generated, so the author cannot edit it away. ``project`` is the reduced
    one the report is built on, whose exceedances of the Part 23 limits are
    stated here with the extrapolation sentence.
    """
    from ..applicability import far23_applicability
    from ..basis import oracle_report_basis
    from .methods import exceedance_statement

    basis = oracle_report_basis()

    exceedances = far23_applicability(project)
    if not exceedances:
        return basis + "."
    over = "; ".join(f"{e.label}: {exceedance_statement(e, system)}"
                     for e in exceedances)
    return (f"{basis}. Over the Part 23 applicability limits ({over}): the loads "
            "are the Part 23 method extrapolated beyond its applicability.")


def build_oracle_document(
    project: Project,
    spec: ReportSpec,
    *,
    implemented: FrozenSet[str] = IMPLEMENTED,
    anchors: Optional[List[Tuple[str, str]]] = None,
    fingerprint: str = "",
    fingerprint_version: int = 0,
) -> OracleDocument:
    """Build the document from a project and a report spec.

    ``anchors``/``fingerprint`` are passed in rather than computed here so this
    module stays free of :mod:`sloads.io` and the field registry, and so a caller
    that has already computed them does not pay twice.

    The unit system is read from ``spec`` and from nowhere else (OR-20, G-OR-12):
    a report plus a project is a complete, reproducible recipe, and the sidebar
    toggle governs what the *analysis pages* display, which is a different
    question with a different owner.
    """
    # Imported here, not at module scope: oracle_sections needs this module's
    # SectionPlan, and a top-level import in both directions is a cycle.
    from ..field_registry import reduce_to_oracle_inputs
    from ..resolution import resolution_scope

    # **The document is a function of the oracle projection, not of the file.**
    # The same reducer the fingerprint hashes through (OR-21, gate G-OR-13), so
    # "a field the oracle GUI cannot set can move neither the hash nor the
    # document" is one guarantee with one owner rather than two that can drift.
    #
    # This is not belt-and-braces. Section 2 quotes each module's own
    # certification basis, and on a concept project the speeds module takes the
    # Part 25 Mach-margin route and says so -- so a concept-only field reached
    # the printed page through a module note, and G-OR-6 caught it (GUI review,
    # 2026-08-30). Avoiding that one field would have left every future section
    # free to find another; reducing once forecloses the class.
    #
    # The package's load and index files are the exception, by ruling: they are
    # what a reader joins to the deck, so they are built on the project as
    # entered, like the deck (design note 87, #482). A copy, because the caller
    # keeps editing theirs.
    entered = copy.deepcopy(project)
    with resolution_scope(entered):
        # Every step, whatever sections the issue prints: the index must name
        # each case the deck carries, and the deck knows no section choice.
        entered_results = run_sections(entered, replace(spec, excluded_steps=()),
                                       implemented=implemented)
        project = reduce_to_oracle_inputs(project)
        # One build, one resolution of each shared result per project (#452):
        # the sections ask for the V-n matrix and the critical set from every
        # side, and the load files ask the outer scope for theirs.
        with resolution_scope(project):
            return _assemble(project, spec, implemented=implemented, anchors=anchors,
                             fingerprint=fingerprint,
                             fingerprint_version=fingerprint_version,
                             entered=entered, entered_results=entered_results)


def _assemble(project: Project, spec: ReportSpec, *, implemented: FrozenSet[str],
              anchors: Optional[List[Tuple[str, str]]], fingerprint: str,
              fingerprint_version: int, entered: Project,
              entered_results: Dict[str, Optional[ModuleResult]]) -> OracleDocument:
    """:func:`build_oracle_document`'s body, on the reduced project."""
    from .front_sections import package_files_section
    from .oracle_sections import build_appendix, build_section
    from .package_data import package_files

    results = run_sections(project, spec, implemented=implemented)
    plan = section_plan(project, spec, implemented=implemented, results=results)
    system = spec.unit_system

    intro_text = spec.introduction.strip() or default_introduction()
    sections: List[Section] = [
        Section(heading(plan[0].number, FRONT_SECTIONS[0].title),
                body=[p for p in intro_text.split("\n\n") if p.strip()]),
    ]
    sections += front_matter(project, plan, results)
    #: The group currently open, so its members land in its ``subsections``
    #: rather than at the top level. A group row always precedes its members
    #: (:func:`section_plan`), so one slot is enough.
    open_group: Optional[Section] = None
    for entry in plan[len(FRONT_SECTIONS):]:
        # A deselected section is not printed at all -- no heading, no reason
        # (owner's decision, GUI review 2026-08-30). It keeps its row in the
        # plan so the page's preflight still shows the choice registering.
        if entry.state is SectionState.EXCLUDED:
            continue
        if entry.is_group:
            open_group = Section(heading(entry.number, entry.title),
                                 body=group_prose(entry.group_key))
            sections.append(open_group)
            continue
        section = build_section(project, entry, results, system=system,
                                plan=plan)
        if entry.group_key and open_group is not None:
            open_group.subsections.append(section)
        else:
            sections.append(section)

    # The appendices follow every numbered section, in slot order. They are
    # built from the same results and the same plan the body was, so an appendix
    # can never describe a different analysis from the section it echoes.
    for entry in appendix_plan(plan):
        sections.append(build_appendix(project, entry, results, system=system,
                                       plan=plan))

    control = [
        ("Report number", spec.report_number or "not assigned"),
        ("Revision", spec.revision or "-"),
        ("Issue date", spec.issue_date or "not stated"),
        ("Issuing organisation", spec.organisation or "not stated"),
        ("Customer / programme", spec.customer or "not stated"),
        ("Certification basis", _basis_row(project, system)),
    ]
    doc = OracleDocument(
        title=spec.title or "FAR 23 structural design loads",
        spec=spec,
        draft=is_draft(spec),
        control=control,
        anchors=list(anchors or []),
        fingerprint=fingerprint,
        fingerprint_version=fingerprint_version,
        abstract=spec.abstract,
        limitations=(spec.limitations.strip()
                     or default_limitations(project, system, entered=entered)),
        units_note=("All values are stated in SI units." if system is UnitSystem.SI
                    else "All values are stated in Imperial units."),
        plan=plan,
        sections=sections,
        system=system,
        project=project,
        results=results,
        entered=entered,
        entered_results=entered_results,
    )
    # The files the issue ships, and the section that lists them -- built last
    # because the list is read off the document's own tables and figures, and
    # placed into the slot the plan already numbered for it. Re-walking after
    # this finds nothing new: a front-matter table is not an appendix table and
    # draws no figure.
    data, withheld = package_files(doc)
    index = front_index("package_files")
    sections[index] = package_files_section(
        sections[index].title, system=system, files=data, withheld=withheld,
        control=package_control_files(plan))
    return replace(doc, sections=sections, data=tuple(data))


__all__ = [
    "APPENDICES",
    "BODY_LOAD_STATIONS",
    "DOCUMENT_TITLES",
    "FILES_OUTSIDE_PACKAGE",
    "FRONT_SECTIONS",
    "GEAR_LOAD_CASES",
    "GROUP_PROSE",
    "HTAIL_LOAD_STATIONS",
    "IMPLEMENTED",
    "LUMPING_COMPARISON",
    "NOT_CARRIED",
    "REFUSED_REASON",
    "SECTION_GROUPS",
    "SECTION_SPLITS",
    "STATE_REASON",
    "STATE_TEXT",
    "VN_CONDITIONS",
    "VTAIL_LOAD_STATIONS",
    "WING_LOAD_STATIONS",
    "Appendix",
    "FrontSection",
    "OracleDocument",
    "SectionGroup",
    "SectionPlan",
    "SectionResults",
    "SectionSplit",
    "SectionState",
    "analysis_steps",
    "appendix_heading",
    "appendix_letter",
    "appendix_plan",
    "appendix_ref",
    "build_oracle_document",
    "default_introduction",
    "default_limitations",
    "document_title",
    "front_index",
    "front_matter",
    "front_ref",
    "group_for",
    "group_prose",
    "heading",
    "run_sections",
    "section_number",
    "section_plan",
    "section_ref",
    "see_appendix",
    "split_for",
    "splits_for",
    "subsection_number",
    "subsection_ref",
]

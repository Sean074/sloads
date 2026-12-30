"""The loads workflow as ordered, dependency-aware steps.

This is the single source of truth for *what the suite does and in what order*:
each :class:`WorkflowStep` names the calc module behind it (``module``), the
project slice(s) it needs (``requires``) and the slice it produces (``produces``),
grouped into the workflow sections the GUI presents. Since Step G2 (Phase G) the
sections follow the FAR 23 analysis flow: **Develop V-n diagram → Flight loads →
Other loads → Landing loads** (see ``docs/30_future/03_gui_rework_plan.md`` §4;
this supersedes the Phase-D Start/Airplane/Envelopes/Analysis grouping in
``05_phase_d_gui_workflow_plan.md``).

**This is the analysis, not the page list** (note 57, D-57.1). Two of the steps
here -- ``tail_span_loads`` and ``balanced_cases`` -- run a registered calc
module and carry no page at all: their deliverables are the report's tail-span
appendix and the balanced deck, and the front-end that gave them a form retired
at #270. The GUI's page set is :func:`gui_pages`, which is these steps filtered
by :func:`oracle_steps` plus the stated :data:`NON_STEP_PAGES`.

It is pure metadata plus pure predicates over a :class:`~sloads.models.Project`
(no Streamlit, no I/O), so the GUI navigation, the Home dashboard's completeness
panel, and any future dependency-ordered "run pipeline" can all be driven from
one place instead of drifting apart. ``requires``/``produces`` are the seed of a
real dependency DAG (see the backlog's Option-C pipeline engine).

``produces`` accepts a dotted path (e.g. ``"weight.envelope"``) so a step whose
real output is a sub-field of a slice can still report completeness precisely.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, NamedTuple, Optional, Set, Tuple

from .models import Project

# --------------------------------------------------------------------------- #
# Phases (ordered) -- Start app-shell + the six analysis-flow sections (Step G2,
# see docs/30_future/03_gui_rework_plan.md §4).
# --------------------------------------------------------------------------- #
DEVELOP_VN = "Develop V-n diagram"
FLIGHT_LOADS = "Flight loads"
OTHER_LOADS = "Other loads"
LANDING = "Landing loads"

#: The workflow phases in presentation order.
#:
#: Four, not seven, since #270 (note 57 D-57.1). ``Start``, ``Load-case
#: plotting`` and ``Export`` held the six GUI-only steps of the retired
#: front-end and nothing else: with those rows gone they would be phases no step
#: can ever be in, which is the drift ``test_every_phase_carries_a_step`` now
#: refuses. What they named did not retire with them -- the project is carried
#: by the shell, the figures are drawn on the page that produces them (#267,
#: note 60 D-60.1) and the deliverables leave through the CLI and the Report
#: page -- but none of those is a step of the analysis, which is what this
#: tuple partitions.
PHASES: Tuple[str, ...] = (
    DEVELOP_VN, FLIGHT_LOADS, OTHER_LOADS, LANDING,
)


@dataclass(frozen=True)
class WorkflowStep:
    """One step of the loads workflow.

    ``key``      stable identifier (also the GUI view-file stem).
    ``title``    human label shown in navigation and the dashboard.
    ``phase``    one of :data:`PHASES`.
    ``module``   the :mod:`sloads.registry` module name behind the step, or
                 ``None`` for a step that produces a slice without running a
                 registered program (``aero_coefficients``).
    ``requires`` project-slice attribute names that must be present to run.
    ``produces`` dotted attribute path the step fills, or ``None`` for a
                 derived-only view (it shows results but persists no new slice).
    ``edits``    slices the page's *own form* enters (#45, CR-D-3). Declared
                 minimally: only where a ``requires`` — its own or another
                 step's — has no producing step, so the DAG-completeness guard
                 (``tests/test_workflow.py``) stays closed without duplicating
                 the field registry. A required slice in the step's own
                 ``edits`` is *self-entered*: absent it blocks the run, but the
                 remedy is this page's form, never an upstream page — the
                 :func:`missing_upstream` / :func:`missing_self_entered` split.
    ``reads``    slices the step's numbers depend on that it neither gates on,
                 enters, nor produces — and that are entered on a **later**
                 page (#69). See :func:`later_page_reads`; the drift guard is
                 ``tests/test_workflow.py::test_every_page_order_dependency_is_declared``.
    ``bas``      the original McMaster program(s), or ``None`` for a modern page.
    ``summary``  one-line description for tooltips/help.
    """

    key: str
    title: str
    phase: str
    module: Optional[str] = None
    requires: Tuple[str, ...] = ()
    produces: Optional[str] = None
    edits: Tuple[str, ...] = ()
    reads: Tuple[str, ...] = ()
    bas: Optional[str] = None
    summary: str = ""


# --------------------------------------------------------------------------- #
# The steps, in workflow order within each phase
# --------------------------------------------------------------------------- #
STEPS: Tuple[WorkflowStep, ...] = (
    # ---- Develop V-n diagram: define the airplane & load environment --------- #
    # §4 Phase 1, consolidated to five sub-steps 1a–1e (Step G3). Each merged page
    # gathers several formerly-separate pages as st.tabs; the secondary calc modules
    # are folded via FOLDED_MODULES (the wing_inertia precedent), so each sub-step
    # names one primary module/produces and the others still have registered
    # modules/tests without a nav step of their own.
    #
    # 1a. Geometry -- Step G1 merged the parametric layout + WINGGEOM planform
    # pages into one Geometry page (the single geometry source of truth). The
    # wing_geometry calc module is folded in; this one step owns the geometry slice.
    # edits: the Step-G6 tail proxy slices. ``tail_loads``/``vtail_loads`` are
    # ``Project`` properties over ``geometry.empennage``, entered by this page's
    # empennage form -- required downstream (Tail Loads, Tail Span Loads, One
    # Engine Out) but nobody's ``produces``. #52's v55 hop retires the proxies;
    # the rot companion in tests/test_workflow.py fails when it does.
    # reads: WINGGEOM's engine stations come from ``engines`` and the
    # CG-envelope block from ``weight`` -- entered on later pages (#69).
    # ``engine_layout`` itself moved onto this page at C210-44 (#99), so it is
    # no longer a later-page read.
    WorkflowStep("configuration_layout", "Geometry", DEVELOP_VN,
                 module="configuration", produces="geometry",
                 edits=("tail_loads", "vtail_loads"),
                 reads=("engines", "weight"), bas="WINGGEOM",
                 summary="Single geometry source of truth: parametric fuselage/wing/"
                         "tail/gear, fuselage outline, and WINGGEOM surface planforms."),
    # 1b. Weight & mass properties -- Step G3 merged Weight Estimate (WTESTIMA),
    # Weight/CG/Inertia (WTONECG), Payload Cases and Weight/CG Envelope (WTENV) into
    # one tabbed page that owns all weight/mass data. weight_estimate + weight_envelope
    # are folded; weight_onecg is the primary (produces mass, the downstream gate).
    # edits: ``weight`` is required by weight_onecg yet entered by this page's
    # own weight-database form -- self-entered, not an upstream gate (#45).
    WorkflowStep("weight_mass", "Weight & Mass Properties", DEVELOP_VN,
                 module="weight_onecg", requires=("weight",), produces="mass",
                 edits=("weight",), reads=("engines",), bas="WTESTIMA+WTONECG+WTENV",
                 summary="All weight/mass data: statistical estimate, itemised mass "
                         "properties (weight/CG/inertia), loading scenarios, and the "
                         "CG envelope."),
    # 1c. Aerodynamic data. Owns the maximum lift coefficients (CLmax); STRSPEED
    # (1d) derives the stall speeds VS/VSF from them (M1-1b single-source), so this
    # page precedes Structural Speeds. The FLTLOADS balance-geometry/CG inputs stay
    # on the V-n page (1e) per decision to keep those inputs where they run.
    WorkflowStep("aero_coefficients", "Aerodynamic Data", DEVELOP_VN,
                 module=None, produces="aero_coeffs", bas=None,
                 summary="Maximum lift coefficients (CLmax) + airplane-less-tail aero "
                         "coefficients (cruise + flaps-down) for the flight envelope "
                         "balance. Per-surface spanwise (Schrenk) aero is entered on "
                         "the Wing Loads page."),
    # 1d. Structural design speeds -- Step G3 merged STRSPEED design speeds and the
    # MACHLIM speed–altitude envelope into one tabbed page; mach_limit is folded.
    # Requires aero_coeffs for the CLmax that sets VS/VSF (M1-1b).
    WorkflowStep("structural_speeds", "Structural Speeds", DEVELOP_VN,
                 module="structural_speeds", requires=("aero_coeffs",),
                 produces="speeds", bas="STRSPEED+MACHLIM",
                 summary="FAR 23 design speeds VA/VC/VD/VS + the speed–altitude "
                         "flight-limits (Mach) envelope."),
    # 1e. V-n diagram + governing conditions -- Step G3 merged the FLTLOADS V-n page
    # and the SELECT critical-loads page into one tabbed page; select is folded.
    WorkflowStep("flight_envelope", "Flight Envelope (V-n)", DEVELOP_VN,
                 module="flight_envelope", requires=("speeds", "aero_coeffs"),
                 produces="flight_loads", bas="FLTLOADS+SELECT",
                 summary="V-n diagram + balancing tail loads, and the governing "
                         "wing/tail/fuselage conditions SELECT prunes from the matrix."),

    # ---- Flight loads: distributed wing / fuselage / tail loads (§4 Phase 2) - #
    # Wing Loads and Tail Loads each merge two independently-registered calc
    # modules onto one page (Step D6, decision D-7); the secondary module of
    # each pair is listed in FOLDED_MODULES below, mirroring the wing_inertia
    # precedent -- it still has its own registered module/tests, it just has
    # no dedicated nav step of its own.
    WorkflowStep("wing_loads", "Wing Loads", FLIGHT_LOADS,
                 module="net_loads", requires=("geometry",), produces="wing_mass",
                 bas="AIRLOADS+WINGINER+NETLOADS",
                 summary="Schrenk air loads + spanwise shear / bending / torsion "
                         "(air − inertia)."),
    WorkflowStep("fuselage_loads", "Fuselage Loads", FLIGHT_LOADS,
                 module="body_loads", requires=("flight_loads",), produces="fuselage_mass",
                 bas="NETLOADS", summary="Net fuselage shear / bending."),
    WorkflowStep("tail_loads", "Tail Loads", FLIGHT_LOADS,
                 module="taildist", requires=("flight_loads", "tail_loads"), produces=None,
                 bas="TAILDIST+BALLOADS",
                 summary="Chordwise tail-load distribution + balancing-load cross-check."),

    # Spanwise empennage loads (plan 09 T3) -- a *different deliverable* from the
    # chordwise profile on the Tail Loads page above, not a second view of it:
    # this is the per-station beam load set the empennage deck is written from,
    # on the surface's own load reference axis. Same argument that gives Balanced
    # Cases its own page rather than folding it into Wing Loads.
    WorkflowStep("tail_span_loads", "Tail Span Loads", FLIGHT_LOADS,
                 module="tail_span", requires=("flight_loads", "tail_loads"),
                 produces=None, bas=None,
                 summary="Spanwise h-tail / v-tail distribution on the load "
                         "reference axis: per-station shear, bending and torsion."),

    WorkflowStep("balanced_cases", "Balanced Cases", FLIGHT_LOADS,
                 module="balance", requires=("flight_loads", "wing_mass"),
                 produces=None, reads=("engines", "landing"), bas=None,
                 summary="Assembled full-span free-free cases: aero + inertia, "
                         "both wings, with the residual stated."),

    # ---- Other loads: control-surface + engine-mount reactions (§4 Phase 3) -- #
    WorkflowStep("aileron_loads", "Aileron Loads", OTHER_LOADS,
                 module="aileron", requires=("speeds",), produces="aileron_loads",
                 bas="AILERON", summary="Aileron design loads."),
    # reads: the FAR 23.457(b) slipstream case exists only when an engine record
    # supplies takeoff power and propeller diameter -- entered two pages later.
    # Until then the flap is sized on the gust-combined load alone, ~19 % low on
    # the C210 (#69, #85; the loud half is validation's flap_slipstream_skipped).
    WorkflowStep("flap_loads", "Flap Loads", OTHER_LOADS,
                 module="flap", requires=("speeds",), produces="flap_loads",
                 reads=("engines",), bas="FLAPLOAD", summary="Flap design loads."),
    WorkflowStep("tab_loads", "Tab Loads", OTHER_LOADS,
                 module="tab", requires=("speeds",), produces="tab_loads",
                 bas="TABLOADS", summary="Control-surface tab loads."),
    # edits: ``engines`` is required by the calc yet entered by this page's own
    # engine form -- self-entered, not an upstream gate (#45).
    WorkflowStep("engine_mount", "Engine Mount Loads", OTHER_LOADS,
                 module="engine", requires=("engines",), produces=None,
                 edits=("engines",), bas="ENGLOADS",
                 summary="Engine-mount reaction loads (incl. gyroscopic)."),
    # requires ``weight``, not ``mass``, since #333: the march's IZZ and CG are
    # the mass-basis FLIGHT loading's, derived from the weight database and the
    # CG cases -- WTONECG's all-items ``Project.mass`` is no longer read.
    WorkflowStep("one_engine_out", "One Engine Out", OTHER_LOADS,
                 module="one_engine_out", requires=("weight", "vtail_loads"),
                 produces="one_engine_out", bas="ONENGOUT",
                 summary="One-engine-out vertical-tail loads."),

    # ---- Landing loads (§4 Phase 4) ------------------------------------------ #
    # requires=() since M4-17a: the LANDLOAD calc reads no mass slice (M2-8 removed
    # the Project.mass CG fallback -- the three landing loadings are explicit), so
    # requiring "mass" blocked the step on every shipped example for a dependency
    # that does not exist. The gear geometry it does need is entered on Geometry.
    WorkflowStep("landing_loads", "Landing Loads", LANDING,
                 module="landing", requires=(), produces="landing",
                 bas="LGFACTOR+LANDLOAD", summary="Landing load factors + gear reactions."),

)

#: Steps keyed by ``key`` for O(1) lookup.
BY_KEY: Dict[str, WorkflowStep] = {s.key: s for s in STEPS}

#: Calc modules folded into another step (contributors, not their own page),
#: mapped to the step that runs them. WINGINER's inertia loads are combined with
#: NETLOADS on the Wing Loads page; AIRLOADS (Schrenk) is also combined there
#: (Step D6). BALLOADS's balancing-load cross-check is combined with TAILDIST on
#: the Tail Loads page (Step D6). WINGGEOM (wing_geometry) is combined onto the
#: one Geometry page (Step G1), which names the ``configuration`` module -- so
#: wing_geometry has no dedicated step. Step G3 folds four more: weight_estimate
#: + weight_envelope onto the Weight & Mass Properties page (weight_onecg is its
#: named module), mach_limit onto Structural Speeds, and select onto the Flight
#: Envelope (V-n) page.
#:
#: The owning step was implied by the comment above and by nothing else until
#: design note 32's OG-E, whose results renderer has to *run* a page's programs:
#: a page whose ``bas`` says "WTESTIMA+WTONECG+WTENV" must show all three, and a
#: flat tuple cannot say which page WTESTIMA belongs to. Membership tests
#: (``name in FOLDED_MODULES``, ``set(FOLDED_MODULES)``) read the keys and are
#: unaffected.
FOLDED_MODULES: Dict[str, str] = {
    "wing_inertia": "wing_loads",
    "airloads": "wing_loads",
    "balloads": "tail_loads",
    "wing_geometry": "configuration_layout",
    "weight_estimate": "weight_mass",
    "weight_envelope": "weight_mass",
    "mach_limit": "structural_speeds",
    "select": "flight_envelope",
}


# --------------------------------------------------------------------------- #
# Predicates over a Project
# --------------------------------------------------------------------------- #
def _resolve(project: Project, dotted: str) -> object:
    """Walk a dotted attribute path; return the value or ``None`` if any segment
    is missing/None. Empty lists, tuples and strings count as *absent*."""
    obj: object = project
    for seg in dotted.split("."):
        obj = getattr(obj, seg, None)
        if obj is None:
            return None
    if isinstance(obj, (list, tuple, str)) and len(obj) == 0:
        return None
    return obj


def has(project: Project, dotted: str) -> bool:
    """True if ``dotted`` resolves to a present (non-empty) value on ``project``."""
    return _resolve(project, dotted) is not None


def requirements_met(project: Project, step: WorkflowStep) -> bool:
    """True if every slice in ``step.requires`` is present on ``project``."""
    return all(has(project, attr) for attr in step.requires)


def is_produced(project: Project, step: WorkflowStep) -> bool:
    """True if ``step.produces`` is present (a derived-only step is never 'produced')."""
    return step.produces is not None and has(project, step.produces)


def missing_requirements(project: Project, step: WorkflowStep) -> List[str]:
    """The required slices that are not yet present (empty when ready to run).

    The whole truth about whether the step's calc can run. For *guidance* use
    the split below: a missing slice the step's own form enters points at this
    page, not at the pages before it (#45, CR-D-3).
    """
    return [attr for attr in step.requires if not has(project, attr)]


def missing_upstream(project: Project, step: WorkflowStep) -> List[str]:
    """Missing requires another page must provide first (blocked-on-upstream)."""
    return [attr for attr in missing_requirements(project, step)
            if attr not in step.edits]


def missing_self_entered(project: Project, step: WorkflowStep) -> List[str]:
    """Missing requires this page's own form enters — fill the form, don't
    send the user upstream."""
    return [attr for attr in missing_requirements(project, step)
            if attr in step.edits]


class PageOrderRead(NamedTuple):
    """One declared :attr:`WorkflowStep.reads` dependency, resolved.

    ``slice_name``  the ``Project`` slice this step's numbers read.
    ``entered_on``  the step key whose form enters it, or ``""`` if none does.
    ``present``     whether the project carries it *now*.
    """

    slice_name: str
    entered_on: str
    present: bool


def later_page_reads(project: Project, step: WorkflowStep) -> List[PageOrderRead]:
    """The step's declared later-page dependencies, resolved against ``project``.

    A step's numbers can depend on a slice that neither gates the run
    (``requires``) nor is entered here (``edits``): the Flap page's 23.457(b)
    slipstream case needs an engine record two pages later, and WTESTIMA
    correlates against the engine list's power rather than the horsepower typed
    beside it. Run the page before that later page and the numbers are complete
    on their face, download them, fill the later page, and they change --
    silently, because nothing on the page ever said the dependency existed
    (#69, PB-15/PB-19).

    ``requires`` is the wrong instrument for this: it *blocks*, and the flap
    calc runs perfectly well with no engine at all -- a glider has no slipstream
    case to omit. So the dependency is declared and **stated**, not enforced;
    ``present`` is what lets the statement say whether the numbers on screen are
    still going to move.

    The entering page is resolved through
    :func:`sloads.field_registry.entering_step`, imported locally so this module
    stays the leaf it claims to be in its own docstring.
    """
    from .field_registry import entering_step  # local: keep workflow a leaf

    return [PageOrderRead(name, entering_step(name, after=step.key) or "", has(project, name))
            for name in step.reads]


def step_modules(key: str) -> Tuple[str, ...]:
    """Every registered calc module that runs on step ``key``, primary first.

    A step names one ``module``; the rest of its programs are folded in
    (:data:`FOLDED_MODULES`). Both halves together are what the step's ``bas``
    string claims -- Weight & Mass Properties says "WTESTIMA+WTONECG+WTENV" and
    runs ``weight_onecg`` plus ``weight_estimate`` and ``weight_envelope``.
    Empty for a GUI-only step and for the one input page with no program of its
    own (Aerodynamic Data, which produces a slice rather than running a ``.BAS``).
    """
    step = BY_KEY[key]
    primary = (step.module,) if step.module else ()
    return primary + tuple(m for m, owner in FOLDED_MODULES.items() if owner == key)


def steps_in_phase(phase: str) -> List[WorkflowStep]:
    """All steps in ``phase``, in workflow order."""
    return [s for s in STEPS if s.phase == phase]


def by_phase() -> Dict[str, List[WorkflowStep]]:
    """Ordered mapping of phase → its steps."""
    return {phase: steps_in_phase(phase) for phase in PHASES}


def oracle_steps() -> List[WorkflowStep]:
    """The GUI's derived analysis pages (design note 32, OG-2 as amended).

    The derived half of :func:`gui_pages`. The name is the oracle GUI's, and
    stands: R-57.5 took the branch that keeps the surviving front-end's name and
    entry point, with the rename mechanics deferred to a later milestone.

    OG-2 originally said *the steps whose ``bas`` is not None*. Building the
    field registry (OG-C) showed that rule is not closed: ``aero_coefficients``
    has no ``.BAS`` of its own, yet ``structural_speeds`` and ``flight_envelope``
    both ``require`` the ``aero_coeffs`` slice it produces — so a page set of
    exactly the ``bas``-backed steps leaves 22 fields with nowhere to be entered
    and gate G5 unsatisfiable. The rule is therefore:

        a step is an oracle page if it runs a ``.BAS`` program, **or** it
        produces a slice that such a step requires.

    Still fully derived — no hand-maintained page list, which is the part of
    OG-2 that mattered. Amended 2026-08-19 (owner, in session).
    """
    bas_backed = [s for s in STEPS if s.bas is not None]
    needed = {attr for s in bas_backed for attr in s.requires}
    keys = {s.key for s in bas_backed}
    keys |= {s.key for s in STEPS if s.produces in needed}
    return [s for s in STEPS if s.key in keys]


def oracle_step_keys() -> Set[str]:
    """Step keys of :func:`oracle_steps`, for membership tests."""
    return {s.key for s in oracle_steps()}


# --------------------------------------------------------------------------- #
# The GUI's page set (note 57, D-57.1) -- the analysis steps plus the pages that
# are not analysis steps, stated here rather than assembled in the entry point.
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class GuiPage:
    """A page the GUI carries that is *not* a step of the analysis.

    ``key``    stable identifier and URL path.
    ``title``  the navigation label, owned here so it is typed once.
    ``reason`` why it is not a step -- read by the guard, not only by a reader.

    The Report page established this category (note 44, OR-16): a page outside
    the derived step set, registered on navigation and deliberately absent from
    the step mapping the cross-page links resolve against, so it can never be
    reached as a step. #270 made the category a declaration instead of three
    hand-appended blocks in ``Oracle.py``: with one front-end left, the page set
    is *the* page set, and gate G2's "derived, not listed" has to cover all of
    it. Derived stays derived -- adding a ``bas`` to a step still adds a page
    with no edit here -- and what is listed is only the set that is not derivable
    from the analysis at all, each row saying why.
    """
    key: str
    title: str
    reason: str


#: The pages that are not analysis steps. Two are D-57.1's *ported pages* -- they
#: were steps of the retired front-end and are carried by the survivor -- one is
#: OR-16's original exception, one is note 67's route to the deliverable, and one
#: is note 90's load type table.
NON_STEP_PAGES: Tuple[GuiPage, ...] = (
    GuiPage("project_editor", "Project JSON Editor",
            "It edits the project every step reads, rather than entering one "
            "step's slice: the escape hatch for the records "
            "``field_registry.JSON_ONLY_RECORDS`` names, which live inside a "
            "list row and which no widget can name (note 57, D-57.3)."),
    GuiPage("fleet", "Aircraft Comparison",
            "It places the airplane against a reference fleet and runs no "
            "``.BAS`` program of the original suite -- Phase C's *assess "
            "against similar airplanes* requirement, reading nothing any FAR "
            "computation reads (note 57, D-57.5). Keyed ``fleet`` because "
            "``aircraft_comparison`` was the retired front-end's step key and a "
            "URL that collides with a step key makes a non-step reachable as a "
            "step link."),
    GuiPage("beam_model", "Beam Model",
            "It is the deliverable built from the analysis, not a step of it: "
            "the LRA free-free beam model drawn, its mesh set and its deck and "
            "OEW mass set written. It runs no ``.BAS`` program and fills no "
            "slice any computation reads, and it renders the registry's "
            "``lra_mesh`` rows, which nothing else reads either (note 67 "
            "D-67.1/D-67.3; it reopens note 57 D-57.6 for the deliverable alone)."),
    GuiPage("load_types", "Load Types",
            "It is the table every case's safety factor is read from, not a "
            "step: every analysis case type the program calculates, the "
            "paragraph it addresses on each certification basis and its "
            "factor, with the one edit a project may make to it. It runs no "
            "``.BAS`` program (design note 90 Q5)."),
    GuiPage("report", "Report",
            "It is a document *about* the analysis, generated from the steps "
            "rather than being one of them, and written as an issue package "
            "(note 44, OR-16)."),
)


def gui_pages() -> List[str]:
    """Every page key the GUI carries, in navigation order.

    The stated set of D-57.1: the derived analysis pages first, then
    :data:`NON_STEP_PAGES`. This is the owner gate 8 reads -- a page that is in
    neither half is not reachable, and a retired page is in neither half.
    """
    return [s.key for s in oracle_steps()] + [p.key for p in NON_STEP_PAGES]


def non_step_page(key: str) -> GuiPage:
    """The :class:`GuiPage` for ``key``; raises ``KeyError`` if it is not one."""
    for page in NON_STEP_PAGES:
        if page.key == key:
            return page
    raise KeyError(key)
